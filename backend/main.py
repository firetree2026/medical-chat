import hashlib
import hmac
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import uuid4

import jwt
import requests
from fastapi import Body, Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langchain_community.embeddings import HuggingFaceBgeEmbeddings
from langchain_community.vectorstores import Chroma
from pydantic import BaseModel
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from database import Base, engine, get_db
from models import Appointment, ChatLog, Consultation, Department, Disease, Doctor, Drug, DrugInteraction, Feedback, HealthMetric, MedicalRecord, ModelPrompt, OperationLog, Patient, User, VectorStore


vector_store = None
case_vector_store = None
embedding_model = None
ENABLE_RAG_ON_STARTUP = os.getenv("ENABLE_RAG_ON_STARTUP", "0") == "1"
CHROMA_DB_DIR = os.path.join(os.path.dirname(__file__), "chroma_db")
KNOWLEDGE_COLLECTION_NAME = "medical_knowledge"
CASE_COLLECTION_NAME = "medical_cases"
if ENABLE_RAG_ON_STARTUP:
    try:
        print("Loading RAG vector store...")
        embedding_model = HuggingFaceBgeEmbeddings(
            model_name="BAAI/bge-small-zh-v1.5",
            encode_kwargs={"normalize_embeddings": True},
        )
        vector_store = Chroma(
            collection_name=KNOWLEDGE_COLLECTION_NAME,
            persist_directory=CHROMA_DB_DIR,
            embedding_function=embedding_model,
        )
        print("RAG vector store ready.")
    except Exception as exc:
        print(f"RAG disabled: {exc}")
else:
    print("RAG startup loading skipped. Set ENABLE_RAG_ON_STARTUP=1 to preload vector store.")

Base.metadata.create_all(bind=engine)

app = FastAPI(title="智能医疗问诊辅助系统")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
MODEL_NAME = os.getenv("OLLAMA_MODEL", "qwen3:1.7b")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "12"))
http_bearer = HTTPBearer(auto_error=False)
RUNTIME_CONFIG_FILE = os.path.join(os.path.dirname(__file__), "runtime_config.json")

METRIC_ALIASES = {
    "浣撴俯+": "体温",
    "蹇冪巼": "心率",
    "浣撻噸": "体重",
}
TRIAGE_LABELS = {
    "low": "一般",
    "medium": "关注",
    "high": "紧急",
    "critical": "危急",
}
TRIAGE_COLORS = {
    "low": "#22c55e",
    "medium": "#f59e0b",
    "high": "#ef4444",
    "critical": "#7c3aed",
}


class AuthRequest(BaseModel):
    username: str
    password: str


class RoleLoginRequest(BaseModel):
    username: str
    password: str
    role: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    role: str
    gender: str = "unknown"
    birthday: Optional[str] = None
    blood_type: str = "unknown"
    allergies: str = ""
    chronic_history: str = ""
    occupation: str = ""
    title: str = ""
    department_id: Optional[int] = None
    expertise: str = ""
    profile: str = ""
    license_no: str = ""


class ChatRequest(BaseModel):
    text: str
    session_id: Optional[int] = None
    user_id: int


class HealthDataRequest(BaseModel):
    user_id: int
    metric_name: str
    value: float
    unit: str


class MedicineRequest(BaseModel):
    name: str
    category: str
    description: str
    tags: str
    price: float


class DoctorReplyRequest(BaseModel):
    text: str


class DoctorAiRequest(BaseModel):
    instruction: str


class PatientProfileUpdateRequest(BaseModel):
    gender: str = "unknown"
    birthday: Optional[str] = None
    blood_type: str = "unknown"
    allergies: str = ""
    chronic_history: str = ""
    occupation: str = ""


class DoctorProfileUpdateRequest(BaseModel):
    title: str = ""
    department_id: Optional[int] = None
    expertise: str = ""
    profile: str = ""
    license_no: str = ""


class PrescriptionItemRequest(BaseModel):
    drug_name: str
    dosage: str = ""
    frequency: str = ""
    duration: str = ""
    notes: str = ""


class PrescriptionCheckRequest(BaseModel):
    items: list[PrescriptionItemRequest]


class DiseaseRequest(BaseModel):
    icd_code: str = ""
    name: str
    symptoms: str = ""
    treatment_plan: str = ""


class PromptTemplateRequest(BaseModel):
    scene: str
    version: str
    template_content: str
    temperature: float = 0.3
    top_p: float = 0.8
    is_active: int = 1


class RuntimeConfigRequest(BaseModel):
    default_scene: str = "general"
    temperature: float = 0.3
    top_p: float = 0.8
    prompt_prefix: str = ""


DEPARTMENT_RULES = [
    {
        "name": "呼吸内科",
        "description": "发热、咳嗽、咽痛、胸闷、气促",
        "keywords": ["咳嗽", "喉咙痛", "发热", "胸闷", "呼吸困难", "气促"],
    },
    {
        "name": "消化内科",
        "description": "腹痛、腹泻、恶心、呕吐、胃痛",
        "keywords": ["腹痛", "腹泻", "恶心", "呕吐", "胃痛", "反酸"],
    },
    {
        "name": "心内科",
        "description": "胸痛、心悸、血压异常、胸闷",
        "keywords": ["胸痛", "心悸", "胸闷", "高血压", "心前区"],
    },
    {
        "name": "神经内科",
        "description": "头痛、头晕、抽搐、意识变化",
        "keywords": ["头痛", "头晕", "抽搐", "是否昏迷", "视物模糊"],
    },
    {
        "name": "皮肤科",
        "description": "皮疹、瘙痒、过敏、荨麻疹",
        "keywords": ["皮疹", "瘙痒", "过敏", "红斑", "荨麻疹"],
    },
]

DISEASE_RULES = [
    {"name": "上呼吸道感染", "department": "呼吸内科", "keywords": ["发热", "咳嗽", "喉咙痛"], "basis": "发热合并咳嗽、咽痛，符合上呼吸道炎性症状组合。"},
    {"name": "急性咽炎", "department": "呼吸内科", "keywords": ["喉咙痛", "吞咽痛", "发热"], "basis": "咽痛突出，若伴发热，常见于急性咽炎或扁桃体炎。"},
    {"name": "急性支气管炎", "department": "呼吸内科", "keywords": ["咳嗽", "咽痛", "胸闷"], "basis": "咳嗽为主，若伴胸闷、上呼吸道症状，需考虑急性支气管炎。"},
    {"name": "急性胃肠炎", "department": "消化内科", "keywords": ["腹痛", "腹泻", "恶心", "呕吐"], "basis": "腹痛、腹泻或恶心呕吐提示胃肠道感染或炎症。"},
    {"name": "偏头痛", "department": "神经内科", "keywords": ["头痛", "恶心", "视物模糊"], "basis": "反复头痛伴恶心或视觉不适时，需鉴别偏头痛。"},
    {"name": "高血压", "department": "心内科", "keywords": ["高血压", "头晕", "胸闷"], "basis": "若伴血压升高、头晕胸闷，需考虑血压异常或心血管风险。"},
]


def build_consultation_no() -> str:
    return f"C{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid4().hex[:6].upper()}"


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    if password_hash.startswith("pbkdf2_sha256$"):
        _, salt, hashed = password_hash.split("$", 2)
        candidate = hash_password(password, salt).split("$", 2)[2]
        return hmac.compare_digest(candidate, hashed)
    return hmac.compare_digest(password, password_hash)


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "username": user.username,
        "iat": now,
        "exp": now + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def normalize_metric_name(metric_name: str) -> str:
    return METRIC_ALIASES.get(metric_name, metric_name)


def compute_health_status(metric_name: str, value: float) -> str:
    metric_name = normalize_metric_name(metric_name)
    if metric_name == "体温":
        return "发热" if value > 37.3 else "正常"
    if metric_name == "心率":
        return "过快" if value > 100 else "正常"
    if metric_name == "体重":
        return "偏重" if value > 80 else "正常"
    return "正常"


def summarize_text(text: str, limit: int = 18) -> str:
    text = (text or "").strip()
    if not text:
        return "未命名问诊"
    return text if len(text) <= limit else f"{text[:limit]}..."


def infer_triage_level(text: str) -> str:
    lowered = text.lower()
    if any(keyword in text for keyword in ["胸痛", "呼吸困难", "昏迷", "抽搐", "大出血"]) or "39.5" in lowered:
        return "critical"
    if any(keyword in text for keyword in ["高烧", "剧痛", "持续呕吐", "血压过高", "喘不上气"]):
        return "high"
    if any(keyword in text for keyword in ["发烧", "咳嗽", "喉咙痛", "头晕", "腹痛"]):
        return "medium"
    return "low"


def triage_payload(level: str) -> dict:
    return {
        "level": level,
        "label": TRIAGE_LABELS.get(level, "一般"),
        "color": TRIAGE_COLORS.get(level, "#22c55e"),
    }


def markdown_report_from_record(record: MedicalRecord) -> str:
    if isinstance(record.soap_json, dict) and record.soap_json.get("markdown_report"):
        return record.soap_json["markdown_report"]

    record_fields = record.soap_json.get("record_fields") if isinstance(record.soap_json, dict) else {}
    allergy_history = record_fields.get("allergy_history", "") if isinstance(record_fields, dict) else ""
    handling_opinion = record_fields.get("handling_opinion", "") if isinstance(record_fields, dict) else ""

    sections = [
        "# 门诊病历报告",
        "",
        f"## 主诉\n{record.chief_complaint or '暂无'}",
        "",
        f"## 现病史\n{record.present_illness or '暂无'}",
        "",
        f"## 既往史\n{record.past_history or '暂无'}",
        "",
        f"## 过敏史\n{allergy_history or '暂无'}",
        "",
        f"## 诊断结果\n{record.diagnosis_result or '暂无'}",
        "",
        f"## 治疗建议\n{record.treatment_plan or '暂无'}",
        "",
        f"## 处理意见\n{handling_opinion or record.treatment_plan or '暂无'}",
    ]
    return "\n".join(sections)


def serialize_medical_record(record: Optional[MedicalRecord]) -> Optional[dict]:
    if not record:
        return None
    record_fields = record.soap_json.get("record_fields", {}) if isinstance(record.soap_json, dict) else {}
    consultation = record.consultation
    patient_name = ""
    doctor_name = ""
    consultation_no = ""
    triage_label = ""
    if consultation:
        consultation_no = consultation.consultation_no or ""
        triage_label = TRIAGE_LABELS.get(consultation.triage_level, consultation.triage_level or "")
        if consultation.patient and consultation.patient.user:
            patient_name = consultation.patient.user.username or ""
        if consultation.doctor and consultation.doctor.user:
            doctor_name = consultation.doctor.user.username or ""
    return {
        "id": record.id,
        "consultation_id": record.consultation_id,
        "consultation_no": consultation_no,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "patient_name": patient_name,
        "doctor_name": doctor_name,
        "triage_label": triage_label,
        "chief_complaint": record.chief_complaint,
        "present_illness": record.present_illness,
        "past_history": record.past_history,
        "diagnosis_result": record.diagnosis_result,
        "treatment_plan": record.treatment_plan,
        "record_fields": record_fields,
        "full_report": markdown_report_from_record(record),
    }


def parse_drug_meta(drug: Drug) -> dict:
    default_meta = {"category": drug.specification or "", "tags": drug.manufacturer or "", "price": 0.0}
    if not drug.contraindications:
        return default_meta

    try:
        meta = json.loads(drug.contraindications)
    except json.JSONDecodeError:
        return default_meta

    return {
        "category": meta.get("category", default_meta["category"]),
        "tags": meta.get("tags", default_meta["tags"]),
        "price": float(meta.get("price", default_meta["price"]) or 0.0),
    }


def dump_drug_meta(category: str, tags: str, price: float) -> str:
    return json.dumps({"category": category, "tags": tags, "price": float(price)}, ensure_ascii=False)


def load_runtime_config() -> dict:
    if os.path.exists(RUNTIME_CONFIG_FILE):
        with open(RUNTIME_CONFIG_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    default_config = {
        "default_scene": "general",
        "temperature": 0.3,
        "top_p": 0.8,
        "prompt_prefix": "",
    }
    save_runtime_config(default_config)
    return default_config


def save_runtime_config(config: dict) -> None:
    with open(RUNTIME_CONFIG_FILE, "w", encoding="utf-8") as file:
        json.dump(config, file, ensure_ascii=False, indent=2)


def ensure_default_prompts(db: Session) -> None:
    if db.query(ModelPrompt).count() > 0:
        return
    db.add(
        ModelPrompt(
            scene="general",
            version="v1",
            template_content=(
                "你是一个谨慎、专业、面向中文场景的医疗问诊辅助模型。"
                "请始终使用简洁、清晰、结构化的中文回答，避免夸大结论。"
                "你不能替代医生做最终诊断；如果存在胸痛、呼吸困难、持续高热、意识障碍、抽搐、"
                "大出血等高风险情况，要优先提示尽快线下就医或急诊处理。"
            ),
            temperature=0.30,
            top_p=0.80,
            is_active=1,
        )
    )
    db.commit()


ADMIN_TABLE_CONFIG = {
    "users": {"label": "用户基础表", "model": User, "display": "username", "description": "维护平台所有账号、角色、状态和创建时间。"},
    "doctors": {"label": "医生扩展表", "model": Doctor, "display": "title", "description": "管理医生执业信息、所属科室、擅长领域与简介。"},
    "patients": {"label": "患者扩展表", "model": Patient, "display": "occupation", "description": "管理患者基础档案，包括血型、过敏史、慢病史等。"},
    "departments": {"label": "科室字典表", "model": Department, "display": "name", "description": "维护医院科室编码、名称与简介。"},
    "diseases": {"label": "疾病知识库", "model": Disease, "display": "name", "description": "维护疾病名称、ICD 编码、典型症状与治疗建议。"},
    "drugs": {"label": "药品信息表", "model": Drug, "display": "name", "description": "维护药品基本信息、说明、规格及生产商。"},
    "drug_interactions": {"label": "药物相互作用", "model": DrugInteraction, "display": "interaction_desc", "description": "维护药物配伍禁忌、风险等级和证据级别。"},
    "consultations": {"label": "问诊会话", "model": Consultation, "display": "consultation_no", "description": "管理患者问诊主表，包括分诊等级、接诊状态和来源端。"},
    "chat_logs": {"label": "对话日志", "model": ChatLog, "display": "content", "description": "记录患者、医生、AI 三方问诊过程中的详细消息内容。"},
    "medical_records": {"label": "电子病历", "model": MedicalRecord, "display": "diagnosis_result", "description": "保存 SOAP 生成结果、结构化病历字段和病历正文。"},
    "appointments": {"label": "预约挂号", "model": Appointment, "display": "appointment_no", "description": "管理预约单号、患者、医生、科室和预约状态。"},
    "health_metrics": {"label": "健康指标", "model": HealthMetric, "display": "metric_type", "description": "维护患者体温、心率、体重等健康监测数据。"},
    "vector_store": {"label": "向量索引映射", "model": VectorStore, "display": "chunk_id", "description": "记录 RAG 向量切片与业务数据之间的映射关系。"},
    "model_prompts": {"label": "提示词模板", "model": ModelPrompt, "display": "scene", "description": "管理系统提示词模板、版本及生效状态。"},
    "operation_logs": {"label": "操作审计日志", "model": OperationLog, "display": "action", "description": "记录后台操作、访问对象和审计明细。"},
    "feedbacks": {"label": "用户反馈", "model": Feedback, "display": "feedback_text", "description": "记录用户评分、反馈内容及 RLHF 训练素材。"},
}

TABLE_NAME_TO_KEY = {config["model"].__tablename__: key for key, config in ADMIN_TABLE_CONFIG.items()}


def ensure_default_admin_account(db: Session) -> None:
    boss_user = db.query(User).filter(User.username == "boss").first()
    if not boss_user:
        boss_user = User(username="boss", password_hash=hash_password("123456"), role="admin", status=1)
        db.add(boss_user)
        db.flush()
    else:
        if not verify_password("123456", boss_user.password_hash):
            boss_user.password_hash = hash_password("123456")
        if boss_user.role != "admin":
            boss_user.role = "admin"
    doctor_profile = db.query(Doctor).filter(Doctor.user_id == boss_user.id).first()
    if not doctor_profile:
        db.add(Doctor(user_id=boss_user.id, title="系统管理员", expertise="后台管理", profile="系统后台管理员账号", license_no="ADMIN-BOSS"))
    db.commit()


def get_admin_table_config(table_key: str) -> dict:
    config = ADMIN_TABLE_CONFIG.get(table_key)
    if not config:
        raise HTTPException(status_code=404, detail="未找到对应的数据表配置")
    return config


def get_column_kind(column) -> str:
    try:
        python_type = column.type.python_type
    except Exception:
        python_type = None
    if hasattr(column.type, "enums"):
        return "enum"
    if python_type in {int}:
        return "integer"
    if python_type in {float, Decimal}:
        return "number"
    if python_type is bool:
        return "boolean"
    if python_type is datetime:
        return "datetime"
    if python_type is date:
        return "date"
    if column.type.__class__.__name__.upper() == "JSON":
        return "json"
    if python_type in {dict, list}:
        return "json"
    if "TEXT" in column.type.__class__.__name__.upper():
        return "textarea"
    return "text"


def serialize_scalar(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def get_lookup_options(db: Session, column) -> list[dict]:
    if not column.foreign_keys:
        return []
    foreign_key = next(iter(column.foreign_keys))
    target_table_name = foreign_key.column.table.name
    target_key = TABLE_NAME_TO_KEY.get(target_table_name)
    if not target_key:
        return []
    target_config = ADMIN_TABLE_CONFIG[target_key]
    target_model = target_config["model"]
    display_column = target_config["display"]
    rows = db.query(target_model).order_by(target_model.id.desc()).limit(200).all()
    options = []
    for row in rows:
        display_value = getattr(row, display_column, "") if hasattr(row, display_column) else ""
        options.append({"value": row.id, "label": f"{row.id} - {display_value or target_model.__tablename__}"})
    return options


def get_related_table_key(column) -> Optional[str]:
    if not column.foreign_keys:
        return None
    foreign_key = next(iter(column.foreign_keys))
    return TABLE_NAME_TO_KEY.get(foreign_key.column.table.name)


def serialize_admin_table_meta(db: Session, table_key: str) -> dict:
    config = get_admin_table_config(table_key)
    model = config["model"]
    columns = []
    editable_count = 0
    relation_count = 0
    for column in model.__table__.columns:
        is_editable = not column.primary_key and column.name not in {"created_at", "updated_at"}
        related_table = get_related_table_key(column)
        if is_editable:
            editable_count += 1
        if related_table:
            relation_count += 1
        columns.append(
            {
                "name": column.name,
                "label": column.name,
                "kind": get_column_kind(column),
                "nullable": column.nullable,
                "primary_key": column.primary_key,
                "editable": is_editable,
                "is_foreign_key": bool(related_table),
                "related_table": related_table,
                "enum_values": list(getattr(column.type, "enums", []) or []),
                "options": get_lookup_options(db, column),
            }
        )
    return {
        "key": table_key,
        "label": config["label"],
        "description": config.get("description", ""),
        "row_count": db.query(model).count(),
        "editable_count": editable_count,
        "relation_count": relation_count,
        "columns": columns,
    }


def serialize_admin_row(instance, columns: list) -> dict:
    payload = {}
    for column in columns:
        payload[column.name] = serialize_scalar(getattr(instance, column.name))
    return payload


def build_admin_row_detail(table_key: str, row) -> dict:
    if table_key == "consultations":
        return {
            "title": row.consultation_no,
            "blocks": [
                {"label": "患者", "value": row.patient.user.username if row.patient and row.patient.user else "未知患者"},
                {"label": "接诊医生", "value": row.doctor.user.username if row.doctor and row.doctor.user else "尚未接诊"},
                {"label": "当前状态", "value": row.status},
                {"label": "分诊等级", "value": TRIAGE_LABELS.get(row.triage_level, row.triage_level)},
                {"label": "消息条数", "value": str(len(row.chat_logs or []))},
                {"label": "电子病历", "value": f"病历 #{row.medical_record.id}" if row.medical_record else "尚未生成"},
            ],
        }
    if table_key == "medical_records":
        return {
            "title": f"病历 #{row.id}",
            "blocks": [
                {"label": "关联会话", "value": row.consultation.consultation_no if row.consultation else "暂无"},
                {"label": "患者", "value": row.consultation.patient.user.username if row.consultation and row.consultation.patient and row.consultation.patient.user else "未知患者"},
                {"label": "诊断结果", "value": row.diagnosis_result or "暂无"},
                {"label": "主诉", "value": row.chief_complaint or "暂无"},
                {"label": "现病史", "value": row.present_illness or "暂无"},
                {"label": "治疗建议", "value": row.treatment_plan or "暂无"},
            ],
            "markdown": markdown_report_from_record(row),
        }
    if table_key == "chat_logs":
        consultation_no = row.consultation.consultation_no if row.consultation else "未知会话"
        patient_name = row.consultation.patient.user.username if row.consultation and row.consultation.patient and row.consultation.patient.user else "未知患者"
        return {
            "title": f"消息 #{row.id}",
            "blocks": [
                {"label": "所属会话", "value": consultation_no},
                {"label": "患者", "value": patient_name},
                {"label": "发送方", "value": row.sender_type},
                {"label": "消息类型", "value": row.message_type},
                {"label": "发送时间", "value": serialize_scalar(row.created_at)},
                {"label": "消息内容", "value": row.content},
            ],
        }
    return {"title": f"{table_key} #{getattr(row, 'id', '')}", "blocks": []}


def normalize_admin_value(column, value):
    if value == "" or value is None:
        return None if column.nullable else value
    kind = get_column_kind(column)
    if kind == "integer":
        return int(value)
    if kind == "number":
        return Decimal(str(value))
    if kind == "boolean":
        return bool(value)
    if kind == "datetime":
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if kind == "date":
        return date.fromisoformat(str(value))
    if kind == "json":
        if isinstance(value, str):
            return json.loads(value) if value.strip() else None
        return value
    return value


def apply_admin_payload(instance, payload: dict) -> None:
    for column in instance.__table__.columns:
        if column.primary_key or column.name in {"created_at", "updated_at"}:
            continue
        if column.name not in payload:
            continue
        setattr(instance, column.name, normalize_admin_value(column, payload[column.name]))


def get_user_or_404(db: Session, user_id: int) -> User:
    user = (
        db.query(User)
        .options(joinedload(User.patient_profile), joinedload(User.doctor_profile))
        .filter(User.id == user_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(http_bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或令牌缺失")

    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload.get("sub"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌无效或已过期") from exc

    return get_user_or_404(db, user_id)


def get_current_patient(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "patient" or not current_user.patient_profile:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅患者可访问")
    return current_user


def get_current_doctor(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "doctor" or not current_user.doctor_profile:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅医生可访问")
    return current_user


def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin" or current_user.username != "boss":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可访问")
    return current_user


def parse_optional_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    return datetime.fromisoformat(value).date()


def validate_register_role(role: str) -> str:
    normalized = (role or "").strip().lower()
    if normalized not in {"patient", "doctor"}:
        raise HTTPException(status_code=400, detail="注册角色仅支持患者或医生")
    return normalized


def validate_login_role(role: str) -> str:
    normalized = (role or "").strip().lower()
    if normalized not in {"patient", "doctor"}:
        raise HTTPException(status_code=400, detail="登录时请明确选择患者入口或医生入口")
    return normalized


def build_auth_payload(user: User) -> dict:
    return {
        "message": "登录成功",
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "token": create_access_token(user),
    }


def resolve_patient_from_user(current_user: User) -> Patient:
    if not current_user.patient_profile:
        raise HTTPException(status_code=400, detail="当前用户不是患者")
    return current_user.patient_profile


def resolve_doctor_from_user(current_user: User) -> Doctor:
    if not current_user.doctor_profile:
        raise HTTPException(status_code=400, detail="当前用户不是医生")
    return current_user.doctor_profile


def call_model(prompt: str, temperature: float = 0.3) -> str:
    runtime_config = load_runtime_config()
    effective_temperature = float(runtime_config.get("temperature", temperature))
    effective_top_p = float(runtime_config.get("top_p", 0.8))
    prompt_prefix = runtime_config.get("prompt_prefix", "")
    final_prompt = f"{prompt_prefix}\n{prompt}".strip() if prompt_prefix else prompt
    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": final_prompt,
                "stream": False,
                "options": {"temperature": effective_temperature, "top_p": effective_top_p},
            },
            timeout=180,
        )
        response.raise_for_status()
        text = response.json().get("response", "")
        return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    except Exception as exc:
        return f"模型调用失败：{exc}"


def extract_section(text: str, title: str) -> str:
    pattern = rf"【{re.escape(title)}】\s*(.*?)(?=\n【[^】]+】|\Z)"
    match = re.search(pattern, text, flags=re.S)
    return (match.group(1).strip() if match else "")


def normalize_block_text(value: str, fallback: str) -> str:
    cleaned = (value or "").strip()
    return cleaned if cleaned else fallback


def build_patient_reply_fallback(raw_text: str, latest_question: str, triage_level: str) -> str:
    cleaned = (raw_text or "").strip()
    if cleaned and "【初步判断】" not in cleaned and len(cleaned) >= 24:
        return cleaned

    triage_text = TRIAGE_LABELS.get(triage_level, "一般")
    latest_question = latest_question.strip() or "当前尚未提供有效主诉。"
    if triage_level in {"high", "critical"}:
        return (
            f"我先帮您梳理一下，您这次提到的主要不适是：{latest_question}。"
            f"从当前描述看，分诊关注级别偏向“{triage_text}”，需要优先留意病情有没有继续加重。\n\n"
            "想再确认两个关键点：这个症状是突然出现还是逐渐加重的？另外现在有没有胸痛、呼吸困难、持续高热、意识不清、抽搐或明显出血这类情况。"
            "如果有上述任一危险信号，建议尽快线下就医或直接前往急诊。"
        )

    return (
        f"收到，您现在主要提到的是：{latest_question}。"
        "为了更准确判断接下来应该挂哪个科、是否需要尽快就医，我先继续帮您把信息补齐。\n\n"
        "我想先追问您三点："
        "第一，这个症状持续多久了，是一直存在还是间断出现；"
        "第二，目前有没有伴随发热、咳嗽、恶心、腹泻、头晕、疼痛加重这些情况；"
        "第三，您以前有没有类似发作，或者本身有慢病、过敏史、近期正在服药？"
    )


def build_doctor_reply_fallback(raw_text: str, consultation: Consultation, instruction: str) -> str:
    summary = extract_section(raw_text, "病情摘要")
    follow_up = extract_section(raw_text, "建议追问")
    differential = extract_section(raw_text, "初步鉴别")
    plan = extract_section(raw_text, "处置建议")
    risk = extract_section(raw_text, "风险提示")

    if all([summary, follow_up, differential, plan, risk]):
        return raw_text.strip()

    plain_text = consultation_plain_text(consultation)
    patient_lines = [log.content for log in consultation.chat_logs if log.sender_type == "patient"]
    latest_patient_text = patient_lines[-1] if patient_lines else "暂无患者补充信息。"
    triage_text = TRIAGE_LABELS.get(consultation.triage_level, consultation.triage_level or "一般")

    fallback_summary = summary or (
        f"当前对话提示患者主要问题为：{latest_patient_text}。"
        f"系统分诊级别参考为“{triage_text}”，现阶段更适合做辅助判断和继续追问，不宜直接下最终诊断。"
    )
    fallback_follow_up = follow_up or "\n".join(
        [
            "- 请补充症状起始时间、持续时长及变化趋势。",
            "- 请确认是否存在发热、疼痛加重、呼吸困难、呕吐、腹泻或神经系统症状。",
            "- 请补充既往类似发作史、慢病史、过敏史及近期用药情况。",
        ]
    )
    fallback_differential = differential or "\n".join(
        [
            "- 可结合主诉考虑常见相关疾病方向，建议与临床查体和检查结果综合判断。",
            "- 当前信息更适合作为初步鉴别参考，不建议替代正式临床诊断。",
        ]
    )
    fallback_plan = plan or (
        f"结合医生当前问题“{instruction.strip() or '请评估当前病情'}”，建议继续完善病史采集，必要时结合线下查体及基础检查后再明确处理方案。"
    )
    fallback_risk = risk or "如患者出现胸痛、呼吸困难、意识改变、抽搐、持续高热或生命体征异常，建议优先排查急危重症。"

    return "\n".join(
        [
            "【病情摘要】",
            fallback_summary,
            "",
            "【建议追问】",
            fallback_follow_up,
            "",
            "【初步鉴别】",
            fallback_differential,
            "",
            "【处置建议】",
            fallback_plan,
            "",
            "【风险提示】",
            fallback_risk,
            "",
            "【问诊摘录】",
            normalize_block_text(plain_text[:300], "暂无问诊摘录。"),
        ]
    ).strip()


def serialize_message(log: ChatLog) -> dict:
    role_map = {
        "patient": "patient",
        "doctor": "doctor",
        "ai": "ai",
        "system": "system",
    }
    sender_name_map = {
        "patient": "患者",
        "doctor": "医生",
        "ai": "AI 助手",
        "system": "系统",
    }
    return {
        "id": log.id,
        "role": role_map.get(log.sender_type, "system"),
        "content": log.content,
        "sender_name": sender_name_map.get(log.sender_type, "系统"),
        "created_at": log.created_at,
    }


def get_consultation_or_404(db: Session, session_id: int) -> Consultation:
    consultation = (
        db.query(Consultation)
        .options(
            joinedload(Consultation.patient).joinedload(Patient.user),
            joinedload(Consultation.doctor).joinedload(Doctor.user),
            joinedload(Consultation.chat_logs),
            joinedload(Consultation.medical_record),
        )
        .filter(Consultation.id == session_id)
        .first()
    )
    if not consultation:
        raise HTTPException(status_code=404, detail="问诊会话不存在")
    return consultation


def ensure_consultation_access(current_user: User, consultation: Consultation) -> None:
    if current_user.patient_profile and consultation.patient_id != current_user.patient_profile.id:
        raise HTTPException(status_code=403, detail="无权访问该问诊会话")
    if current_user.doctor_profile and consultation.doctor_id not in {None, current_user.doctor_profile.id}:
        raise HTTPException(status_code=403, detail="当前会话已被其他医生接诊")


def build_reference_context(text: str) -> str:
    store = get_knowledge_vector_store()
    if store is None:
        return ""
    try:
        docs = store.similarity_search(text, k=3)
        return "\n".join(doc.page_content for doc in docs)
    except Exception:
        return ""


def extract_knowledge_hits(text: str, limit: int = 3) -> list[dict]:
    store = get_knowledge_vector_store()
    if store is None or not text.strip():
        return []
    try:
        docs = store.similarity_search(text, k=limit)
    except Exception:
        return []

    hits = []
    for index, doc in enumerate(docs, start=1):
        content = (doc.page_content or "").strip()
        if not content:
            continue
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        title = lines[0][:36] if lines else f"知识片段 {index}"
        preview = content[:180]
        hits.append(
            {
                "title": title,
                "preview": preview,
                "tag": "知识库命中",
            }
        )
    return hits


def get_knowledge_vector_store():
    global vector_store, embedding_model
    if vector_store is not None:
        return vector_store
    try:
        if embedding_model is None:
            embedding_model = HuggingFaceBgeEmbeddings(
                model_name="BAAI/bge-small-zh-v1.5",
                encode_kwargs={"normalize_embeddings": True},
            )
        vector_store = Chroma(
            collection_name=KNOWLEDGE_COLLECTION_NAME,
            persist_directory=CHROMA_DB_DIR,
            embedding_function=embedding_model,
        )
        return vector_store
    except Exception:
        return None


def get_case_vector_store():
    global case_vector_store, embedding_model
    if case_vector_store is not None:
        return case_vector_store
    try:
        if embedding_model is None:
            embedding_model = HuggingFaceBgeEmbeddings(
                model_name="BAAI/bge-small-zh-v1.5",
                encode_kwargs={"normalize_embeddings": True},
            )
        case_vector_store = Chroma(
            collection_name=CASE_COLLECTION_NAME,
            persist_directory=CHROMA_DB_DIR,
            embedding_function=embedding_model,
        )
        return case_vector_store
    except Exception:
        return None


def normalize_similarity_score(distance: Optional[float]) -> float:
    if distance is None:
        return 0.0
    score = 1 / (1 + max(distance, 0))
    return round(max(0.0, min(score, 0.99)), 2)


def infer_diagnosis_direction(text: str, diagnosis_result: str = "") -> str:
    combined = f"{text}\n{diagnosis_result}".strip()
    matched = []
    for rule in DISEASE_RULES:
        keyword_hits = sum(1 for keyword in rule["keywords"] if keyword in combined)
        if rule["name"] in combined or keyword_hits >= 2:
            matched.append(rule["name"])
    if matched:
        return "、".join(matched[:2])
    return summarize_text((diagnosis_result or "").strip(), 18) if diagnosis_result else "常见门诊疾病方向"


def build_similarity_reason(current_consultation: Consultation, record: MedicalRecord) -> dict:
    current_keywords = extract_patient_symptom_keywords(current_consultation)
    history_keywords = extract_patient_symptom_keywords(record.consultation) if record.consultation else []
    common_keywords = [keyword for keyword in current_keywords if keyword in history_keywords][:5]
    current_triage = TRIAGE_LABELS.get(current_consultation.triage_level, current_consultation.triage_level or "一般")
    history_triage = (
        TRIAGE_LABELS.get(record.consultation.triage_level, record.consultation.triage_level)
        if record.consultation else "一般"
    )
    same_triage = current_triage == history_triage
    current_direction = infer_diagnosis_direction(consultation_plain_text(current_consultation))
    history_direction = infer_diagnosis_direction(
        build_case_index_text(record),
        record.diagnosis_result or "",
    )
    direction_similar = current_direction == history_direction or any(
        item in history_direction for item in current_direction.split("、") if item
    )
    summary_parts = []
    if common_keywords:
        summary_parts.append(f"共同症状关键词：{'、'.join(common_keywords)}")
    if same_triage:
        summary_parts.append(f"相近分诊等级：当前与历史病例均为“{current_triage}”")
    else:
        summary_parts.append(f"分诊等级接近：当前为“{current_triage}”，历史为“{history_triage}”")
    if direction_similar:
        summary_parts.append(f"相近诊断方向：{history_direction}")
    else:
        summary_parts.append(f"历史病例诊断方向：{history_direction}")
    ranking_tags = []
    if common_keywords:
        ranking_tags.append(f"症状重合 {len(common_keywords)} 项")
    if same_triage:
        ranking_tags.append("分诊等级接近")
    if direction_similar:
        ranking_tags.append("诊断方向相近")
    return {
        "common_keywords": common_keywords,
        "current_triage": current_triage,
        "history_triage": history_triage,
        "same_triage": same_triage,
        "current_direction": current_direction,
        "history_direction": history_direction,
        "ranking_tags": ranking_tags,
        "summary": "；".join(summary_parts),
    }


def build_case_index_text(record: MedicalRecord) -> str:
    consultation = record.consultation
    patient = consultation.patient if consultation else None
    department = consultation.doctor.department.name if consultation and consultation.doctor and consultation.doctor.department else ""
    soap_json = record.soap_json if isinstance(record.soap_json, dict) else {}
    record_fields = soap_json.get("record_fields", {}) if isinstance(soap_json, dict) else {}
    return "\n".join(
        [
            f"主诉：{record_fields.get('chief_complaint') or record.chief_complaint or ''}",
            f"现病史：{record_fields.get('present_illness') or record.present_illness or ''}",
            f"既往史：{record_fields.get('past_history') or record.past_history or ''}",
            f"过敏史：{record_fields.get('allergy_history') or (patient.allergies if patient else '') or ''}",
            f"诊断意见：{record_fields.get('diagnosis_opinion') or record.diagnosis_result or ''}",
            f"处理意见：{record_fields.get('handling_opinion') or record.treatment_plan or ''}",
            f"推荐科室：{department}",
        ]
    )


def build_case_metadata(record: MedicalRecord) -> dict:
    consultation = record.consultation
    patient = consultation.patient if consultation else None
    triage = consultation.triage_level if consultation else ""
    soap_json = record.soap_json if isinstance(record.soap_json, dict) else {}
    return {
        "record_id": int(record.id),
        "consultation_id": int(record.consultation_id),
        "patient_name": consultation.patient.user.username if consultation and consultation.patient and consultation.patient.user else "",
        "chief_complaint": record.chief_complaint or "",
        "diagnosis_result": record.diagnosis_result or "",
        "triage_level": triage or "",
        "department": consultation.doctor.department.name if consultation and consultation.doctor and consultation.doctor.department else "",
        "keywords": " ".join(extract_patient_symptom_keywords(consultation)) if consultation else "",
        "record_fields": json.dumps(soap_json.get("record_fields", {}), ensure_ascii=False) if isinstance(soap_json, dict) else "{}",
        "allergies": patient.allergies if patient else "",
        "chronic_history": patient.chronic_history if patient else "",
    }


def index_medical_record_for_rag(db: Session, record: MedicalRecord) -> None:
    store = get_case_vector_store()
    if not store or not record.id:
        return
    chunk_id = f"medical_record:{record.id}"
    text = build_case_index_text(record)
    metadata = build_case_metadata(record)
    try:
        store.delete(ids=[chunk_id])
    except Exception:
        pass
    store.add_texts(texts=[text], metadatas=[metadata], ids=[chunk_id])

    mapping = (
        db.query(VectorStore)
        .filter(VectorStore.biz_type == "medical_record", VectorStore.biz_id == record.id, VectorStore.chunk_id == chunk_id)
        .first()
    )
    if not mapping:
        mapping = VectorStore(biz_type="medical_record", biz_id=record.id, chunk_id=chunk_id)
        db.add(mapping)
    mapping.metadata_json = metadata


def ensure_case_vector_index(db: Session) -> None:
    store = get_case_vector_store()
    if not store:
        return
    records = (
        db.query(MedicalRecord)
        .options(
            joinedload(MedicalRecord.consultation)
            .joinedload(Consultation.patient)
            .joinedload(Patient.user),
            joinedload(MedicalRecord.consultation)
            .joinedload(Consultation.doctor)
            .joinedload(Doctor.department),
        )
        .join(Consultation, Consultation.id == MedicalRecord.consultation_id)
        .filter(Consultation.status == "completed")
        .all()
    )
    existing_ids = {
        item.biz_id
        for item in db.query(VectorStore).filter(VectorStore.biz_type == "medical_record").all()
    }
    changed = False
    for record in records:
        if record.id in existing_ids:
            continue
        index_medical_record_for_rag(db, record)
        changed = True
    if changed:
        db.commit()


def fallback_similar_cases(db: Session, consultation: Consultation, limit: int = 3) -> list[dict]:
    current_text = consultation_plain_text(consultation)
    current_keywords = set(extract_patient_symptom_keywords(consultation))
    records = (
        db.query(MedicalRecord)
        .options(
            joinedload(MedicalRecord.consultation)
            .joinedload(Consultation.patient)
            .joinedload(Patient.user),
            joinedload(MedicalRecord.consultation)
            .joinedload(Consultation.doctor)
            .joinedload(Doctor.department),
        )
        .join(Consultation, Consultation.id == MedicalRecord.consultation_id)
        .filter(Consultation.status == "completed", MedicalRecord.consultation_id != consultation.id)
        .order_by(MedicalRecord.created_at.desc())
        .limit(50)
        .all()
    )
    ranked = []
    for record in records:
        record_text = build_case_index_text(record)
        overlap = len(current_keywords.intersection(set(extract_patient_symptom_keywords(record.consultation))))
        score = overlap * 25
        for term in [record.chief_complaint or "", record.diagnosis_result or ""]:
            if term and term in current_text:
                score += 15
        score += min(len(set(current_text.split()).intersection(set(record_text.split()))), 20)
        if score <= 0:
            continue
        ranked.append((score, record))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [serialize_similar_case(item[1], round(min(item[0] / 100, 0.95), 2), "fallback", consultation) for item in ranked[:limit]]


def serialize_similar_case(record: MedicalRecord, score: float, source: str, current_consultation: Optional[Consultation] = None) -> dict:
    consultation = record.consultation
    triage = TRIAGE_LABELS.get(consultation.triage_level, consultation.triage_level) if consultation else ""
    record_fields = record.soap_json.get("record_fields", {}) if isinstance(record.soap_json, dict) else {}
    similarity_reason = build_similarity_reason(current_consultation, record) if current_consultation else {}
    return {
        "record_id": record.id,
        "consultation_id": record.consultation_id,
        "consultation_no": consultation.consultation_no if consultation else "",
        "patient_name": consultation.patient.user.username if consultation and consultation.patient and consultation.patient.user else "患者",
        "triage_label": triage,
        "department": consultation.doctor.department.name if consultation and consultation.doctor and consultation.doctor.department else "未分科",
        "chief_complaint": record_fields.get("chief_complaint") or record.chief_complaint or "暂无",
        "diagnosis_result": record_fields.get("diagnosis_opinion") or record.diagnosis_result or "暂无",
        "treatment_plan": record_fields.get("handling_opinion") or record.treatment_plan or "暂无",
        "similarity": score,
        "source": source,
        "similarity_reason": similarity_reason,
        "created_at": record.created_at,
    }


def search_similar_cases(db: Session, consultation: Consultation, limit: int = 3) -> list[dict]:
    ensure_case_vector_index(db)
    store = get_case_vector_store()
    query_text = consultation_plain_text(consultation)
    if not query_text.strip():
        return []
    if store:
        try:
            results = store.similarity_search_with_score(query_text, k=limit + 4)
            record_ids = []
            score_map = {}
            for doc, distance in results:
                metadata = doc.metadata or {}
                consultation_id = int(metadata.get("consultation_id", 0) or 0)
                record_id = int(metadata.get("record_id", 0) or 0)
                if not record_id or consultation_id == consultation.id or record_id in score_map:
                    continue
                record_ids.append(record_id)
                score_map[record_id] = normalize_similarity_score(distance)
            if record_ids:
                records = (
                    db.query(MedicalRecord)
                    .options(
                        joinedload(MedicalRecord.consultation)
                        .joinedload(Consultation.patient)
                        .joinedload(Patient.user),
                        joinedload(MedicalRecord.consultation)
                        .joinedload(Consultation.doctor)
                        .joinedload(Doctor.department),
                    )
                    .filter(MedicalRecord.id.in_(record_ids))
                    .all()
                )
                record_map = {record.id: record for record in records}
                payload = []
                for record_id in record_ids[:limit]:
                    record = record_map.get(record_id)
                    if record:
                        payload.append(serialize_similar_case(record, score_map.get(record_id, 0.0), "vector", consultation))
                if payload:
                    return payload
        except Exception:
            pass
    return fallback_similar_cases(db, consultation, limit=limit)


def build_ai_patient_reply(history_logs: list[ChatLog], latest_question: str) -> str:
    prompt_lines = [
        "你是一位谨慎、专业、会循序渐进追问的中文门诊预问诊 AI 助手。",
        "你的任务是通过自然对话逐步收集病情信息，帮助患者更清楚地描述症状，而不是每一轮都机械输出固定模板。",
        "请优先根据患者刚刚提供的信息，提出 2 到 3 个最关键、最有信息量的追问问题，语气自然、温和，像真实分诊台。",
        "只有在信息相对充分，或者已经出现明显风险信号时，再简短给出初步判断和建议。",
        "不要每次都输出【初步判断】【关键信息】【还需补充】【建议处理】【风险提醒】这类固定标题；除非本轮确实适合做总结。",
        "请务必使用中文回答，不要替代医生做确定性诊断，不要编造检查结果。",
        "如果出现胸痛、呼吸困难、意识异常、抽搐、大出血、持续高热等危险信号，必须明确建议尽快线下就医或急诊。",
        "输出风格要求：1 到 2 段自然中文，必要时穿插 2 到 3 个追问点，避免模板腔。",
        "",
        "【参考知识】",
        build_reference_context(latest_question),
        "",
        "【最近对话】",
    ]
    for log in history_logs:
        speaker = {"patient": "患者", "doctor": "医生", "ai": "AI 助手"}.get(log.sender_type, "系统")
        prompt_lines.append(f"{speaker}: {log.content}")
    prompt_lines.append("AI 助手：")
    raw_text = call_model("\n".join(prompt_lines), temperature=0.3)
    triage_level = infer_triage_level(latest_question)
    return build_patient_reply_fallback(raw_text, latest_question, triage_level)


def build_ai_doctor_reply(consultation: Consultation, instruction: str) -> str:
    history = []
    for log in sorted(consultation.chat_logs, key=lambda item: item.id):
        speaker = {"patient": "患者", "doctor": "医生", "ai": "AI 助手"}.get(log.sender_type, "系统")
        history.append(f"{speaker}: {log.content}")

    prompt = "\n".join(
        [
            "你是医生的临床辅助 AI。",
            "请基于病史和对话，用中文给医生一个谨慎、结构化的辅助意见。",
            "不要编造检查结果，不要输出与病史无关的内容，不要给出最终确诊语气。",
            "请按以下结构输出：",
            "【病情摘要】概括主诉、伴随症状和当前风险。",
            "【建议追问】列出 3-5 个最有价值的问题。",
            "【初步鉴别】给出 3 个以内可能方向，并简述依据。",
            "【处置建议】说明下一步检查或对症处理建议。",
            "【风险提示】明确需要优先排查的危险情况。",
            "",
            "【医生当前问题】",
            instruction,
            "",
            "【问诊记录】",
            "\n".join(history),
            "",
            "AI 助手：",
        ]
    )
    raw_text = call_model(prompt, temperature=0.2)
    return build_doctor_reply_fallback(raw_text, consultation, instruction)


def consultation_plain_text(consultation: Consultation) -> str:
    parts = []
    for log in sorted(consultation.chat_logs, key=lambda item: item.id):
        speaker = {"patient": "患者", "doctor": "医生", "ai": "AI", "system": "系统"}.get(log.sender_type, "系统")
        parts.append(f"{speaker}: {log.content}")
    return "\n".join(parts)


def ensure_reference_knowledge(db: Session) -> None:
    if db.query(Department).count() == 0:
        for index, item in enumerate(DEPARTMENT_RULES, start=1):
            db.add(Department(code=f"DEP{index:03d}", name=item["name"], description=item["description"]))
    if db.query(Disease).count() == 0:
        for index, item in enumerate(DISEASE_RULES, start=1):
            db.add(
                Disease(
                    icd_code=f"TMP{index:03d}",
                    name=item["name"],
                    symptoms="、".join(item["keywords"]),
                    treatment_plan=item["basis"],
                )
            )
    db.commit()


def ensure_default_interactions(db: Session) -> None:
    if db.query(DrugInteraction).count() > 0:
        return
    db.add(
        DrugInteraction(
            drug_a_id=1,
            drug_b_id=1,
            severity="contraindicated",
            interaction_desc="示例规则：头孢类药物用药期间应避免饮酒或含酒精制剂。",
            evidence_level="B",
        )
    )
    try:
        db.commit()
    except Exception:
        db.rollback()


def check_prescription_interactions(db: Session, items: list[PrescriptionItemRequest]) -> list[dict]:
    alerts = []
    names = [item.drug_name.strip() for item in items if item.drug_name.strip()]
    if not names:
        return alerts

    lowered_names = [name.lower() for name in names]
    if any("头孢" in name for name in names) and any(keyword in name for name in names for keyword in ["酒", "乙醇", "藿香正气"]):
        alerts.append(
            {
                "severity": "contraindicated",
                "pair": ["头孢类", "含酒精制剂"],
                "description": "头孢类药物与酒精或含酒精制剂同时使用存在双硫仑样反应风险。",
            }
        )

    db_drugs = db.query(Drug).filter(Drug.name.in_(names)).all()
    drug_map = {drug.name: drug.id for drug in db_drugs}
    if len(drug_map) >= 2:
        ids = list(drug_map.values())
        interactions = (
            db.query(DrugInteraction)
            .filter(DrugInteraction.drug_a_id.in_(ids), DrugInteraction.drug_b_id.in_(ids))
            .all()
        )
        reverse_map = {value: key for key, value in drug_map.items()}
        for item in interactions:
            alerts.append(
                {
                    "severity": item.severity,
                    "pair": [reverse_map.get(item.drug_a_id, str(item.drug_a_id)), reverse_map.get(item.drug_b_id, str(item.drug_b_id))],
                    "description": item.interaction_desc,
                }
            )

    if any("华法林" in name for name in names) and any("阿司匹林" in name for name in names):
        alerts.append(
            {
                "severity": "high",
                "pair": ["华法林", "阿司匹林"],
                "description": "抗凝药与抗血小板药物联用增加出血风险，需谨慎评估。",
            }
        )

    seen = set()
    deduped = []
    for item in alerts:
        key = (tuple(item["pair"]), item["description"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def ensure_default_interactions(db: Session) -> None:
    warfarin = db.query(Drug).filter(Drug.name == "华法林").first()
    aspirin = db.query(Drug).filter(Drug.name == "阿司匹林").first()

    if not warfarin:
        warfarin = Drug(name="华法林")
        db.add(warfarin)
    if not aspirin:
        aspirin = Drug(name="阿司匹林")
        db.add(aspirin)
    db.flush()

    interaction = (
        db.query(DrugInteraction)
        .filter(
            or_(
                and_(DrugInteraction.drug_a_id == warfarin.id, DrugInteraction.drug_b_id == aspirin.id),
                and_(DrugInteraction.drug_a_id == aspirin.id, DrugInteraction.drug_b_id == warfarin.id),
            )
        )
        .first()
    )
    if not interaction:
        db.add(
            DrugInteraction(
                drug_a_id=warfarin.id,
                drug_b_id=aspirin.id,
                severity="high",
                interaction_desc="抗凝药与抗血小板药联用可能增加出血风险，需加强监测。",
                evidence_level="B",
            )
        )
    db.commit()


def normalize_drug_name(value: str) -> str:
    return re.sub(r"\s+", "", (value or "").lower())


def check_prescription_interactions(db: Session, items: list[PrescriptionItemRequest]) -> list[dict]:
    alerts = []
    names = [item.drug_name.strip() for item in items if item.drug_name and item.drug_name.strip()]
    if not names:
        return alerts

    normalized_items = [
        normalize_drug_name(" ".join([item.drug_name or "", item.notes or "", item.dosage or "", item.frequency or "", item.duration or ""]))
        for item in items
    ]
    cephalosporin_keywords = [
        "头孢",
        "头孢克肟",
        "头孢呋辛",
        "头孢曲松",
        "头孢地尼",
        "ceph",
    ]
    alcohol_keywords = [
        "酒",
        "乙醇",
        "酒精",
        "含酒",
        "藿香正气",
        "alcohol",
        "ethanol",
    ]

    has_cephalosporin = any(any(keyword in text for keyword in cephalosporin_keywords) for text in normalized_items)
    has_alcohol = any(any(keyword in text for keyword in alcohol_keywords) for text in normalized_items)
    if has_cephalosporin and has_alcohol:
        alerts.append(
            {
                "severity": "contraindicated",
                "pair": ["头孢类", "酒精/含酒制剂"],
                "description": "头孢类药物合并酒精或含酒制剂可能出现双硫仑样反应风险。",
            }
        )

    db_drugs = db.query(Drug).all()
    id_name_map = {}
    for input_name in names:
        input_norm = normalize_drug_name(input_name)
        for drug in db_drugs:
            drug_norm = normalize_drug_name(drug.name)
            if not drug_norm:
                continue
            if input_norm == drug_norm or input_norm in drug_norm or drug_norm in input_norm:
                id_name_map[drug.id] = drug.name
                break

    drug_ids = list(id_name_map.keys())
    if len(drug_ids) >= 2:
        interactions = (
            db.query(DrugInteraction)
            .filter(
                or_(
                    and_(DrugInteraction.drug_a_id.in_(drug_ids), DrugInteraction.drug_b_id.in_(drug_ids)),
                    and_(DrugInteraction.drug_b_id.in_(drug_ids), DrugInteraction.drug_a_id.in_(drug_ids)),
                )
            )
            .all()
        )
        for item in interactions:
            alerts.append(
                {
                    "severity": item.severity,
                    "pair": [id_name_map.get(item.drug_a_id, str(item.drug_a_id)), id_name_map.get(item.drug_b_id, str(item.drug_b_id))],
                    "description": item.interaction_desc,
                }
            )

    if any("华法林" in name for name in names) and any("阿司匹林" in name for name in names):
        alerts.append(
            {
                "severity": "high",
                "pair": ["华法林", "阿司匹林"],
                "description": "抗凝药与抗血小板药联用可能增加出血风险，需谨慎评估。",
            }
        )

    seen = set()
    deduped = []
    for item in alerts:
        pair = tuple(sorted(item.get("pair") or []))
        key = (pair, item.get("severity", ""))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def detect_keywords(text: str, keywords: list[str]) -> int:
    return sum(1 for keyword in keywords if keyword in text)


def extract_patient_symptom_keywords(consultation: Consultation) -> list[str]:
    text = " ".join(log.content for log in consultation.chat_logs if log.sender_type == "patient")
    candidates = [
        "发热", "高热", "咳嗽", "咳痰", "喉咙痛", "吞咽痛", "胸痛", "胸闷", "呼吸困难",
        "腹痛", "腹泻", "恶心", "呕吐", "头痛", "头晕", "流鼻涕", "鼻塞", "肌肉酸痛",
        "乏力", "过敏", "皮疹", "心悸",
    ]
    return [keyword for keyword in candidates if keyword in text]


def merge_lines_as_sentence(lines: list[str], fallback: str) -> str:
    merged = "；".join(item.strip().rstrip("。；") for item in lines if item and item.strip())
    return f"{merged}。" if merged else fallback


def build_record_fields(consultation: Consultation, support: dict, soap_payload: dict) -> dict:
    patient_messages = [log.content.strip() for log in consultation.chat_logs if log.sender_type == "patient" and log.content.strip()]
    doctor_messages = [log.content.strip() for log in consultation.chat_logs if log.sender_type == "doctor" and log.content.strip()]
    snapshot = build_consultation_snapshot(consultation, support)
    patient = consultation.patient
    top_diagnosis = snapshot["top_diagnosis"]
    diagnosis_basis = snapshot["top_diagnosis_basis"]
    plan_lines = soap_payload.get("plan", [])

    present_illness_lines = []
    if patient_messages:
        present_illness_lines.append(f"患者诉{patient_messages[0]}")
    if len(patient_messages) > 1:
        present_illness_lines.extend(patient_messages[1:3])
    if snapshot["symptom_summary"] and snapshot["symptom_summary"] != "症状信息待进一步补充":
        present_illness_lines.append(f"综合症状关键词为：{snapshot['symptom_summary']}")

    past_history = (patient.chronic_history or "").strip() if patient else ""
    allergy_history = (patient.allergies or "").strip() if patient else ""

    handling_lines = [
        f"建议优先至{snapshot['recommended_department']}进一步就诊。",
        plan_lines[1] if len(plan_lines) > 1 else "建议结合重点症状完善查体及必要检查。",
        doctor_messages[-1] if doctor_messages else plan_lines[-1] if plan_lines else "根据临床表现给予对症处理，并做好病情观察与随访。",
    ]

    return {
        "chief_complaint": snapshot["chief_complaint"],
        "present_illness": merge_lines_as_sentence(present_illness_lines, "现病史信息待结合问诊进一步完善。"),
        "past_history": past_history or "暂未提供明确慢病史或既往重大疾病史。",
        "allergy_history": allergy_history or "暂未提供明确药物或食物过敏史。",
        "diagnosis_opinion": f"目前初步考虑为{top_diagnosis}，依据：{diagnosis_basis}",
        "handling_opinion": merge_lines_as_sentence(handling_lines, "建议结合临床查体、必要辅助检查及病情变化制定进一步处理方案。"),
    }


def build_consultation_snapshot(consultation: Consultation, support: dict) -> dict:
    patient_messages = [log.content.strip() for log in consultation.chat_logs if log.sender_type == "patient" and log.content.strip()]
    latest_patient_message = patient_messages[-1] if patient_messages else "暂无患者补充信息。"
    chief_complaint = patient_messages[0] if patient_messages else "患者主诉信息待补充。"
    symptom_keywords = extract_patient_symptom_keywords(consultation)
    symptom_summary = "、".join(symptom_keywords[:6]) if symptom_keywords else "症状信息待进一步补充"
    top_disease = (support.get("top_diseases") or [{}])[0]
    department = support.get("department_recommendation", {}).get("name", "全科医学科")
    triage_text = TRIAGE_LABELS.get(consultation.triage_level, consultation.triage_level or "一般")
    return {
        "chief_complaint": chief_complaint,
        "latest_patient_message": latest_patient_message,
        "symptom_summary": symptom_summary,
        "triage_label": triage_text,
        "recommended_department": department,
        "top_diagnosis": top_disease.get("name", "待进一步鉴别"),
        "top_diagnosis_basis": top_disease.get("basis", "依据当前问诊信息综合判断。"),
    }


def recommend_department_and_diseases(db: Session, consultation: Consultation) -> dict:
    ensure_reference_knowledge(db)
    text = consultation_plain_text(consultation)
    department_scores = []
    for rule in DEPARTMENT_RULES:
        score = detect_keywords(text, rule["keywords"])
        if score > 0:
            matched_keywords = "、".join([keyword for keyword in rule["keywords"] if keyword in text][:3])
            department_scores.append(
                {
                    "name": rule["name"],
                    "score": score,
                    "reason": f"匹配症状：{matched_keywords}",
                }
            )
    if not department_scores:
        department_scores.append({"name": "全科医学科", "score": 1, "reason": "当前症状不典型，建议先由全科进行初筛。"})
    department_scores.sort(key=lambda item: item["score"], reverse=True)

    disease_candidates = []
    for rule in DISEASE_RULES:
        score = detect_keywords(text, rule["keywords"])
        if score > 0:
            disease_candidates.append(
                {
                    "name": rule["name"],
                    "department": rule["department"],
                    "score": score,
                    "basis": rule["basis"],
                    "confidence": min(0.45 + score * 0.12, 0.92),
                }
            )

    if len(disease_candidates) < 5:
        disease_rows = db.query(Disease).limit(10).all()
        for disease in disease_rows:
            keywords = [item.strip() for item in (disease.symptoms or "").replace("，", "、").split("、") if item.strip()]
            score = detect_keywords(text, keywords)
            if score > 0 and not any(item["name"] == disease.name for item in disease_candidates):
                disease_candidates.append(
                    {
                        "name": disease.name,
                        "department": department_scores[0]["name"],
                        "score": score,
                        "basis": disease.treatment_plan or "与问诊关键词部分匹配。",
                        "confidence": min(0.4 + score * 0.1, 0.88),
                    }
                )

    disease_candidates.sort(key=lambda item: item["score"], reverse=True)
    top5 = []
    for item in disease_candidates[:5]:
        top5.append(
            {
                "name": item["name"],
                "department": item["department"],
                "basis": item["basis"],
                "confidence": round(item["confidence"], 2),
            }
        )

    return {
        "department_recommendation": department_scores[0],
        "department_candidates": department_scores[:3],
        "top_diseases": top5,
        "similar_cases": search_similar_cases(db, consultation, limit=3),
        "knowledge_hits": extract_knowledge_hits(text, limit=3),
    }


def generate_soap_payload(consultation: Consultation, support: dict) -> dict:
    patient_messages = [log.content for log in consultation.chat_logs if log.sender_type == "patient"]
    doctor_messages = [log.content for log in consultation.chat_logs if log.sender_type == "doctor"]
    snapshot = build_consultation_snapshot(consultation, support)
    subjective = []
    if snapshot["chief_complaint"]:
        subjective.append(f"主诉：{snapshot['chief_complaint']}")
    if snapshot["symptom_summary"]:
        subjective.append(f"症状概括：{snapshot['symptom_summary']}")
    if patient_messages:
        subjective.extend(patient_messages[-2:])
    if not subjective:
        subjective = ["患者主诉信息不足"]
    objective = []
    if consultation.triage_level:
        objective.append(f"分诊级别：{TRIAGE_LABELS.get(consultation.triage_level, consultation.triage_level)}")
    objective.append(f"推荐科室：{snapshot['recommended_department']}")
    if consultation.patient and consultation.patient.allergies:
        objective.append(f"过敏史：{consultation.patient.allergies}")
    if consultation.patient and consultation.patient.chronic_history:
        objective.append(f"慢病史：{consultation.patient.chronic_history}")
    if not objective:
        objective.append("暂无客观检查指标，以问诊对话为主。")

    assessment = []
    for item in support.get("top_diseases", [])[:3]:
        assessment.append(f"{item['name']}：{item['basis']}")
    if not assessment:
        assessment = ["待进一步鉴别"]
    department_name = support.get("department_recommendation", {}).get("name", "全科医学科")
    plan = [
        f"建议就诊科室：{department_name}",
        "结合重点症状进一步完善问诊或检查。",
        doctor_messages[-1] if doctor_messages else "根据临床表现给予对症处置与随访建议。",
    ]
    soap_payload = {
        "chief_complaint": snapshot["chief_complaint"],
        "clinical_summary": f"{snapshot['symptom_summary']}；当前重点考虑 {snapshot['top_diagnosis']}。",
        "risk_level": snapshot["triage_label"],
        "recommended_department": snapshot["recommended_department"],
        "top_diagnosis": snapshot["top_diagnosis"],
        "top_diagnosis_basis": snapshot["top_diagnosis_basis"],
        "subjective": subjective[:4],
        "objective": objective[:4],
        "assessment": assessment[:3],
        "plan": plan[:4],
    }
    soap_payload["record_fields"] = build_record_fields(consultation, support, soap_payload)
    return soap_payload


def build_soap_markdown(soap_payload: dict) -> str:
    record_fields = soap_payload.get("record_fields", {})
    return "\n".join(
        [
            "# SOAP 门诊病历",
            "",
            f"**主诉摘要：** {soap_payload.get('chief_complaint', '暂无')}",
            "",
            f"**临床摘要：** {soap_payload.get('clinical_summary', '暂无')}",
            "",
            f"**风险等级：** {soap_payload.get('risk_level', '一般')}",
            "",
            f"**推荐科室：** {soap_payload.get('recommended_department', '全科医学科')}",
            "",
            "## 病历固定字段",
            f"- 主诉：{record_fields.get('chief_complaint', soap_payload.get('chief_complaint', '暂无'))}",
            f"- 现病史：{record_fields.get('present_illness', '暂无')}",
            f"- 既往史：{record_fields.get('past_history', '暂无')}",
            f"- 过敏史：{record_fields.get('allergy_history', '暂无')}",
            f"- 初步诊断意见：{record_fields.get('diagnosis_opinion', soap_payload.get('top_diagnosis', '暂无'))}",
            f"- 处理意见：{record_fields.get('handling_opinion', '暂无')}",
            "",
            "## S 主观资料",
            *[f"- {item}" for item in soap_payload.get("subjective", [])],
            "",
            "## O 客观资料",
            *[f"- {item}" for item in soap_payload.get("objective", [])],
            "",
            "## A 评估",
            *[f"- {item}" for item in soap_payload.get("assessment", [])],
            "",
            "## P 处置计划",
            *[f"- {item}" for item in soap_payload.get("plan", [])],
        ]
    )


def build_consultation_payload(consultation: Consultation) -> dict:
    first_patient_log = next((log for log in consultation.chat_logs if log.sender_type == "patient"), None)
    last_log = consultation.chat_logs[-1] if consultation.chat_logs else None
    triage = triage_payload(consultation.triage_level)
    return {
        "id": consultation.id,
        "consultation_no": consultation.consultation_no,
        "title": summarize_text(first_patient_log.content if first_patient_log else consultation.consultation_no),
        "status": consultation.status,
        "triage_level": consultation.triage_level,
        "triage_label": triage["label"],
        "triage_color": triage["color"],
        "started_at": consultation.started_at,
        "patient": {
            "id": consultation.patient.id if consultation.patient else None,
            "username": consultation.patient.user.username if consultation.patient and consultation.patient.user else "未知患者",
            "gender": consultation.patient.gender if consultation.patient else "unknown",
            "blood_type": consultation.patient.blood_type if consultation.patient else "unknown",
            "allergies": consultation.patient.allergies if consultation.patient else "",
            "chronic_history": consultation.patient.chronic_history if consultation.patient else "",
            "occupation": consultation.patient.occupation if consultation.patient else "",
        },
        "doctor": {
            "id": consultation.doctor.id if consultation.doctor else None,
            "username": consultation.doctor.user.username if consultation.doctor and consultation.doctor.user else "",
            "title": consultation.doctor.title if consultation.doctor else "",
        },
        "last_message": last_log.content if last_log else "",
        "message_count": len(consultation.chat_logs),
    }


def upsert_medical_record(
    db: Session,
    consultation: Consultation,
    soap_payload: dict,
    created_by: int,
) -> MedicalRecord:
    record = db.query(MedicalRecord).filter(MedicalRecord.consultation_id == consultation.id).first()
    record_fields = soap_payload.get("record_fields", {})
    chief_complaint = record_fields.get("chief_complaint") or next((log.content for log in consultation.chat_logs if log.sender_type == "patient"), "详见问诊记录")
    markdown_report = build_soap_markdown(soap_payload)
    if not record:
        record = MedicalRecord(consultation_id=consultation.id)
        db.add(record)

    record.chief_complaint = chief_complaint
    record.present_illness = record_fields.get("present_illness", "详见问诊对话与 AI 预问诊记录")
    record.past_history = record_fields.get("past_history", consultation.patient.chronic_history if consultation.patient else "")
    record.diagnosis_result = record_fields.get("diagnosis_opinion") or "待医生进一步确认"
    record.treatment_plan = record_fields.get("handling_opinion") or markdown_report
    record.soap_json = {**soap_payload, "markdown_report": markdown_report}
    record.created_by = created_by
    return record


@app.get("/public/departments")
def get_public_departments(db: Session = Depends(get_db)):
    ensure_reference_knowledge(db)
    return [
        {"id": item.id, "name": item.name, "code": item.code}
        for item in db.query(Department).order_by(Department.id.asc()).all()
    ]


@app.post("/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    role = validate_register_role(req.role)
    username = req.username.strip()
    password = req.password.strip()
    if not username or not password:
        raise HTTPException(status_code=400, detail="请输入账号和密码")

    existing_user = db.query(User).filter(User.username == username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="该账号已被注册")

    user = User(username=username, password_hash=hash_password(password), role=role)
    db.add(user)
    db.flush()

    if role == "doctor":
        db.add(
            Doctor(
                user_id=user.id,
                title=req.title.strip() or "医生",
                department_id=req.department_id,
                expertise=req.expertise.strip(),
                profile=req.profile.strip(),
                license_no=req.license_no.strip(),
            )
        )
    else:
        db.add(
            Patient(
                user_id=user.id,
                gender=req.gender,
                birthday=parse_optional_date(req.birthday),
                blood_type=req.blood_type,
                allergies=req.allergies.strip(),
                chronic_history=req.chronic_history.strip(),
                occupation=req.occupation.strip(),
            )
        )

    db.commit()
    return {"message": "注册成功", "role": role}


@app.post("/auth/login")
def login(req: RoleLoginRequest, db: Session = Depends(get_db)):
    ensure_default_admin_account(db)
    role = validate_login_role(req.role)
    user = db.query(User).filter(User.username == req.username.strip()).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    if user.role != role:
        expected_label = "医生" if user.role == "doctor" else "患者" if user.role == "patient" else "管理员"
        raise HTTPException(status_code=403, detail=f"该账号属于{expected_label}，请从正确入口登录")

    if not user.password_hash.startswith("pbkdf2_sha256$"):
        user.password_hash = hash_password(req.password)
        db.commit()

    return build_auth_payload(user)


@app.post("/admin/login")
def admin_login(req: AuthRequest, db: Session = Depends(get_db)):
    ensure_default_admin_account(db)
    user = db.query(User).filter(User.username == req.username.strip()).first()
    if not user or user.role != "admin" or user.username != "boss" or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="管理员账号或密码错误")

    return build_auth_payload(user)


@app.get("/auth/me")
def auth_me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "role": current_user.role,
    }


@app.get("/sessions")
def get_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not current_user.patient_profile:
        return []

    consultations = (
        db.query(Consultation)
        .options(joinedload(Consultation.chat_logs))
        .filter(Consultation.patient_id == current_user.patient_profile.id)
        .order_by(Consultation.started_at.desc())
        .all()
    )
    return [
        {
            "id": consultation.id,
            "title": summarize_text(
                next((log.content for log in consultation.chat_logs if log.sender_type == "patient"), consultation.consultation_no)
            ),
            "created_at": consultation.started_at,
            "status": consultation.status,
            "triage_level": consultation.triage_level,
            "triage_label": TRIAGE_LABELS.get(consultation.triage_level, "一般"),
        }
        for consultation in consultations
    ]


@app.get("/history/{session_id}")
def get_history(session_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    logs = sorted(consultation.chat_logs, key=lambda item: item.id)
    return [serialize_message(log) for log in logs]


@app.post("/ask")
def ask_doctor(request: ChatRequest, current_user: User = Depends(get_current_patient), db: Session = Depends(get_db)):
    if request.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="请求用户与令牌用户不一致")
    patient = resolve_patient_from_user(current_user)

    consultation = None
    if request.session_id:
        consultation = db.query(Consultation).filter(Consultation.id == request.session_id).first()
        if not consultation:
            raise HTTPException(status_code=404, detail="问诊会话不存在")
        if consultation.patient_id != patient.id:
            raise HTTPException(status_code=403, detail="无权继续该问诊会话")

    if not consultation:
        consultation = Consultation(
            consultation_no=build_consultation_no(),
            patient_id=patient.id,
            status="waiting",
            triage_level=infer_triage_level(request.text),
            source="web",
        )
        db.add(consultation)
        db.flush()
    else:
        consultation.triage_level = infer_triage_level(request.text)
        if consultation.status == "completed":
            consultation.status = "in_progress"

    user_log = ChatLog(
        consultation_id=consultation.id,
        sender_type="patient",
        sender_id=patient.user_id,
        content=request.text,
        message_type="text",
    )
    db.add(user_log)
    db.commit()

    recent_logs = (
        db.query(ChatLog)
        .filter(ChatLog.consultation_id == consultation.id)
        .order_by(ChatLog.id.desc())
        .limit(10)
        .all()
    )
    recent_logs.reverse()
    ai_text = build_ai_patient_reply(recent_logs, request.text)

    ai_log = ChatLog(
        consultation_id=consultation.id,
        sender_type="ai",
        content=ai_text,
        message_type="text",
    )
    db.add(ai_log)
    db.commit()

    return {
        "answer": ai_text,
        "session_id": consultation.id,
        "triage": triage_payload(consultation.triage_level),
    }


@app.get("/doctor/queue")
def get_doctor_queue(current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    doctor = resolve_doctor_from_user(current_user)
    consultations = (
        db.query(Consultation)
        .options(
            joinedload(Consultation.patient).joinedload(Patient.user),
            joinedload(Consultation.doctor).joinedload(Doctor.user),
            joinedload(Consultation.chat_logs),
        )
        .filter(
            Consultation.status.in_(["waiting", "in_progress"]),
            (Consultation.doctor_id.is_(None) | (Consultation.doctor_id == doctor.id)),
        )
        .order_by(Consultation.started_at.asc())
        .all()
    )
    return [build_consultation_payload(item) for item in consultations]


@app.post("/doctor/consultations/{session_id}/claim")
def claim_consultation(session_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    doctor = resolve_doctor_from_user(current_user)
    consultation = get_consultation_or_404(db, session_id)
    if consultation.doctor_id and consultation.doctor_id != doctor.id:
        raise HTTPException(status_code=409, detail="该患者已被其他医生接诊")

    consultation.doctor_id = doctor.id
    consultation.status = "in_progress"
    db.add(
        ChatLog(
            consultation_id=consultation.id,
            sender_type="system",
            sender_id=current_user.id,
            content=f"系统提示：医生 {current_user.username} 已接诊。",
            message_type="system",
        )
    )
    db.commit()
    db.refresh(consultation)
    return {"message": "接诊成功", "consultation": build_consultation_payload(get_consultation_or_404(db, session_id))}


@app.get("/doctor/consultations/{session_id}")
def get_doctor_consultation(session_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    messages = [serialize_message(log) for log in sorted(consultation.chat_logs, key=lambda item: item.id)]
    payload = build_consultation_payload(consultation)
    payload["messages"] = messages
    payload["medical_record"] = serialize_medical_record(consultation.medical_record)
    support = recommend_department_and_diseases(db, consultation)
    soap_preview = generate_soap_payload(consultation, support)
    payload["decision_support"] = support
    payload["workbench_summary"] = build_consultation_snapshot(consultation, support)
    payload["soap_preview"] = soap_preview
    payload["soap_markdown"] = build_soap_markdown(soap_preview)
    return payload


@app.get("/doctor/consultations/{session_id}/decision-support")
def get_decision_support(session_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    support = recommend_department_and_diseases(db, consultation)
    soap_preview = generate_soap_payload(consultation, support)
    return {
        "department_recommendation": support["department_recommendation"],
        "department_candidates": support["department_candidates"],
        "top_diseases": support["top_diseases"],
        "similar_cases": support["similar_cases"],
        "knowledge_hits": support["knowledge_hits"],
        "workbench_summary": build_consultation_snapshot(consultation, support),
        "soap_preview": soap_preview,
        "soap_markdown": build_soap_markdown(soap_preview),
    }


@app.get("/doctor/consultations/{session_id}/similar-cases")
def get_similar_cases(session_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    return {
        "similar_cases": search_similar_cases(db, consultation, limit=5),
        "query": consultation_plain_text(consultation)[:300],
    }


@app.get("/doctor/medical-records/{record_id}")
def get_doctor_medical_record_detail(record_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    record = (
        db.query(MedicalRecord)
        .options(
            joinedload(MedicalRecord.consultation).joinedload(Consultation.patient).joinedload(Patient.user),
            joinedload(MedicalRecord.consultation).joinedload(Consultation.doctor).joinedload(Doctor.user),
        )
        .filter(MedicalRecord.id == record_id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="病历不存在")
    return serialize_medical_record(record)


@app.post("/doctor/consultations/{session_id}/reply")
def doctor_reply(
    session_id: int,
    req: DoctorReplyRequest,
    current_user: User = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    doctor = resolve_doctor_from_user(current_user)
    consultation.doctor_id = doctor.id
    consultation.status = "in_progress"

    log = ChatLog(
        consultation_id=consultation.id,
        sender_type="doctor",
        sender_id=current_user.id,
        content=req.text,
        message_type="text",
    )
    db.add(log)
    db.commit()
    return {"message": "回复成功", "chat": serialize_message(log)}


@app.post("/doctor/consultations/{session_id}/ai-message")
def doctor_ai_message(
    session_id: int,
    req: DoctorAiRequest,
    current_user: User = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    suggestion = build_ai_doctor_reply(consultation, req.instruction)
    log = ChatLog(
        consultation_id=consultation.id,
        sender_type="ai",
        content=suggestion,
        message_type="text",
    )
    db.add(log)
    db.commit()
    return {"message": "AI 已回复", "chat": serialize_message(log)}


@app.post("/doctor/consultations/{session_id}/complete")
def complete_consultation(session_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    doctor = resolve_doctor_from_user(current_user)
    consultation.doctor_id = doctor.id
    support = recommend_department_and_diseases(db, consultation)
    soap_payload = generate_soap_payload(consultation, support)
    markdown_report = build_soap_markdown(soap_payload)
    record = upsert_medical_record(db, consultation, soap_payload, current_user.id)
    record.prescription_json = {
        "department_recommendation": support["department_recommendation"],
        "top_diseases": support["top_diseases"],
    }
    db.flush()
    index_medical_record_for_rag(db, record)
    consultation.status = "completed"
    consultation.ended_at = datetime.now()
    db.add(
        ChatLog(
            consultation_id=consultation.id,
            sender_type="system",
            sender_id=current_user.id,
            content="系统提示：本次问诊已由医生标记为完成。",
            message_type="system",
        )
    )
    db.commit()
    return {
        "message": "问诊已结束",
        "status": consultation.status,
        "soap": soap_payload,
        "soap_markdown": markdown_report,
        "record_fields": soap_payload.get("record_fields", {}),
        "medical_record": serialize_medical_record(record),
        "department_recommendation": support["department_recommendation"],
        "top_diseases": support["top_diseases"],
        "similar_cases": support["similar_cases"],
        "report": markdown_report,
    }


@app.post("/health/add")
def add_health_record(
    req: HealthDataRequest,
    current_user: User = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    if req.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="请求用户与令牌用户不一致")
    patient = resolve_patient_from_user(current_user)
    metric_name = normalize_metric_name(req.metric_name)
    record = HealthMetric(
        patient_id=patient.id,
        metric_type=metric_name,
        metric_value=Decimal(str(req.value)),
        unit=req.unit,
        sampled_at=datetime.now(),
        source="manual",
    )
    db.add(record)
    db.commit()
    return {"message": "记录已保存"}


@app.get("/health/history")
def get_health_history(
    user_id: int,
    metric: str,
    limit: int = 10,
    current_user: User = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    if user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权查看其他用户健康数据")
    patient = resolve_patient_from_user(current_user)
    metric_name = normalize_metric_name(metric)
    records = (
        db.query(HealthMetric)
        .filter(HealthMetric.patient_id == patient.id, HealthMetric.metric_type == metric_name)
        .order_by(HealthMetric.sampled_at.desc())
        .limit(limit)
        .all()
    )

    result = [
        {
            "date": record.sampled_at.strftime("%m-%d %H:%M"),
            "value": float(record.metric_value),
            "status": compute_health_status(metric_name, float(record.metric_value)),
        }
        for record in records
    ]
    return sorted(result, key=lambda item: item["date"])


@app.get("/health/dashboard")
def get_dashboard_data(user_id: int, current_user: User = Depends(get_current_patient), db: Session = Depends(get_db)):
    if user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权查看其他用户健康数据")
    patient = resolve_patient_from_user(current_user)
    metrics = ["心率", "体温", "体重"]
    data = {}
    for metric_name in metrics:
        record = (
            db.query(HealthMetric)
            .filter(HealthMetric.patient_id == patient.id, HealthMetric.metric_type == metric_name)
            .order_by(HealthMetric.sampled_at.desc())
            .first()
        )
        if record:
            value = float(record.metric_value)
            data[metric_name] = {
                "value": value,
                "unit": record.unit,
                "status": compute_health_status(metric_name, value),
                "date": record.sampled_at,
            }
        else:
            data[metric_name] = {"value": "--", "unit": "", "status": "暂无数据", "date": None}
    return data


@app.post("/report/generate/{session_id}")
def generate_medical_report(session_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    if not consultation.chat_logs:
        raise HTTPException(status_code=400, detail="当前会话暂无聊天记录")

    conversation_text = []
    for log in sorted(consultation.chat_logs, key=lambda item: item.id):
        speaker = {"patient": "患者", "doctor": "医生", "ai": "AI 助手", "system": "系统"}.get(log.sender_type, "系统")
        conversation_text.append(f"{speaker}: {log.content}")

    prompt = "\n".join(
        [
            "你是一名三甲医院门诊医生，请根据下面的医患对话生成一份结构化门诊电子病历。",
            "请使用 Markdown 输出，内容要求专业、简洁、符合门诊记录风格。",
            "必须包含以下 5 个部分：主诉、现病史、既往史、初步诊断、处置建议。",
            "不要编造化验、影像或查体结果；没有提到的内容可写“未详”或“待完善”。",
            "",
            "【问诊记录】",
            "\n".join(conversation_text),
            "",
            "【输出】",
        ]
    )
    report_content = call_model(prompt, temperature=0.2) or "模型返回为空，请稍后重试。"
    support = recommend_department_and_diseases(db, consultation)
    soap_payload = generate_soap_payload(consultation, support)
    soap_payload["markdown_report"] = report_content

    consultation.status = "completed" if consultation.doctor_id else consultation.status
    record = upsert_medical_record(db, consultation, soap_payload, current_user.id)
    db.flush()
    index_medical_record_for_rag(db, record)
    db.commit()
    return {"message": "生成成功", "report": report_content, "medical_record": serialize_medical_record(record)}


@app.get("/reports")
def get_user_reports(user_id: int, current_user: User = Depends(get_current_patient), db: Session = Depends(get_db)):
    if user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权查看其他用户病历")
    patient = resolve_patient_from_user(current_user)
    records = (
        db.query(MedicalRecord)
        .join(Consultation, MedicalRecord.consultation_id == Consultation.id)
        .filter(Consultation.patient_id == patient.id)
        .order_by(MedicalRecord.created_at.desc())
        .all()
    )

    return [
        {
            "id": record.id,
            "created_at": record.created_at,
            "full_report": markdown_report_from_record(record),
        }
        for record in records
    ]


@app.get("/medicines")
def get_medicines(q: Optional[str] = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Drug)
    if q:
        query = query.filter(Drug.name.contains(q) | Drug.usage_text.contains(q))

    drugs = query.order_by(Drug.id.desc()).all()
    result = []
    for drug in drugs:
        meta = parse_drug_meta(drug)
        result.append(
            {
                "id": drug.id,
                "name": drug.name,
                "category": meta["category"],
                "description": drug.usage_text or "",
                "tags": meta["tags"],
                "price": meta["price"],
            }
        )
    return result


@app.post("/medicines")
def create_medicine(req: MedicineRequest, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    drug = Drug(
        name=req.name,
        specification=req.category,
        manufacturer=req.tags,
        usage_text=req.description,
        contraindications=dump_drug_meta(req.category, req.tags, req.price),
    )
    db.add(drug)
    db.commit()
    db.refresh(drug)
    return {"message": "添加成功", "data": {"id": drug.id}}


@app.put("/medicines/{med_id}")
def update_medicine(
    med_id: int,
    req: MedicineRequest,
    current_user: User = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    drug = db.query(Drug).filter(Drug.id == med_id).first()
    if not drug:
        raise HTTPException(status_code=404, detail="药品不存在")

    drug.name = req.name
    drug.specification = req.category
    drug.manufacturer = req.tags
    drug.usage_text = req.description
    drug.contraindications = dump_drug_meta(req.category, req.tags, req.price)
    db.commit()
    return {"message": "修改成功"}


@app.delete("/medicines/{med_id}")
def delete_medicine(med_id: int, current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    drug = db.query(Drug).filter(Drug.id == med_id).first()
    if not drug:
        raise HTTPException(status_code=404, detail="药品不存在")
    db.delete(drug)
    db.commit()
    return {"message": "删除成功"}


@app.get("/admin/stats")
def get_admin_stats(current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    total_sessions = db.query(Consultation).count()
    total_reports = db.query(MedicalRecord).count()

    all_metrics = db.query(HealthMetric).all()
    abnormal_metrics = []
    status_counter = {}
    for metric in all_metrics:
        status_text = compute_health_status(metric.metric_type, float(metric.metric_value))
        status_counter[status_text] = status_counter.get(status_text, 0) + 1
        if status_text != "正常":
            abnormal_metrics.append(metric)

    drugs = db.query(Drug).all()
    med_counter = {}
    for drug in drugs:
        category = parse_drug_meta(drug)["category"] or "未分类"
        med_counter[category] = med_counter.get(category, 0) + 1

    waiting_count = db.query(Consultation).filter(Consultation.status == "waiting").count()

    return {
        "total_sessions": total_sessions,
        "total_reports": total_reports,
        "abnormal_count": len(abnormal_metrics),
        "waiting_count": waiting_count,
        "health_distribution": [{"name": name, "value": value} for name, value in status_counter.items()],
        "med_distribution": [{"name": name, "value": value} for name, value in med_counter.items()],
    }


@app.get("/admin/reports")
def get_all_reports_admin(current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    records = (
        db.query(MedicalRecord)
        .options(
            joinedload(MedicalRecord.consultation).joinedload(Consultation.patient).joinedload(Patient.user),
            joinedload(MedicalRecord.consultation).joinedload(Consultation.doctor).joinedload(Doctor.user),
        )
        .order_by(MedicalRecord.created_at.desc())
        .all()
    )

    return [serialize_medical_record(record) for record in records]


@app.get("/admin/alerts")
def get_health_alerts(current_user: User = Depends(get_current_doctor), db: Session = Depends(get_db)):
    metrics = (
        db.query(HealthMetric)
        .options(joinedload(HealthMetric.patient).joinedload(Patient.user))
        .order_by(HealthMetric.sampled_at.desc())
        .all()
    )

    result = []
    for metric in metrics:
        status_text = compute_health_status(metric.metric_type, float(metric.metric_value))
        if status_text == "正常":
            continue
        username = "未知用户"
        if metric.patient and metric.patient.user:
            username = metric.patient.user.username
        result.append(
            {
                "id": metric.id,
                "metric_name": normalize_metric_name(metric.metric_type),
                "value": float(metric.metric_value),
                "unit": metric.unit,
                "status": status_text,
                "updated_at": metric.sampled_at,
                "username": username,
            }
        )
    return result


@app.get("/admin/data-meta")
def get_admin_data_meta(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    ensure_default_admin_account(db)
    return {"tables": [serialize_admin_table_meta(db, key) for key in ADMIN_TABLE_CONFIG.keys()]}


@app.get("/admin/data/{table_key}")
def get_admin_table_rows(table_key: str, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    config = get_admin_table_config(table_key)
    model = config["model"]
    rows = db.query(model).order_by(model.id.desc()).limit(500).all()
    return {
        "table": serialize_admin_table_meta(db, table_key),
        "rows": [serialize_admin_row(row, model.__table__.columns) for row in rows],
    }


@app.get("/admin/data/{table_key}/{record_id}")
def get_admin_table_row_detail(table_key: str, record_id: int, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    config = get_admin_table_config(table_key)
    model = config["model"]
    row = db.query(model).filter(model.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="数据记录不存在")
    return {
        "table": serialize_admin_table_meta(db, table_key),
        "row": serialize_admin_row(row, model.__table__.columns),
        "detail": build_admin_row_detail(table_key, row),
    }


@app.post("/admin/data/{table_key}")
def create_admin_table_row(
    table_key: str,
    payload: dict = Body(...),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    config = get_admin_table_config(table_key)
    model = config["model"]
    row = model()
    apply_admin_payload(row, payload)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"message": f"{config['label']}已新增", "data": serialize_admin_row(row, model.__table__.columns)}


@app.put("/admin/data/{table_key}/{record_id}")
def update_admin_table_row(
    table_key: str,
    record_id: int,
    payload: dict = Body(...),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    config = get_admin_table_config(table_key)
    model = config["model"]
    row = db.query(model).filter(model.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="数据记录不存在")
    apply_admin_payload(row, payload)
    db.commit()
    db.refresh(row)
    return {"message": f"{config['label']}已更新", "data": serialize_admin_row(row, model.__table__.columns)}


@app.delete("/admin/data/{table_key}/{record_id}")
def delete_admin_table_row(table_key: str, record_id: int, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    config = get_admin_table_config(table_key)
    model = config["model"]
    row = db.query(model).filter(model.id == record_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="数据记录不存在")
    db.delete(row)
    db.commit()
    return {"message": f"{config['label']}已删除"}


@app.get("/profile/me")
def get_my_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_default_prompts(db)
    profile = {
        "user_id": current_user.id,
        "username": current_user.username,
        "role": current_user.role,
        "departments": [
            {"id": item.id, "name": item.name}
            for item in db.query(Department).order_by(Department.id).all()
        ],
    }
    if current_user.patient_profile:
        patient = current_user.patient_profile
        profile["patient_profile"] = {
            "gender": patient.gender,
            "birthday": patient.birthday.isoformat() if patient.birthday else "",
            "blood_type": patient.blood_type,
            "allergies": patient.allergies or "",
            "chronic_history": patient.chronic_history or "",
            "occupation": patient.occupation or "",
        }
    if current_user.doctor_profile:
        doctor = current_user.doctor_profile
        profile["doctor_profile"] = {
            "title": doctor.title or "",
            "department_id": doctor.department_id,
            "expertise": doctor.expertise or "",
            "profile": doctor.profile or "",
            "license_no": doctor.license_no or "",
        }
    return profile


@app.put("/profile/patient")
def update_patient_profile(
    req: PatientProfileUpdateRequest,
    current_user: User = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    patient = resolve_patient_from_user(current_user)
    patient.gender = req.gender
    patient.blood_type = req.blood_type
    patient.allergies = req.allergies
    patient.chronic_history = req.chronic_history
    patient.occupation = req.occupation
    patient.birthday = parse_optional_date(req.birthday)
    db.commit()
    return {"message": "患者档案已更新"}


@app.put("/profile/doctor")
def update_doctor_profile(
    req: DoctorProfileUpdateRequest,
    current_user: User = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    doctor = resolve_doctor_from_user(current_user)
    doctor.title = req.title
    doctor.department_id = req.department_id
    doctor.expertise = req.expertise
    doctor.profile = req.profile
    doctor.license_no = req.license_no
    db.commit()
    return {"message": "医生执业信息已更新"}


@app.post("/doctor/consultations/{session_id}/prescriptions/check")
def check_prescriptions(
    session_id: int,
    req: PrescriptionCheckRequest,
    current_user: User = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    ensure_default_interactions(db)
    alerts = check_prescription_interactions(db, req.items)
    return {"alerts": alerts, "safe": len(alerts) == 0}


@app.post("/doctor/consultations/{session_id}/prescriptions/save")
def save_prescriptions(
    session_id: int,
    req: PrescriptionCheckRequest,
    current_user: User = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    consultation = get_consultation_or_404(db, session_id)
    ensure_consultation_access(current_user, consultation)
    ensure_default_interactions(db)
    alerts = check_prescription_interactions(db, req.items)
    record = db.query(MedicalRecord).filter(MedicalRecord.consultation_id == consultation.id).first()
    if not record:
        record = MedicalRecord(consultation_id=consultation.id, created_by=current_user.id)
        db.add(record)
    record.prescription_json = {
        "items": [item.model_dump() for item in req.items],
        "alerts": alerts,
    }
    db.commit()
    return {"message": "处方已保存", "alerts": alerts}


@app.get("/admin/diseases")
def get_diseases(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    ensure_reference_knowledge(db)
    rows = db.query(Disease).order_by(Disease.id.desc()).all()
    return [
        {
            "id": item.id,
            "icd_code": item.icd_code or "",
            "name": item.name,
            "symptoms": item.symptoms or "",
            "treatment_plan": item.treatment_plan or "",
        }
        for item in rows
    ]


@app.post("/admin/diseases")
def create_disease(req: DiseaseRequest, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = Disease(icd_code=req.icd_code, name=req.name, symptoms=req.symptoms, treatment_plan=req.treatment_plan)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"message": "疾病知识已新增", "id": item.id}


@app.put("/admin/diseases/{disease_id}")
def update_disease(disease_id: int, req: DiseaseRequest, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.query(Disease).filter(Disease.id == disease_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="疾病不存在")
    item.icd_code = req.icd_code
    item.name = req.name
    item.symptoms = req.symptoms
    item.treatment_plan = req.treatment_plan
    db.commit()
    return {"message": "疾病知识已更新"}


@app.delete("/admin/diseases/{disease_id}")
def delete_disease(disease_id: int, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.query(Disease).filter(Disease.id == disease_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="疾病不存在")
    db.delete(item)
    db.commit()
    return {"message": "疾病知识已删除"}


@app.get("/admin/prompts")
def get_prompt_templates(current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    ensure_default_prompts(db)
    rows = db.query(ModelPrompt).order_by(ModelPrompt.id.desc()).all()
    return [
        {
            "id": item.id,
            "scene": item.scene,
            "version": item.version,
            "template_content": item.template_content,
            "temperature": float(item.temperature),
            "top_p": float(item.top_p),
            "is_active": item.is_active,
        }
        for item in rows
    ]


@app.post("/admin/prompts")
def create_prompt_template(req: PromptTemplateRequest, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    if req.is_active:
        db.query(ModelPrompt).filter(ModelPrompt.scene == req.scene).update({"is_active": 0})
    item = ModelPrompt(
        scene=req.scene,
        version=req.version,
        template_content=req.template_content,
        temperature=req.temperature,
        top_p=req.top_p,
        is_active=req.is_active,
        created_by=current_user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"message": "Prompt 模板已新增", "id": item.id}


@app.put("/admin/prompts/{prompt_id}")
def update_prompt_template(prompt_id: int, req: PromptTemplateRequest, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.query(ModelPrompt).filter(ModelPrompt.id == prompt_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Prompt 模板不存在")
    if req.is_active:
        db.query(ModelPrompt).filter(ModelPrompt.scene == req.scene).update({"is_active": 0})
    item.scene = req.scene
    item.version = req.version
    item.template_content = req.template_content
    item.temperature = req.temperature
    item.top_p = req.top_p
    item.is_active = req.is_active
    db.commit()
    return {"message": "Prompt 模板已更新"}


@app.delete("/admin/prompts/{prompt_id}")
def delete_prompt_template(prompt_id: int, current_user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.query(ModelPrompt).filter(ModelPrompt.id == prompt_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Prompt 模板不存在")
    db.delete(item)
    db.commit()
    return {"message": "Prompt 模板已删除"}


@app.get("/admin/runtime-config")
def get_runtime_config(current_user: User = Depends(get_current_admin)):
    return load_runtime_config()


@app.put("/admin/runtime-config")
def update_runtime_config(req: RuntimeConfigRequest, current_user: User = Depends(get_current_admin)):
    config = req.model_dump()
    save_runtime_config(config)
    return {"message": "模型运行参数已更新", "config": config}

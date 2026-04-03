from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    Date,
    DateTime,
    DECIMAL,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from database import Base


class User(Base):
    __tablename__ = "sys_users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    username = Column(String(64), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(
        Enum("patient", "doctor", "admin", name="sys_user_role"),
        nullable=False,
        default="patient",
        server_default="patient",
    )
    status = Column(BigInteger, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    doctor_profile = relationship("Doctor", back_populates="user", uselist=False)
    patient_profile = relationship("Patient", back_populates="user", uselist=False)
    prompts = relationship("ModelPrompt", back_populates="creator")
    operation_logs = relationship("OperationLog", back_populates="user")
    feedbacks = relationship("Feedback", back_populates="user")
    created_medical_records = relationship("MedicalRecord", back_populates="creator")


class Department(Base):
    __tablename__ = "base_departments"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    code = Column(String(32), nullable=False, unique=True)
    name = Column(String(64), nullable=False)
    description = Column(String(255))
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    doctors = relationship("Doctor", back_populates="department")
    appointments = relationship("Appointment", back_populates="department")


class Doctor(Base):
    __tablename__ = "sys_doctors"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("sys_users.id"), nullable=False, unique=True)
    title = Column(String(64))
    department_id = Column(BigInteger, ForeignKey("base_departments.id"))
    expertise = Column(Text)
    profile = Column(Text)
    license_no = Column(String(64))
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user = relationship("User", back_populates="doctor_profile")
    department = relationship("Department", back_populates="doctors")
    consultations = relationship("Consultation", back_populates="doctor")
    appointments = relationship("Appointment", back_populates="doctor")


class Patient(Base):
    __tablename__ = "sys_patients"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("sys_users.id"), nullable=False, unique=True)
    gender = Column(
        Enum("male", "female", "other", "unknown", name="patient_gender"),
        nullable=False,
        default="unknown",
        server_default="unknown",
    )
    birthday = Column(Date)
    blood_type = Column(
        Enum("A", "B", "AB", "O", "unknown", name="patient_blood_type"),
        nullable=False,
        default="unknown",
        server_default="unknown",
    )
    allergies = Column(Text)
    chronic_history = Column(Text)
    occupation = Column(String(64))
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user = relationship("User", back_populates="patient_profile")
    consultations = relationship("Consultation", back_populates="patient")
    appointments = relationship("Appointment", back_populates="patient")
    health_metrics = relationship("HealthMetric", back_populates="patient")


class Disease(Base):
    __tablename__ = "med_diseases"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    icd_code = Column(String(32), index=True)
    name = Column(String(128), nullable=False, index=True)
    symptoms = Column(Text)
    treatment_plan = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Drug(Base):
    __tablename__ = "med_drugs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False, index=True)
    specification = Column(String(128))
    contraindications = Column(Text)
    manufacturer = Column(String(128))
    usage_text = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    interactions_as_a = relationship(
        "DrugInteraction",
        foreign_keys="DrugInteraction.drug_a_id",
        back_populates="drug_a",
    )
    interactions_as_b = relationship(
        "DrugInteraction",
        foreign_keys="DrugInteraction.drug_b_id",
        back_populates="drug_b",
    )


class DrugInteraction(Base):
    __tablename__ = "med_drug_interactions"
    __table_args__ = (UniqueConstraint("drug_a_id", "drug_b_id", name="uk_drug_pair"),)

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    drug_a_id = Column(BigInteger, ForeignKey("med_drugs.id"), nullable=False)
    drug_b_id = Column(BigInteger, ForeignKey("med_drugs.id"), nullable=False)
    severity = Column(
        Enum("low", "medium", "high", "contraindicated", name="drug_interaction_severity"),
        nullable=False,
        default="medium",
        server_default="medium",
    )
    interaction_desc = Column(Text, nullable=False)
    evidence_level = Column(
        Enum("A", "B", "C", "D", name="drug_evidence_level"),
        nullable=False,
        default="C",
        server_default="C",
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    drug_a = relationship("Drug", foreign_keys=[drug_a_id], back_populates="interactions_as_a")
    drug_b = relationship("Drug", foreign_keys=[drug_b_id], back_populates="interactions_as_b")


class Consultation(Base):
    __tablename__ = "biz_consultations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    consultation_no = Column(String(64), nullable=False, unique=True)
    patient_id = Column(BigInteger, ForeignKey("sys_patients.id"), nullable=False)
    doctor_id = Column(BigInteger, ForeignKey("sys_doctors.id"))
    started_at = Column(DateTime, nullable=False, server_default=func.now())
    ended_at = Column(DateTime)
    status = Column(
        Enum("waiting", "in_progress", "completed", "cancelled", name="consultation_status"),
        nullable=False,
        default="waiting",
        server_default="waiting",
    )
    triage_level = Column(
        Enum("low", "medium", "high", "critical", name="triage_level"),
        nullable=False,
        default="low",
        server_default="low",
    )
    source = Column(
        Enum("web", "desktop", "mobile", name="consultation_source"),
        nullable=False,
        default="web",
        server_default="web",
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    patient = relationship("Patient", back_populates="consultations")
    doctor = relationship("Doctor", back_populates="consultations")
    chat_logs = relationship("ChatLog", back_populates="consultation")
    medical_record = relationship("MedicalRecord", back_populates="consultation", uselist=False)
    feedbacks = relationship("Feedback", back_populates="consultation")


class ChatLog(Base):
    __tablename__ = "biz_chat_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    consultation_id = Column(BigInteger, ForeignKey("biz_consultations.id"), nullable=False)
    sender_type = Column(
        Enum("patient", "doctor", "ai", "system", name="chat_sender_type"),
        nullable=False,
    )
    sender_id = Column(BigInteger)
    content = Column(Text, nullable=False)
    message_type = Column(
        Enum("text", "audio", "image", "system", name="chat_message_type"),
        nullable=False,
        default="text",
        server_default="text",
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    consultation = relationship("Consultation", back_populates="chat_logs")
    feedbacks = relationship("Feedback", back_populates="chat_log")


class MedicalRecord(Base):
    __tablename__ = "biz_medical_records"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    consultation_id = Column(
        BigInteger,
        ForeignKey("biz_consultations.id"),
        nullable=False,
        unique=True,
    )
    chief_complaint = Column(Text)
    present_illness = Column(Text)
    past_history = Column(Text)
    diagnosis_result = Column(Text)
    treatment_plan = Column(Text)
    prescription_json = Column(JSON)
    soap_json = Column(JSON)
    created_by = Column(BigInteger, ForeignKey("sys_users.id"))
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    consultation = relationship("Consultation", back_populates="medical_record")
    creator = relationship("User", back_populates="created_medical_records")


class Appointment(Base):
    __tablename__ = "biz_appointments"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    appointment_no = Column(String(64), nullable=False, unique=True)
    patient_id = Column(BigInteger, ForeignKey("sys_patients.id"), nullable=False)
    doctor_id = Column(BigInteger, ForeignKey("sys_doctors.id"), nullable=False)
    department_id = Column(BigInteger, ForeignKey("base_departments.id"), nullable=False)
    appointment_time = Column(DateTime, nullable=False)
    status = Column(
        Enum("booked", "checked_in", "cancelled", "finished", name="appointment_status"),
        nullable=False,
        default="booked",
        server_default="booked",
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    patient = relationship("Patient", back_populates="appointments")
    doctor = relationship("Doctor", back_populates="appointments")
    department = relationship("Department", back_populates="appointments")


class HealthMetric(Base):
    __tablename__ = "biz_health_metrics"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    patient_id = Column(BigInteger, ForeignKey("sys_patients.id"), nullable=False)
    metric_type = Column(String(64), nullable=False)
    metric_value = Column(DECIMAL(12, 4), nullable=False)
    unit = Column(String(32), nullable=False)
    sampled_at = Column(DateTime, nullable=False)
    source = Column(
        Enum("manual", "device", "imported", name="metric_source"),
        nullable=False,
        default="manual",
        server_default="manual",
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    patient = relationship("Patient", back_populates="health_metrics")


class VectorStore(Base):
    __tablename__ = "sys_vector_store"
    __table_args__ = (
        UniqueConstraint("biz_type", "biz_id", "chunk_id", name="uk_biz_chunk"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    biz_type = Column(String(32), nullable=False)
    biz_id = Column(BigInteger, nullable=False)
    chunk_id = Column(String(128), nullable=False)
    vector_db = Column(String(32), nullable=False, default="chromadb", server_default="chromadb")
    metadata_json = Column(JSON)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class ModelPrompt(Base):
    __tablename__ = "sys_model_prompts"
    __table_args__ = (
        UniqueConstraint("scene", "version", name="uk_prompt_scene_ver"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    scene = Column(String(64), nullable=False)
    version = Column(String(32), nullable=False)
    template_content = Column(Text, nullable=False)
    temperature = Column(DECIMAL(3, 2), default=0.30, server_default="0.30")
    top_p = Column(DECIMAL(3, 2), default=0.80, server_default="0.80")
    is_active = Column(BigInteger, nullable=False, default=1, server_default="1")
    created_by = Column(BigInteger, ForeignKey("sys_users.id"))
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    creator = relationship("User", back_populates="prompts")


class OperationLog(Base):
    __tablename__ = "sys_operation_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("sys_users.id"))
    module = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    target_type = Column(String(64))
    target_id = Column(String(64))
    detail_json = Column(JSON)
    ip = Column(String(64))
    user_agent = Column(String(255))
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    user = relationship("User", back_populates="operation_logs")


class Feedback(Base):
    __tablename__ = "sys_feedbacks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("sys_users.id"))
    consultation_id = Column(BigInteger, ForeignKey("biz_consultations.id"))
    chat_log_id = Column(BigInteger, ForeignKey("biz_chat_logs.id"))
    score = Column(BigInteger)
    feedback_text = Column(Text)
    tag = Column(String(64))
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    user = relationship("User", back_populates="feedbacks")
    consultation = relationship("Consultation", back_populates="feedbacks")
    chat_log = relationship("ChatLog", back_populates="feedbacks")


# Temporary aliases so legacy imports in main.py do not fail immediately.
ChatSession = Consultation
ChatRecord = ChatLog
HealthRecord = HealthMetric
MedicalReport = MedicalRecord
Medicine = Drug

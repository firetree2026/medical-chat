import argparse
import json
from itertools import cycle

TARGET_DRUG_COUNT = 100
TARGET_DISEASE_COUNT = 50


DRUG_INGREDIENTS = [
    {"name": "阿莫西林", "category": "抗感染", "tags": ["处方", "抗生素"], "usage": "用于敏感菌引起的上呼吸道、泌尿道、皮肤软组织感染。", "base_price": 12.0},
    {"name": "头孢克肟", "category": "抗感染", "tags": ["处方", "头孢"], "usage": "用于咽炎、扁桃体炎、支气管炎、尿路感染等。", "base_price": 16.0},
    {"name": "阿奇霉素", "category": "抗感染", "tags": ["处方", "大环内酯"], "usage": "用于呼吸道感染、皮肤软组织感染及部分生殖道感染。", "base_price": 18.0},
    {"name": "左氧氟沙星", "category": "抗感染", "tags": ["处方", "喹诺酮"], "usage": "用于呼吸道、泌尿系统、肠道等细菌感染。", "base_price": 14.0},
    {"name": "甲硝唑", "category": "抗感染", "tags": ["处方", "厌氧菌"], "usage": "用于厌氧菌感染以及部分口腔感染。", "base_price": 9.0},
    {"name": "奥司他韦", "category": "抗病毒", "tags": ["处方", "流感"], "usage": "用于甲型或乙型流感的治疗与暴露后预防。", "base_price": 28.0},
    {"name": "布洛芬", "category": "解热镇痛", "tags": ["OTC", "退热", "止痛"], "usage": "用于发热和轻中度疼痛的对症处理。", "base_price": 10.0},
    {"name": "对乙酰氨基酚", "category": "解热镇痛", "tags": ["OTC", "退热"], "usage": "用于发热、头痛、关节痛、牙痛等。", "base_price": 8.0},
    {"name": "双氯芬酸钠", "category": "解热镇痛", "tags": ["处方", "抗炎"], "usage": "用于骨关节炎、类风湿关节炎、软组织疼痛。", "base_price": 11.0},
    {"name": "塞来昔布", "category": "解热镇痛", "tags": ["处方", "关节炎"], "usage": "用于骨关节炎、类风湿关节炎等疼痛炎症。", "base_price": 24.0},
    {"name": "氨溴索", "category": "呼吸系统", "tags": ["OTC", "祛痰"], "usage": "用于痰液黏稠不易咳出的呼吸道疾病。", "base_price": 13.0},
    {"name": "右美沙芬", "category": "呼吸系统", "tags": ["OTC", "止咳"], "usage": "用于无痰干咳的短期对症治疗。", "base_price": 8.5},
    {"name": "氯雷他定", "category": "抗过敏", "tags": ["OTC", "抗组胺"], "usage": "用于过敏性鼻炎、荨麻疹等过敏症状。", "base_price": 9.5},
    {"name": "西替利嗪", "category": "抗过敏", "tags": ["OTC", "抗组胺"], "usage": "用于过敏性鼻炎和慢性荨麻疹。", "base_price": 9.0},
    {"name": "孟鲁司特", "category": "呼吸系统", "tags": ["处方", "哮喘"], "usage": "用于哮喘维持治疗和过敏性鼻炎辅助治疗。", "base_price": 19.0},
    {"name": "奥美拉唑", "category": "消化系统", "tags": ["OTC", "抑酸"], "usage": "用于胃食管反流、胃溃疡、十二指肠溃疡。", "base_price": 12.0},
    {"name": "埃索美拉唑", "category": "消化系统", "tags": ["处方", "抑酸"], "usage": "用于反流性食管炎及酸相关疾病。", "base_price": 20.0},
    {"name": "雷贝拉唑", "category": "消化系统", "tags": ["处方", "抑酸"], "usage": "用于胃溃疡、十二指肠溃疡、反流性食管炎。", "base_price": 18.0},
    {"name": "蒙脱石散", "category": "消化系统", "tags": ["OTC", "止泻"], "usage": "用于成人及儿童急慢性腹泻。", "base_price": 14.0},
    {"name": "多潘立酮", "category": "消化系统", "tags": ["OTC", "促胃动力"], "usage": "用于功能性消化不良、胃胀、恶心呕吐。", "base_price": 11.5},
    {"name": "乳果糖", "category": "消化系统", "tags": ["OTC", "通便"], "usage": "用于慢性便秘及肝性脑病相关处理。", "base_price": 16.5},
    {"name": "二甲双胍", "category": "内分泌", "tags": ["处方", "降糖"], "usage": "用于2型糖尿病的一线治疗。", "base_price": 13.0},
    {"name": "阿卡波糖", "category": "内分泌", "tags": ["处方", "降糖"], "usage": "用于2型糖尿病餐后血糖控制。", "base_price": 17.0},
    {"name": "格列美脲", "category": "内分泌", "tags": ["处方", "降糖"], "usage": "用于2型糖尿病血糖控制。", "base_price": 14.5},
    {"name": "缬沙坦", "category": "心血管", "tags": ["处方", "降压"], "usage": "用于高血压和部分心力衰竭患者。", "base_price": 15.0},
    {"name": "氨氯地平", "category": "心血管", "tags": ["处方", "降压"], "usage": "用于高血压与稳定型心绞痛。", "base_price": 10.5},
    {"name": "厄贝沙坦", "category": "心血管", "tags": ["处方", "降压"], "usage": "用于原发性高血压和糖尿病肾病。", "base_price": 14.0},
    {"name": "美托洛尔", "category": "心血管", "tags": ["处方", "β受体阻滞剂"], "usage": "用于高血压、心绞痛、心律失常等。", "base_price": 11.0},
    {"name": "阿托伐他汀", "category": "心血管", "tags": ["处方", "降脂"], "usage": "用于高脂血症和动脉粥样硬化风险控制。", "base_price": 18.0},
    {"name": "瑞舒伐他汀", "category": "心血管", "tags": ["处方", "降脂"], "usage": "用于高脂血症及心血管风险管理。", "base_price": 22.0},
]


DOSAGE_FORMS = [
    {"suffix": "片", "pack": "24片", "multiplier": 1.00, "strengths": ["5mg", "10mg", "20mg", "50mg"]},
    {"suffix": "胶囊", "pack": "20粒", "multiplier": 1.08, "strengths": ["0.1g", "0.2g", "0.25g", "0.5g"]},
    {"suffix": "缓释片", "pack": "12片", "multiplier": 1.18, "strengths": ["25mg", "50mg", "75mg", "100mg"]},
    {"suffix": "颗粒", "pack": "10袋", "multiplier": 1.10, "strengths": ["2g", "3g", "5g", "10g"]},
]


MANUFACTURERS = [
    "华康制药",
    "安宁药业",
    "济仁医药",
    "天泽制药",
    "德元药业",
    "博信医药",
    "康禾制药",
    "瑞安制药",
]


DISEASE_LIBRARY = [
    {"icd_code": "J00", "name": "普通感冒", "symptoms": "鼻塞、流涕、咽痛、轻度发热", "treatment_plan": "休息补液，对症退热止痛，必要时复诊。"},
    {"icd_code": "J06.9", "name": "急性上呼吸道感染", "symptoms": "发热、咳嗽、咽痛、乏力", "treatment_plan": "对症治疗，观察病情变化，必要时血常规检查。"},
    {"icd_code": "J20.9", "name": "急性支气管炎", "symptoms": "咳嗽、咳痰、胸闷", "treatment_plan": "止咳祛痰，评估细菌感染证据后再考虑抗菌药。"},
    {"icd_code": "J18.9", "name": "社区获得性肺炎", "symptoms": "发热、咳痰、气促、胸痛", "treatment_plan": "完善影像和炎症指标，分层抗感染与支持治疗。"},
    {"icd_code": "J45.9", "name": "支气管哮喘", "symptoms": "喘息、胸闷、夜间咳嗽", "treatment_plan": "吸入糖皮质激素为基础，必要时加支气管扩张剂。"},
    {"icd_code": "J44.1", "name": "慢阻肺急性加重", "symptoms": "呼吸困难加重、咳痰增多", "treatment_plan": "雾化、支扩、氧疗，必要时抗感染与激素。"},
    {"icd_code": "J30.4", "name": "过敏性鼻炎", "symptoms": "喷嚏、鼻痒、清水样鼻涕", "treatment_plan": "抗组胺药、鼻喷激素及过敏原回避。"},
    {"icd_code": "J02.9", "name": "急性咽炎", "symptoms": "咽痛、吞咽不适、低热", "treatment_plan": "局部用药与对症支持，警惕细菌感染。"},
    {"icd_code": "J03.9", "name": "急性扁桃体炎", "symptoms": "咽痛、发热、扁桃体肿大", "treatment_plan": "对症治疗，必要时规范抗菌治疗。"},
    {"icd_code": "R05", "name": "急性咳嗽综合征", "symptoms": "阵发性咳嗽、夜间加重", "treatment_plan": "明确病因后分层处理，避免滥用抗生素。"},
    {"icd_code": "A09.9", "name": "急性胃肠炎", "symptoms": "腹痛、腹泻、恶心、呕吐", "treatment_plan": "补液纠正脱水，对症止泻止吐。"},
    {"icd_code": "K30", "name": "功能性消化不良", "symptoms": "餐后饱胀、早饱、上腹不适", "treatment_plan": "饮食干预，促胃动力或抑酸治疗。"},
    {"icd_code": "K21.9", "name": "胃食管反流病", "symptoms": "反酸、烧心、胸骨后不适", "treatment_plan": "生活方式干预，PPI 抑酸治疗。"},
    {"icd_code": "K25.9", "name": "胃溃疡", "symptoms": "上腹痛、反酸、餐后痛", "treatment_plan": "抑酸与胃黏膜保护，必要时幽门螺杆菌检测。"},
    {"icd_code": "K26.9", "name": "十二指肠溃疡", "symptoms": "空腹痛、夜间痛、反酸", "treatment_plan": "抑酸治疗，评估并根除幽门螺杆菌。"},
    {"icd_code": "K29.7", "name": "慢性胃炎", "symptoms": "上腹胀、嗳气、食欲下降", "treatment_plan": "饮食管理，针对病因和症状治疗。"},
    {"icd_code": "K52.9", "name": "非感染性肠炎", "symptoms": "腹痛、腹泻、便次增多", "treatment_plan": "对症处理，必要时肠镜和炎症筛查。"},
    {"icd_code": "K58.9", "name": "肠易激综合征", "symptoms": "腹痛伴排便习惯改变", "treatment_plan": "饮食和心理管理，个体化对症治疗。"},
    {"icd_code": "K59.0", "name": "功能性便秘", "symptoms": "排便困难、便次减少、粪便干结", "treatment_plan": "增加膳食纤维与饮水，必要时通便药。"},
    {"icd_code": "K76.0", "name": "脂肪肝", "symptoms": "多无症状，部分乏力、右上腹不适", "treatment_plan": "减重与代谢干预，动态监测肝功能。"},
    {"icd_code": "I10", "name": "原发性高血压", "symptoms": "头晕、头痛、血压升高", "treatment_plan": "生活方式干预结合长期降压药物管理。"},
    {"icd_code": "I25.1", "name": "冠状动脉粥样硬化性心脏病", "symptoms": "活动后胸痛胸闷", "treatment_plan": "抗血小板、降脂、控制危险因素。"},
    {"icd_code": "I20.9", "name": "稳定型心绞痛", "symptoms": "劳力性胸痛、休息后缓解", "treatment_plan": "抗缺血药物及危险因素管理。"},
    {"icd_code": "I48.9", "name": "心房颤动", "symptoms": "心悸、胸闷、乏力", "treatment_plan": "心率/节律控制和卒中风险抗凝评估。"},
    {"icd_code": "I50.9", "name": "慢性心力衰竭", "symptoms": "气促、下肢水肿、活动耐量下降", "treatment_plan": "利尿、神经内分泌阻断、容量管理。"},
    {"icd_code": "E78.5", "name": "高脂血症", "symptoms": "多无明显症状", "treatment_plan": "饮食运动干预，必要时他汀类药物治疗。"},
    {"icd_code": "G45.9", "name": "短暂性脑缺血发作", "symptoms": "短暂言语或肢体功能障碍", "treatment_plan": "卒中高危管理，抗血小板和危险因素控制。"},
    {"icd_code": "I63.9", "name": "脑梗死恢复期", "symptoms": "肢体乏力、言语障碍后遗症", "treatment_plan": "二级预防与康复训练并重。"},
    {"icd_code": "E11.9", "name": "2型糖尿病", "symptoms": "多饮、多尿、体重下降或无症状", "treatment_plan": "血糖分层管理，饮食运动加药物治疗。"},
    {"icd_code": "E11.4", "name": "糖尿病周围神经病变", "symptoms": "四肢麻木、针刺样疼痛", "treatment_plan": "强化控糖并进行神经营养和疼痛管理。"},
    {"icd_code": "E11.2", "name": "糖尿病肾病", "symptoms": "蛋白尿、肾功能下降", "treatment_plan": "控糖控压与肾脏保护治疗。"},
    {"icd_code": "E03.9", "name": "甲状腺功能减退症", "symptoms": "乏力、怕冷、便秘、体重增加", "treatment_plan": "甲状腺激素替代并定期复查甲功。"},
    {"icd_code": "E05.9", "name": "甲状腺功能亢进症", "symptoms": "心悸、多汗、手抖、体重下降", "treatment_plan": "抗甲状腺药物、对症和定期随访。"},
    {"icd_code": "E66.9", "name": "肥胖症", "symptoms": "体重指数升高、代谢异常风险增加", "treatment_plan": "营养、运动、行为干预，必要时药物治疗。"},
    {"icd_code": "M10.9", "name": "痛风", "symptoms": "关节红肿热痛、血尿酸升高", "treatment_plan": "急性期抗炎止痛，缓解期降尿酸。"},
    {"icd_code": "M81.9", "name": "骨质疏松症", "symptoms": "腰背痛、身高变矮、脆性骨折风险", "treatment_plan": "补钙维D、抗骨质疏松药及防跌倒管理。"},
    {"icd_code": "M17.9", "name": "膝骨关节炎", "symptoms": "膝痛、晨僵、活动受限", "treatment_plan": "体重管理、康复训练和分层镇痛。"},
    {"icd_code": "M54.5", "name": "下腰痛", "symptoms": "腰部疼痛、活动受限", "treatment_plan": "短期止痛、康复锻炼和姿势干预。"},
    {"icd_code": "M79.1", "name": "肌筋膜疼痛综合征", "symptoms": "局部压痛、放射痛、肌肉僵硬", "treatment_plan": "物理治疗、镇痛和肌肉放松。"},
    {"icd_code": "N39.0", "name": "尿路感染", "symptoms": "尿频、尿急、尿痛", "treatment_plan": "规范抗感染并增加饮水。"},
    {"icd_code": "N20.0", "name": "肾结石", "symptoms": "腰腹部绞痛、血尿", "treatment_plan": "止痛解痉、评估排石或外科干预。"},
    {"icd_code": "N40", "name": "前列腺增生", "symptoms": "排尿困难、夜尿增多", "treatment_plan": "药物改善排尿症状，必要时手术评估。"},
    {"icd_code": "N41.9", "name": "慢性前列腺炎", "symptoms": "会阴不适、尿频、尿急", "treatment_plan": "个体化抗炎、α受体阻滞剂及生活管理。"},
    {"icd_code": "L20.9", "name": "特应性皮炎", "symptoms": "反复瘙痒、湿疹样皮损", "treatment_plan": "保湿修复、外用抗炎药和过敏管理。"},
    {"icd_code": "L30.9", "name": "湿疹", "symptoms": "红斑、丘疹、渗出和瘙痒", "treatment_plan": "回避诱因，外用药物和皮肤屏障修复。"},
    {"icd_code": "L50.9", "name": "荨麻疹", "symptoms": "风团、皮肤瘙痒", "treatment_plan": "抗组胺为基础，查找并规避诱因。"},
    {"icd_code": "L70.0", "name": "寻常痤疮", "symptoms": "粉刺、丘疹、脓疱", "treatment_plan": "分级外用或口服治疗，规范护肤。"},
    {"icd_code": "B35.3", "name": "足癣", "symptoms": "趾间瘙痒、脱屑、糜烂", "treatment_plan": "局部抗真菌，保持足部干燥。"},
    {"icd_code": "B02.9", "name": "带状疱疹", "symptoms": "单侧疱疹伴神经痛", "treatment_plan": "尽早抗病毒并进行疼痛管理。"},
    {"icd_code": "F41.1", "name": "广泛性焦虑障碍", "symptoms": "持续紧张担忧、睡眠差、心悸", "treatment_plan": "心理治疗为主，必要时药物干预。"},
    {"icd_code": "F32.9", "name": "抑郁发作", "symptoms": "情绪低落、兴趣减退、睡眠食欲变化", "treatment_plan": "心理干预联合药物治疗并评估风险。"},
    {"icd_code": "G47.0", "name": "失眠障碍", "symptoms": "入睡困难、早醒、日间疲劳", "treatment_plan": "睡眠卫生教育，必要时短期药物治疗。"},
    {"icd_code": "G43.9", "name": "偏头痛", "symptoms": "反复头痛、恶心、畏光畏声", "treatment_plan": "急性期止痛，频发者行预防治疗。"},
    {"icd_code": "G44.2", "name": "紧张型头痛", "symptoms": "双侧压迫样头痛、颈肩紧张", "treatment_plan": "镇痛、放松训练与诱因管理。"},
    {"icd_code": "R53", "name": "慢性疲劳状态", "symptoms": "持续疲劳、注意力下降、睡眠质量差", "treatment_plan": "排除器质性疾病后进行综合管理。"},
]


def build_drug_rows(target: int = TARGET_DRUG_COUNT) -> list[dict]:
    rows = []
    manufacturer_cycle = cycle(MANUFACTURERS)
    idx = 0
    while len(rows) < target:
        ing = DRUG_INGREDIENTS[idx % len(DRUG_INGREDIENTS)]
        form = DOSAGE_FORMS[(idx // len(DRUG_INGREDIENTS)) % len(DOSAGE_FORMS)]
        strength = form["strengths"][idx % len(form["strengths"])]
        name = f"{ing['name']}{form['suffix']}"
        spec = f"{strength}*{form['pack']}"
        price = round(ing["base_price"] * form["multiplier"] + (idx % 6) * 0.7, 2)
        meta = {
            "category": ing["category"],
            "tags": ",".join(ing["tags"]),
            "price": price,
            "note": "seed-script",
        }
        rows.append(
            {
                "name": f"{name}-{len(rows) + 1:03d}",
                "specification": spec,
                "manufacturer": next(manufacturer_cycle),
                "usage_text": ing["usage"],
                "contraindications": json.dumps(meta, ensure_ascii=False),
            }
        )
        idx += 1
    return rows


def build_disease_rows(min_count: int = TARGET_DISEASE_COUNT) -> list[dict]:
    if len(DISEASE_LIBRARY) < min_count:
        raise ValueError(f"Disease library too small: {len(DISEASE_LIBRARY)} < {min_count}")
    return DISEASE_LIBRARY


def upsert_drugs(db, DrugModel, rows: list[dict]) -> tuple[int, int]:
    created = 0
    updated = 0
    for row in rows:
        item = db.query(DrugModel).filter(DrugModel.name == row["name"]).first()
        if item:
            item.specification = row["specification"]
            item.manufacturer = row["manufacturer"]
            item.usage_text = row["usage_text"]
            item.contraindications = row["contraindications"]
            updated += 1
        else:
            db.add(
                DrugModel(
                    name=row["name"],
                    specification=row["specification"],
                    manufacturer=row["manufacturer"],
                    usage_text=row["usage_text"],
                    contraindications=row["contraindications"],
                )
            )
            created += 1
    return created, updated


def upsert_diseases(db, DiseaseModel, rows: list[dict]) -> tuple[int, int]:
    created = 0
    updated = 0
    for row in rows:
        item = db.query(DiseaseModel).filter(DiseaseModel.name == row["name"]).first()
        if item:
            item.icd_code = row["icd_code"]
            item.symptoms = row["symptoms"]
            item.treatment_plan = row["treatment_plan"]
            updated += 1
        else:
            db.add(
                DiseaseModel(
                    icd_code=row["icd_code"],
                    name=row["name"],
                    symptoms=row["symptoms"],
                    treatment_plan=row["treatment_plan"],
                )
            )
            created += 1
    return created, updated


def main():
    parser = argparse.ArgumentParser(description="Seed drug and disease knowledge base data.")
    parser.add_argument("--dry-run", action="store_true", help="Only validate generated counts without writing DB.")
    args = parser.parse_args()

    drug_rows = build_drug_rows(TARGET_DRUG_COUNT)
    disease_rows = build_disease_rows(TARGET_DISEASE_COUNT)

    print(f"[seed] generated drugs: {len(drug_rows)}")
    print(f"[seed] generated diseases: {len(disease_rows)}")

    if args.dry_run:
        return

    from database import Base, SessionLocal, engine
    from models import Disease, Drug

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        drug_created, drug_updated = upsert_drugs(db, Drug, drug_rows)
        disease_created, disease_updated = upsert_diseases(db, Disease, disease_rows)
        db.commit()

        total_drugs = db.query(Drug).count()
        total_diseases = db.query(Disease).count()
        print(f"[seed] drugs created={drug_created}, updated={drug_updated}, total={total_drugs}")
        print(f"[seed] diseases created={disease_created}, updated={disease_updated}, total={total_diseases}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()

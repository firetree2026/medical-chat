import argparse

from sqlalchemy.orm import joinedload

from database import SessionLocal
from main import get_case_vector_store, index_medical_record_for_rag
from models import Consultation, Doctor, MedicalRecord, Patient, VectorStore


def parse_args():
    parser = argparse.ArgumentParser(description="重建历史病历的相似病例向量索引")
    parser.add_argument("--reset", action="store_true", help="先清空已有病例向量映射后再全量重建")
    return parser.parse_args()


def clear_existing_case_index(db):
    mappings = db.query(VectorStore).filter(VectorStore.biz_type == "medical_record").all()
    chunk_ids = [item.chunk_id for item in mappings if item.chunk_id]
    store = get_case_vector_store()
    if store and chunk_ids:
        try:
            store.delete(ids=chunk_ids)
        except Exception as exc:
            print(f"清理向量库旧索引时出现提示，可继续重建: {exc}")
    if mappings:
        db.query(VectorStore).filter(VectorStore.biz_type == "medical_record").delete(synchronize_session=False)
        db.commit()
    print(f"已清理 {len(chunk_ids)} 条病例向量映射。")


def rebuild_case_index(reset: bool = False):
    db = SessionLocal()
    try:
        if reset:
            clear_existing_case_index(db)

        records = (
            db.query(MedicalRecord)
            .options(
                joinedload(MedicalRecord.consultation).joinedload(Consultation.patient).joinedload(Patient.user),
                joinedload(MedicalRecord.consultation).joinedload(Consultation.doctor).joinedload(Doctor.user),
                joinedload(MedicalRecord.consultation).joinedload(Consultation.doctor).joinedload(Doctor.department),
            )
            .join(Consultation, Consultation.id == MedicalRecord.consultation_id)
            .filter(Consultation.status == "completed")
            .order_by(MedicalRecord.created_at.asc())
            .all()
        )

        if not records:
            print("未找到可建立索引的已完成病历。")
            return

        existing_ids = {
            item.biz_id
            for item in db.query(VectorStore).filter(VectorStore.biz_type == "medical_record").all()
        }

        indexed_count = 0
        skipped_count = 0
        for record in records:
            if not reset and record.id in existing_ids:
                skipped_count += 1
                continue
            index_medical_record_for_rag(db, record)
            indexed_count += 1
            patient_name = record.consultation.patient.user.username if record.consultation and record.consultation.patient and record.consultation.patient.user else "患者"
            print(f"[{indexed_count}] 已索引病历 #{record.id} - {patient_name}")

        db.commit()
        print("")
        print("病例向量索引重建完成。")
        print(f"本次新增索引: {indexed_count}")
        print(f"已跳过记录: {skipped_count}")
        print(f"已完成病历总数: {len(records)}")
        
    finally:
        db.close()


if __name__ == "__main__":
    args = parse_args()
    rebuild_case_index(reset=args.reset)

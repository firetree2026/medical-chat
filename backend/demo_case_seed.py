import argparse
import json
import time
from datetime import datetime
from uuid import uuid4

import requests


DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def assert_ok(response, label: str):
    if response.status_code >= 400:
        raise RuntimeError(f"{label} failed: {response.status_code} {response.text}")
    return response.json()


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def request_json(method: str, url: str, label: str, **kwargs):
    response = requests.request(method, url, timeout=kwargs.pop("timeout", 60), **kwargs)
    return assert_ok(response, label)


def build_demo_payloads():
    initial_text = (
        "我发热两天，喉咙痛，还有轻微咳嗽，今天体温最高 38.4℃，"
        "想先看看可能是什么问题。"
    )
    followup_text = (
        "还有鼻塞和流清鼻涕，没有胸痛，也没有呼吸困难，"
        "昨晚吃过一次布洛芬后体温降到 37.6℃。"
    )
    doctor_reply_text = (
        "请继续补充是否有扁桃体肿痛、黄痰、肌肉酸痛，"
        "以及近期是否接触过感冒患者。"
    )
    doctor_ai_instruction = (
        "请从医生答辩演示的角度，总结当前病情，"
        "给出结构化辅助意见和建议追问。"
    )
    final_patient_reply = (
        "扁桃体有点痛，没有黄痰，肌肉有些酸痛，"
        "办公室里这周有同事感冒。"
    )
    metric_payloads = [
        {"metric_name": "体温", "value": 38.4, "unit": "℃"},
        {"metric_name": "心率", "value": 104, "unit": "bpm"},
        {"metric_name": "体重", "value": 62.5, "unit": "kg"},
    ]
    return {
        "initial_text": initial_text,
        "followup_text": followup_text,
        "doctor_reply_text": doctor_reply_text,
        "doctor_ai_instruction": doctor_ai_instruction,
        "final_patient_reply": final_patient_reply,
        "metric_payloads": metric_payloads,
    }


def main():
    parser = argparse.ArgumentParser(description="Prepare one full demo case for thesis defense.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Backend base URL")
    parser.add_argument("--doctor-username", default="admin", help="Doctor/admin username")
    parser.add_argument("--doctor-password", default="admin123", help="Doctor/admin password")
    parser.add_argument("--patient-password", default="Demo123456", help="Generated patient password")
    parser.add_argument("--pause-ms", type=int, default=200, help="Pause between some write operations")
    args = parser.parse_args()

    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    patient_username = f"demo_patient_{stamp}_{uuid4().hex[:4]}"
    patient_password = args.patient_password
    demo_payloads = build_demo_payloads()

    register_payload = {"username": patient_username, "password": patient_password}
    request_json("POST", f"{args.base_url}/auth/register", "register", json=register_payload, timeout=30)
    patient_login = request_json(
        "POST",
        f"{args.base_url}/auth/login",
        "patient_login",
        json=register_payload,
        timeout=30,
    )
    patient_token = patient_login["token"]
    patient_user_id = patient_login["user_id"]

    ask_data = request_json(
        "POST",
        f"{args.base_url}/ask",
        "patient_first_ask",
        json={"text": demo_payloads["initial_text"], "user_id": patient_user_id},
        headers=auth_headers(patient_token),
        timeout=180,
    )
    session_id = ask_data["session_id"]

    for payload in demo_payloads["metric_payloads"]:
        request_json(
            "POST",
            f"{args.base_url}/health/add",
            "health_add",
            json={**payload, "user_id": patient_user_id},
            headers=auth_headers(patient_token),
            timeout=30,
        )
        time.sleep(args.pause_ms / 1000)

    request_json(
        "POST",
        f"{args.base_url}/ask",
        "patient_followup_ask",
        json={
            "text": demo_payloads["followup_text"],
            "session_id": session_id,
            "user_id": patient_user_id,
        },
        headers=auth_headers(patient_token),
        timeout=180,
    )

    doctor_login = request_json(
        "POST",
        f"{args.base_url}/admin/login",
        "doctor_login",
        json={"username": args.doctor_username, "password": args.doctor_password},
        timeout=30,
    )
    doctor_token = doctor_login["token"]

    queue = request_json(
        "GET",
        f"{args.base_url}/doctor/queue",
        "doctor_queue",
        headers=auth_headers(doctor_token),
        timeout=30,
    )
    request_json(
        "POST",
        f"{args.base_url}/doctor/consultations/{session_id}/claim",
        "doctor_claim",
        headers=auth_headers(doctor_token),
        timeout=30,
    )
    request_json(
        "POST",
        f"{args.base_url}/doctor/consultations/{session_id}/reply",
        "doctor_reply",
        json={"text": demo_payloads["doctor_reply_text"]},
        headers=auth_headers(doctor_token),
        timeout=30,
    )
    request_json(
        "POST",
        f"{args.base_url}/ask",
        "patient_answer_doctor",
        json={
            "text": demo_payloads["final_patient_reply"],
            "session_id": session_id,
            "user_id": patient_user_id,
        },
        headers=auth_headers(patient_token),
        timeout=180,
    )

    doctor_ai = request_json(
        "POST",
        f"{args.base_url}/doctor/consultations/{session_id}/ai-message",
        "doctor_ai_message",
        json={"instruction": demo_payloads["doctor_ai_instruction"]},
        headers=auth_headers(doctor_token),
        timeout=180,
    )
    decision_support = request_json(
        "GET",
        f"{args.base_url}/doctor/consultations/{session_id}/decision-support",
        "decision_support",
        headers=auth_headers(doctor_token),
        timeout=60,
    )
    consultation_detail = request_json(
        "GET",
        f"{args.base_url}/doctor/consultations/{session_id}",
        "doctor_consultation_detail",
        headers=auth_headers(doctor_token),
        timeout=30,
    )
    complete_data = request_json(
        "POST",
        f"{args.base_url}/doctor/consultations/{session_id}/complete",
        "doctor_complete",
        headers=auth_headers(doctor_token),
        timeout=60,
    )
    report_data = request_json(
        "POST",
        f"{args.base_url}/report/generate/{session_id}",
        "report_generate",
        headers=auth_headers(doctor_token),
        timeout=180,
    )
    patient_reports = request_json(
        "GET",
        f"{args.base_url}/reports",
        "patient_reports",
        params={"user_id": patient_user_id},
        headers=auth_headers(patient_token),
        timeout=30,
    )
    dashboard = request_json(
        "GET",
        f"{args.base_url}/health/dashboard",
        "health_dashboard",
        params={"user_id": patient_user_id},
        headers=auth_headers(patient_token),
        timeout=30,
    )

    summary = {
        "demo_ready": True,
        "base_url": args.base_url,
        "patient_credentials": {
            "username": patient_username,
            "password": patient_password,
        },
        "doctor_username": args.doctor_username,
        "session_id": session_id,
        "queue_count_before_claim": len(queue),
        "consultation_status": complete_data["status"],
        "message_count": len(consultation_detail["messages"]),
        "triage": ask_data.get("triage", {}),
        "department": decision_support["department_recommendation"]["name"],
        "top_diseases": [item["name"] for item in decision_support["top_diseases"]],
        "soap_sections": list(complete_data["soap"].keys()),
        "patient_ai_preview": ask_data.get("answer", "")[:220],
        "doctor_ai_preview": doctor_ai.get("chat", {}).get("content", "")[:220],
        "report_preview": report_data.get("report", "")[:220],
        "report_count": len(patient_reports),
        "dashboard": dashboard,
    }

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

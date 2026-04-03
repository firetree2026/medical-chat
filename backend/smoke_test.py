import json
import time
from datetime import datetime
from uuid import uuid4

import requests


BASE_URL = "http://127.0.0.1:8000"


def assert_ok(response, label):
    if response.status_code >= 400:
        raise RuntimeError(f"{label} failed: {response.status_code} {response.text}")
    return response.json()


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def main():
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    patient_username = f"patient_{stamp}_{uuid4().hex[:4]}"
    patient_password = "Test123456"

    register_payload = {"username": patient_username, "password": patient_password}
    assert_ok(requests.post(f"{BASE_URL}/auth/register", json=register_payload, timeout=30), "register")
    login_data = assert_ok(requests.post(f"{BASE_URL}/auth/login", json=register_payload, timeout=30), "login")
    patient_token = login_data["token"]
    patient_user_id = login_data["user_id"]

    ask_data = assert_ok(
        requests.post(
            f"{BASE_URL}/ask",
            json={
                "text": "我发烧两天，喉咙痛，还伴有轻微咳嗽，请先帮我判断一下。",
                "user_id": patient_user_id,
            },
            headers=auth_headers(patient_token),
            timeout=180,
        ),
        "patient_ask",
    )
    session_id = ask_data["session_id"]

    for payload in [
        {"user_id": patient_user_id, "metric_name": "体温", "value": 38.2, "unit": "℃"},
        {"user_id": patient_user_id, "metric_name": "心率", "value": 108, "unit": "bpm"},
    ]:
        assert_ok(requests.post(f"{BASE_URL}/health/add", json=payload, headers=auth_headers(patient_token), timeout=30), "health_add")
        time.sleep(0.2)

    doctor_login = assert_ok(
        requests.post(f"{BASE_URL}/admin/login", json={"username": "admin", "password": "admin123"}, timeout=30),
        "doctor_login",
    )
    doctor_token = doctor_login["token"]

    queue = assert_ok(requests.get(f"{BASE_URL}/doctor/queue", headers=auth_headers(doctor_token), timeout=30), "doctor_queue")
    assert_ok(requests.post(f"{BASE_URL}/doctor/consultations/{session_id}/claim", headers=auth_headers(doctor_token), timeout=30), "doctor_claim")
    assert_ok(
        requests.post(
            f"{BASE_URL}/doctor/consultations/{session_id}/reply",
            json={"text": "请补充是否有鼻塞、流涕，以及最高体温和服药情况。"},
            headers=auth_headers(doctor_token),
            timeout=30,
        ),
        "doctor_reply",
    )
    assert_ok(
        requests.post(
            f"{BASE_URL}/doctor/consultations/{session_id}/ai-message",
            json={"instruction": "请从医生角度总结当前病情，并给出建议继续追问的问题。"},
            headers=auth_headers(doctor_token),
            timeout=180,
        ),
        "doctor_ai_message",
    )
    decision_support = assert_ok(
        requests.get(
            f"{BASE_URL}/doctor/consultations/{session_id}/decision-support",
            headers=auth_headers(doctor_token),
            timeout=60,
        ),
        "decision_support",
    )

    consultation_detail = assert_ok(
        requests.get(f"{BASE_URL}/doctor/consultations/{session_id}", headers=auth_headers(doctor_token), timeout=30),
        "doctor_consultation_detail",
    )
    complete_data = assert_ok(
        requests.post(
            f"{BASE_URL}/doctor/consultations/{session_id}/complete",
            headers=auth_headers(doctor_token),
            timeout=60,
        ),
        "doctor_complete",
    )

    report_data = assert_ok(
        requests.post(f"{BASE_URL}/report/generate/{session_id}", headers=auth_headers(doctor_token), timeout=180),
        "report_generate",
    )
    patient_reports = assert_ok(
        requests.get(f"{BASE_URL}/reports", params={"user_id": patient_user_id}, headers=auth_headers(patient_token), timeout=30),
        "patient_reports",
    )
    admin_stats = assert_ok(requests.get(f"{BASE_URL}/admin/stats", headers=auth_headers(doctor_token), timeout=30), "admin_stats")
    admin_alerts = assert_ok(requests.get(f"{BASE_URL}/admin/alerts", headers=auth_headers(doctor_token), timeout=30), "admin_alerts")

    summary = {
        "patient_username": patient_username,
        "session_id": session_id,
        "queue_count": len(queue),
        "consultation_status": complete_data["status"],
        "message_count": len(consultation_detail["messages"]),
        "department": decision_support["department_recommendation"]["name"],
        "top_diseases": [item["name"] for item in decision_support["top_diseases"]],
        "soap_sections": list(complete_data["soap"].keys()),
        "report_preview": report_data.get("report", "")[:160],
        "patient_report_count": len(patient_reports),
        "waiting_count": admin_stats.get("waiting_count"),
        "alert_count": len(admin_alerts),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

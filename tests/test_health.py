from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone

from app.main import app
from app import models
from app.database import SessionLocal

client = TestClient(app)


def test_health_cek():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_verification_request():
    response = client.post(
        "/verification-requests",
        json={
            "patient_id": "TEST-001",
            "purpose": "BPJS eligibility verification"
        }
    )

    assert response.status_code == 201
    assert response.json()["patient_id"] == "TEST-001"
    assert response.json()["status"] == "PENDING_CONSENT"

def test_verify_otp_success():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "OTP-001",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    otp_response = client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    otp = otp_response.json()["otp"]

    verify_response = client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": otp}
    )

    assert verify_response.status_code == 200
    assert verify_response.json()["message"] == "OTP verified successfully"


def test_verify_otp_wrong():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "OTP-002",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    verify_response = client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": "000000"}
    )

    assert verify_response.status_code == 400
    assert verify_response.json()["detail"] == "Invalid OTP"

def test_verify_otp_expired():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "OTP-003",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    db = SessionLocal()
    try:
        verification = db.get(
            models.VerificationRequest,
            request_id
        )

        verification.otp_expires_at = (
            datetime.now(timezone.utc) - timedelta(minutes=1)
        )

        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": "123456"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "OTP has expired"

def test_consent_without_otp():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "CONSENT-001",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    response = client.post(
        f"/verification-requests/{request_id}/consent",
        json={"approved": True}
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "OTP must be verified before consent"

def test_consent_approved():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "CONSENT-002",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    otp_response = client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    otp = otp_response.json()["otp"]

    client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": otp}
    )

    response = client.post(
        f"/verification-requests/{request_id}/consent",
        json={"approved": True}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "CONSENTED"

def test_consent_rejected():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "CONSENT-003",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    otp_response = client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    otp = otp_response.json()["otp"]

    client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": otp}
    )

    response = client.post(
        f"/verification-requests/{request_id}/consent",
        json={"approved": False}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "CONSENT_REJECTED"

def test_bpjs_without_consent():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "BPJS-001",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    response = client.post(
        f"/verification-requests/{request_id}/verify-bpjs"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Patient consent is required before BPJS verification"
    )

def test_bpjs_registered():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    otp_response = client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    otp = otp_response.json()["otp"]

    client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": otp}
    )

    client.post(
        f"/verification-requests/{request_id}/consent",
        json={"approved": True}
    )

    response = client.post(
        f"/verification-requests/{request_id}/verify-bpjs"
    )

    assert response.status_code == 200
    assert response.json()["bpjs_registered"] is True
    assert response.json()["patient_id"] == "1"

def test_bpjs_not_registered():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "2",
            "purpose": "BPJS eligibility verification"
        }
    )

    request_id = create_response.json()["id"]

    otp_response = client.post(
        f"/verification-requests/{request_id}/generate-otp"
    )

    otp = otp_response.json()["otp"]

    client.post(
        f"/verification-requests/{request_id}/verify-otp",
        json={"otp": otp}
    )

    client.post(
        f"/verification-requests/{request_id}/consent",
        json={"approved": True}
    )

    response = client.post(
        f"/verification-requests/{request_id}/verify-bpjs"
    )

    assert response.status_code == 200
    assert response.json()["bpjs_registered"] is False
    assert response.json()["patient_id"] == "2"

def test_get_verification_request_success():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "Testing GET endpoint"
        }
    )

    request_id = create_response.json()["id"]

    response =  client.get(
        f"/verification-requests/{request_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == request_id
    assert response.json()["patient_id"] == "1"
    assert response.json()["purpose"] == "Testing GET endpoint"

def test_get_verification_request_not_found():
    response = client.get(
        "/verification-requests/id-yang-tidak-ada"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Request not found"

def test_create_verification_request_rejects_blank_patient_id():
    response = client.post(
        "/verification-requests",
        json={
            "patient_id": " ",
            "purpose": "Testing validation"
        }
    )

    assert response.status_code == 422

def test_create_verification_request_rejects_short_purpose():
    response = client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "abc"
        }
    )

    assert response.status_code == 422

def test_update_verification_request_success():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "Original verification purpose"
        }
    )

    request_id = create_response.json()["id"]

    response = client.put(
        f"/verification-requests/{request_id}",
        json={
            "purpose": "Updated verification purpose"
        }
    )

    assert response.status_code == 200
    assert response.json()["purpose"] == "Updated verification purpose"

def test_update_verification_request_not_found():
    response = client.put(
        "/verification-requests/id-yang-tidak-ada",
        json={
            "purpose": "Updated verification purpose"
        }
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Request not found"

# test berhasil menghapus request
def test_delete_verification_request_success():
    create_response = client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "Testing delete endpoint"
        }
    )

    request_id = create_response.json()["id"]

    response = client.delete(
        f"/verification-requests/{request_id}"
    )

    assert response.status_code == 200
    assert response.json()["message"] == (
        "Verification request deleted successfully"
    )

    get_response = client.get(
        f"/verification-requests/{request_id}"
    )

    assert get_response.status_code == 404

# test menghapus request yang tidak ditemukan
def test_delete_verification_request_not_found():
    response = client.delete(
        "/verification-requests/id-yang-tidak-ada"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Request not found"

# test mengambil daftar verification request
def test_list_verification_requests():
    client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "Testing list endpoint"
        }
    )

    response = client.get("/verification-requests")

    assert response.status_code == 200
    assert len(response.json()) >= 1

def test_list_verification_requests_pagination():
    for i in range(3):
        client.post(
            "/verification-requests",
            json={
                "patient_id": str(i + 1),
                "purpose": "Testing pagination"
            }
        )

    response = client.get(
        "/verification-requests?skip=0&limit=2"
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

def test_list_verification_requests_filter_status():
    client.post(
        "/verification-requests",
        json={
            "patient_id": "1",
            "purpose": "Testing status filter"
        }
    )

    response = client.get(
        "/verification-requests?status=PENDING_CONSENT"
    )

    assert response.status_code == 200

    for item in response.json():
        assert item["status"] == "PENDING_CONSENT"
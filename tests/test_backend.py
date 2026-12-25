import asyncio
import copy
import json
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

import api
from audit_service import execute_audit, validate_fields
from dnotifier_client import ClientInfo


class FakeDNotifier:
    def __init__(self):
        self.calls = []
        self.current_model = "fake-model"

    async def send_ai(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        text = json.dumps(kwargs["input"]["messages"][0]["content"], default=str)
        if "Extract respondent answers" in text:
            return {
                "data": {
                    "output": json.dumps(
                        [
                            {
                                "field_id": "age",
                                "status": "EXTRACTED",
                                "candidate_answer": "35",
                                "evidence_quote": "I am thirty-five years old.",
                                "explanation": "Respondent stated their age.",
                            }
                        ]
                    )
                }
            }
        return {
            "data": {
                "output": json.dumps(
                    [
                        {
                            "field_id": "age",
                            "verification_status": "SUPPORTED",
                            "verification_note": "The quote supports the candidate answer.",
                        }
                    ]
                )
            }
        }


def _install_fake_connection(monkeypatch, fake):
    monkeypatch.setattr(api, "_runs", {})
    monkeypatch.setattr(api, "_notifier", fake)
    monkeypatch.setattr(
        api,
        "_connection",
        ClientInfo(
            app_id="1234567890",
            user_id="test-user",
            current_model="fake-model",
            ai_enabled=True,
            max_ai_requests_per_month=100,
            max_ai_words_per_month=10000,
        ),
    )


def _create_audit(client, fields, recording=b"synthetic recording"):
    return client.post(
        "/api/audits",
        files={"recording": ("sample.wav", recording, "audio/wav")},
        data={"fields": json.dumps(fields)},
    )


def _wait_for_status(client, run_id, expected_status):
    for _ in range(100):
        response = client.get(f"/api/audits/{run_id}")
        assert response.status_code == 200
        payload = response.json()
        if payload["status"] == expected_status:
            return payload
        time.sleep(0.01)
    raise AssertionError(f"Audit did not reach status {expected_status!r}.")


def test_field_validation():
    validated = validate_fields(
        [
            {"field_id": "", "question": "Missing ID", "answer_type": "text", "submitted": "x"},
            {"field_id": "age", "question": "", "answer_type": "integer", "submitted": "53"},
            {"field_id": "age", "question": "How old?", "answer_type": "integer", "submitted": "53"},
        ]
    )
    assert len(validated.errors) == 2
    assert validated.ai_fields[0].field_id == "age"

    valid = validate_fields(
        [
            {"field_id": "age", "question": "How old?", "answer_type": "integer", "submitted": ""}
        ]
    )
    assert valid.errors == []
    assert valid.submitted_answers == {"age": ""}


def test_duplicate_valid_field_ids_are_rejected():
    validated = validate_fields(
        [
            {"field_id": "age", "question": "How old?", "answer_type": "integer"},
            {"field_id": "age", "question": "Age in years?", "answer_type": "integer"},
        ]
    )

    assert len(validated.ai_fields) == 1
    assert validated.errors == ["Row 2: Field ID 'age' is duplicated."]


def test_validation_error_does_not_start_a_run(monkeypatch):
    _install_fake_connection(monkeypatch, FakeDNotifier())
    fields = [
        {"field_id": "age", "question": "How old?", "answer_type": "integer"},
        {"field_id": "district", "question": "", "answer_type": "text"},
    ]

    with TestClient(api.app) as client:
        response = _create_audit(client, fields)

    assert response.status_code == 422
    assert api._runs == {}


def test_real_audit_flow_never_sends_submitted_markers():
    marker_age = "SUBMITTED_AGE_MARKER_7D91"
    marker_count = "SUBMITTED_COUNT_MARKER_AE44"
    fake = FakeDNotifier()

    fields = [
        {
            "field_id": "age",
            "question": "How old are you?",
            "answer_type": "integer",
            "submitted": marker_age,
        },
        {
            "field_id": "household_size",
            "question": "How many people live in your household?",
            "answer_type": "integer",
            "submitted": marker_count,
        },
    ]
    validated = validate_fields(fields)
    assert validated.errors == []

    result = asyncio.run(
        execute_audit(
            notifier=fake,
            user_id="test-user",
            audio_bytes=b"synthetic recording bytes",
            audio_filename="synthetic.wav",
            ai_fields=validated.ai_fields,
            submitted_answers=validated.submitted_answers,
            session_id="isolation-test",
        )
    )

    assert len(fake.calls) == 2
    for call in fake.calls:
        payload = json.dumps(call, default=str)
        assert marker_age not in payload
        assert marker_count not in payload
        assert "submitted_answer" not in payload

    assert result.findings[0].submitted_answer == marker_age


def test_audit_endpoint_never_sends_submitted_markers(monkeypatch):
    marker_age = "HTTP_SUBMITTED_AGE_MARKER_48C2"
    marker_count = "HTTP_SUBMITTED_COUNT_MARKER_91AF"
    fake = FakeDNotifier()
    _install_fake_connection(monkeypatch, fake)
    fields = [
        {
            "field_id": "age",
            "question": "How old are you?",
            "answer_type": "integer",
            "submitted": marker_age,
        },
        {
            "field_id": "household_size",
            "question": "How many people live in your household?",
            "answer_type": "integer",
            "submitted": marker_count,
        },
    ]

    with TestClient(api.app) as client:
        created = _create_audit(client, fields)
        assert created.status_code == 202
        result = _wait_for_status(client, created.json()["id"], "complete")

    assert result["findings"]
    assert len(fake.calls) == 2
    for call in fake.calls:
        payload = json.dumps(call, default=str)
        assert marker_age not in payload
        assert marker_count not in payload
        assert "submitted_answer" not in payload


def test_failed_audit_releases_recording_from_run(monkeypatch):
    _install_fake_connection(monkeypatch, FakeDNotifier())

    async def fail_audit(**kwargs):
        raise RuntimeError("simulated stage failure")

    monkeypatch.setattr(api, "execute_audit", fail_audit)
    fields = [
        {"field_id": "age", "question": "How old?", "answer_type": "integer"}
    ]

    with TestClient(api.app) as client:
        created = _create_audit(client, fields)
        assert created.status_code == 202
        failed = _wait_for_status(client, created.json()["id"], "failed")

    assert failed["error"]["message"] == "simulated stage failure"
    assert api._runs[created.json()["id"]].recording is None


def test_upload_limit_accepts_limit_and_rejects_one_byte_over(monkeypatch):
    fake = FakeDNotifier()
    _install_fake_connection(monkeypatch, fake)
    monkeypatch.setattr(api, "MAX_UPLOAD_BYTES", 8)

    async def complete_audit(**kwargs):
        return SimpleNamespace(findings=[], extractor_meta={}, verifier_meta={})

    monkeypatch.setattr(api, "execute_audit", complete_audit)
    fields = [
        {"field_id": "age", "question": "How old?", "answer_type": "integer"}
    ]

    with TestClient(api.app) as client:
        accepted = _create_audit(client, fields, recording=b"12345678")
        assert accepted.status_code == 202
        _wait_for_status(client, accepted.json()["id"], "complete")

        oversized = _create_audit(client, fields, recording=b"123456789")

    assert oversized.status_code == 413


def test_demo_endpoint_labels_demo_and_disables_decisions():
    with TestClient(api.app) as client:
        response = client.get("/api/demo-results")

    assert response.status_code == 200
    body = response.json()
    assert body["demo"] is True
    assert body["decisions_enabled"] is False
    assert len(body["findings"]) == 3


def test_delete_unknown_run():
    with TestClient(api.app) as client:
        response = client.delete("/api/audits/not-a-real-run")

    assert response.status_code == 404


def test_create_poll_and_delete_audit():
    fake = FakeDNotifier()
    api._notifier = fake
    api._connection = ClientInfo(
        app_id="1234567890",
        user_id="test-user",
        current_model="fake-model",
        ai_enabled=True,
        max_ai_requests_per_month=100,
        max_ai_words_per_month=10000,
    )

    fields = [
        {
            "field_id": "age",
            "question": "How old are you?",
            "answer_type": "integer",
            "submitted": "53",
        }
    ]

    with TestClient(api.app) as client:
        created = client.post(
            "/api/audits",
            files={"recording": ("sample.wav", b"synthetic recording", "audio/wav")},
            data={"fields": json.dumps(fields)},
        )
        assert created.status_code == 202
        run_id = created.json()["id"]

        polled = client.get(f"/api/audits/{run_id}")
        assert polled.status_code == 200

        deleted = client.delete(f"/api/audits/{run_id}")
        assert deleted.status_code == 200
        assert deleted.json() == {"deleted": True, "id": run_id}

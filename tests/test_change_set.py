"""Engine changes from the clinical-engine instruction set. Neutral fixtures only."""
from conftest import TEST_PACKS
import json

import pytest

from clinestra import Actor, Harness
from clinestra_platform.auth import APIKeyAuth, HASHED_FORMAT, accept_new_key, hash_api_key

S = "site_a"
DR = Actor(id="dr_a", site=S, role="clinician")
DR2 = Actor(id="dr_b", site=S, role="clinician")
ADMIN = Actor(id="admin", site=S, role="admin")
LEAD = Actor(id="lead_a", site=S, role="clinical_lead")
AGENT = Actor(id="bot", site=S, role="clinician", actor_type="agent")
SYS = Actor(id="system:reactions", site=S, role="system", actor_type="system")


@pytest.fixture
def h():
    return Harness(packs=TEST_PACKS)


def patient(h):
    return h.create(DR, "patient", {"name": "Asha", "country": "IN", "gender": "female", "age_years": 34})


def _evidence():
    return [{"id": "fx-1", "title": "Fixture source", "source_type": "local_sop"}]


def test_short_keys_are_rejected_and_hashed_keys_match():
    with pytest.raises(ValueError):
        accept_new_key("too-short")
    raw = "TEST_ONLY_" + ("k" * 24)
    accept_new_key(raw)
    auth = APIKeyAuth({"format": HASHED_FORMAT, "keys": [{
        "key_id": "key_1", "prefix": raw[:6], "hash": hash_api_key(raw),
        "actor": {"id": "dr_a", "site": S, "role": "clinician"}, "revoked": False,
    }]})
    assert auth._match(raw).id == "dr_a"
    assert auth._match(raw + "nope") is None
    assert "TEST_ONLY_" not in json.dumps(auth.entries)


def test_production_refuses_plaintext_keys(monkeypatch):
    monkeypatch.setenv("CLINESTRA_MODE", "production")
    with pytest.raises(RuntimeError, match="plaintext"):
        APIKeyAuth({"k": {"id": "a", "site": S, "role": "admin"}})


def test_health_reports_unreviewed_override(monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from clinestra_platform import create_app
    monkeypatch.setenv("CLINESTRA_ALLOW_UNREVIEWED_PACKS", "1")
    monkeypatch.setenv("CLINESTRA_DEV_AUTH", "1")
    monkeypatch.delenv("CLINESTRA_API_KEYS", raising=False)
    client = TestClient(create_app())
    body = client.get("/v1/health").json()
    assert body["unreviewed_content"] is True
    assert body["mode"] == "pilot"

from conftest import TEST_PACKS
import warnings

import pytest

from clinestra import Actor, Harness

S = "site_a"
DR = Actor(id="dr_a", site=S, role="clinician")
AGENT = Actor(id="bot", site=S, role="clinician", actor_type="agent")


@pytest.fixture
def h():
    return Harness(packs=TEST_PACKS)


def setup_patient(h, consent=True):
    p = h.create(DR, "patient", {"name": "Asha", "country": "IN", "gender": "female", "age_years": 34})
    if consent:
        c = h.create(DR, "consent", {"patient_id": p.id, "consent_scope": "ai"})
        h.transition(DR, "consent", c.id, "granted")
    return p


# ── HTTP ──
@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from clinestra_platform import APIKeyAuth, create_app
    keys = {"k_dr": {"id": "dr_a", "site": S, "role": "clinician"},
            "k_dr2": {"id": "dr_b", "site": S, "role": "clinician"},
            "k_nurse": {"id": "nurse", "site": S, "role": "nurse"},
            "k_bot": {"id": "bot", "site": S, "role": "clinician", "actor_type": "agent"}}
    return TestClient(create_app(Harness(packs=TEST_PACKS), APIKeyAuth(keys)))


def auth(k):
    return {"Authorization": f"Bearer {k}"}


def test_api_requires_auth_and_generates_typed_routes(client):
    assert client.get("/v1/patients").status_code == 401
    spec = client.get("/openapi.json").json()
    for path in ("/v1/patients", "/v1/clinical-states/{id}/transition", "/v1/note-pages/{id}/transition",
                 "/v1/proposals/{id}/accept", "/v1/tools/call", "/v1/journeys/{id}/move"):
        assert path in spec["paths"], path
    assert "ObservationCreate" in spec["components"]["schemas"]
    assert len(client.get("/v1/concepts", headers=auth("k_dr")).json()) == 31


def test_api_flow_with_proposals_and_approvals(client):
    r = client.post("/v1/patients", json={"name": "A", "country": "IN", "gender": "male", "age_years": 40}, headers=auth("k_dr"))
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.post("/v1/conditions", json={"patient_id": pid, "code": "mdd"}, headers=auth("k_nurse")).status_code == 403
    assert client.post("/v1/conditions", json={"patient_id": pid, "code": "mdd"}, headers=auth("k_dr")).status_code == 201
    r = client.post("/v1/cohort-memberships", json={"patient_id": pid, "cohort_key": "cohort_mdd", "reason": "Diagnosis"},
                    headers=auth("k_dr"))
    assert r.status_code == 201
    props = client.get("/v1/proposals", params={"patient_id": pid, "status": "pending"}, headers=auth("k_dr")).json()
    assert client.post(f"/v1/proposals/{props[0]['id']}/accept", json={}, headers=auth("k_dr")).status_code == 200
    plans = client.get("/v1/careplans", params={"patient_id": pid}, headers=auth("k_dr")).json()
    assert plans[0]["status"] == "draft"
    rec = client.post("/v1/clinical-records", json={"patient_id": pid}, headers=auth("k_nurse")).json()
    page = client.post("/v1/note-pages", json={"patient_id": pid, "record_id": rec["id"], "definition_key": "mdd_case_sheet"},
                       headers=auth("k_nurse")).json()
    r = client.post(f"/v1/note-pages/{page['id']}/transition", json={"to": "approved"}, headers=auth("k_nurse"))
    assert r.status_code == 422   # required blocks missing
    client.patch(f"/v1/note-pages/{page['id']}", json={"blocks": {"mood_and_affect_narrative": "Low",
                                                                  "suicidal_ideation_screen": "none"}}, headers=auth("k_nurse"))
    r = client.post(f"/v1/note-pages/{page['id']}/transition", json={"to": "approved"}, headers=auth("k_dr"))
    assert r.status_code == 202 and r.json()["subject_id"] == page["id"]
    assert client.post(f"/v1/approvals/{r.json()['id']}/decide", json={"approve": True}, headers=auth("k_dr")).status_code == 403
    assert client.post(f"/v1/approvals/{r.json()['id']}/decide", json={"approve": True}, headers=auth("k_dr2")).status_code == 200
    assert client.get(f"/v1/note-pages/{page['id']}", headers=auth("k_dr")).json()["status"] == "approved"
    assert client.get(f"/v1/patients/{pid}/timeline/verify", headers=auth("k_dr")).json()["valid"]


def test_api_tools_endpoint(client):
    pid = client.post("/v1/patients", json={"name": "A", "country": "IN", "gender": "male", "age_years": 40},
                      headers=auth("k_dr")).json()["id"]
    assert client.get("/v1/tools", params={"patient_id": pid}, headers=auth("k_bot")).status_code == 200
    r = client.post("/v1/tools/call", json={"name": "summarize_patient", "patient_id": pid}, headers=auth("k_bot"))
    assert r.status_code == 403   # no ai consent
    c = client.post("/v1/consents", json={"patient_id": pid, "consent_scope": "ai"}, headers=auth("k_dr")).json()
    client.post(f"/v1/consents/{c['id']}/transition", json={"to": "granted"}, headers=auth("k_dr"))
    r = client.post("/v1/tools/call", json={"name": "summarize_patient", "patient_id": pid}, headers=auth("k_bot"))
    assert r.status_code == 200 and "summary" in r.json()


def test_dev_auth_warns():
    from clinestra_platform import DevHeaderAuth
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        DevHeaderAuth()
    assert w


def test_api_create_from_definition_fills_required_fields(client):
    pid = client.post("/v1/patients", json={"name": "A", "country": "IN", "gender": "male", "age_years": 40},
                      headers=auth("k_dr")).json()["id"]
    body = {"patient_id": pid, "definition_key": "ssri_sertraline"}
    assert client.post("/v1/regimens", json=body, headers=auth("k_nurse")).status_code == 403
    r = client.post("/v1/regimens", json=body, headers=auth("k_dr"))
    assert r.status_code == 201 and r.json()["name"] == "Sertraline first line"
    assert client.post("/v1/regimens", json={"patient_id": pid}, headers=auth("k_dr")).status_code == 422

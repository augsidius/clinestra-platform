"""Run the curl calls in the sign-in, portal, consent form, notes and evidence pages, in order. If this fails, the docs are wrong."""
import json
import re
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from clinestra import Harness  # noqa: E402
from clinestra_platform import packs  # noqa: E402
from clinestra_platform.app import create_app  # noqa: E402
from clinestra_platform.auth import APIKeyAuth  # noqa: E402

DOCS = Path(__file__).resolve().parents[1] / "docs"
KEYS = {"k_admin": {"id": "admin_1", "site": "clinic_1", "role": "admin"}, "k_dr": {"id": "dr_rao", "site": "clinic_1", "role": "clinician"}}
PNG = "data:image/png;base64,iVBORw0KGgo="


def calls(page):
    """[(method, path, body)] for every curl in a page."""
    out = []
    for block in re.findall(r"```bash\n(.*?)```", (DOCS / page).read_text(encoding="utf-8"), re.S):
        for cmd in re.split(r"(?m)^(?=curl )", block):
            m = re.match(r'curl -s (?:-X (\w+) )?"?\$API([^\s"]+)', cmd)
            if m:
                body = re.search(r"-d '(.*?)'", cmd, re.S)
                out.append((m[1] or ("POST" if body else "GET"), m[2], json.loads(body[1]) if body else None))
    return out


@pytest.fixture()
def run(monkeypatch):
    monkeypatch.setenv("CLINESTRA_SITE", "clinic_1")
    c = TestClient(create_app(Harness(packs=list(packs.DEFAULT)), auth=APIKeyAuth(KEYS)))

    def go(method, path, body=None, key="k_admin", expect=(200, 201)):
        r = c.request(method, "/v1" + path, json=body, headers={"Authorization": f"Bearer {key}"} if key else {})
        assert r.status_code in expect, f"{method} {path}: {r.status_code} {r.text[:300]}"
        return r.json()
    return go


def patient(run):
    return run("POST", "/patients", {"name": "Asha K", "country": "IN", "gender": "female", "age_years": 54,
                                     "demographics": {"phone": "9800000001"}}, "k_dr")["id"]


def test_accounts(run):
    setup, first, login, add = calls("accounts.md")
    assert run(*setup, key=None) == {"username": "admin", "password_unset": True}
    assert run(*first, key=None)["token"].startswith("st-")
    token = run(*login, key=None)["token"]
    run(*add, key=token)
    r = run("POST", "/auth/login", {"username": "dr_rao", "password": add[2]["password"]}, key=None)
    assert r["must_change_password"] and r["setup_token"]
    run("GET", "/patients", key=r["setup_token"], expect=(401, 403))
    done = run("POST", "/auth/password", {"new_password": "another-password"}, key=r["setup_token"])
    assert run("GET", "/me", key=done["token"])["id"] == "dr_rao"


def test_portal(run):
    pid = patient(run)
    request, verify, session, webhook = calls("portal.md")
    code = run(*request, key=None)["dev_otp"]
    ticket = run(verify[0], verify[1], {**verify[2], "otp": code}, key=None)["ticket"]
    token = run(session[0], session[1], {**session[2], "ticket": ticket, "patient_id": pid}, key=None)["token"]
    assert run("GET", f"/patients/{pid}", key=token)["name"] == "Asha K"
    assert run(*webhook)["settings"]["otp_provider"] == "webhook"


def test_consent_forms(run):
    pid = patient(run)
    install, publish, send, sign = calls("consent_forms.md")
    library = run("GET", "/consent-forms/library")
    text = (DOCS / "consent_forms.md").read_text(encoding="utf-8")
    assert all(f"`{t['id']}`" in text for t in library)
    d = run(*install)
    assert d["key"] == send[2]["definition_key"]
    run(publish[0], publish[1].replace("def_123", d["id"]), publish[2])
    s = run(send[0], send[1], {**send[2], "patient_id": pid}, "k_dr")
    link = s["patient_link"].split("/")[-1]
    run("GET", f"/public/consent/{link}", key=None)
    run("POST", f"/public/consent/{link}/sign", {"values": {"choice": "I agree"}, "signatures": {"patient_signature": PNG}}, key=None)
    assert run("GET", f"/consent-forms/sessions/{s['id']}", key="k_dr")["status"] == "completed"
    assert run("GET", f"/consent-forms/sessions/{s['id']}/fhir", key="k_dr")["resourceType"] == "Consent"
    assert run("GET", f"/consents?patient_id={pid}", key="k_dr")[0]["consent_scope"] == "ai"

    g = run("POST", "/consent-forms/library/general_treatment/install")
    run("POST", f"/definitions/{g['id']}/transition", {"to": "published"})
    s = run("POST", "/consent-forms/sessions", {"definition_key": g["key"], "patient_id": pid}, "k_dr")
    key = next(f["key"] for f in s["fields"] if f["signer"] == "clinician" and f["type"] == "signature")
    assert key in sign[2]["signatures"], key
    run(sign[0], sign[1].replace("cfs_123", s["id"]), {**sign[2], "signatures": {key: PNG}}, "k_dr")


def test_clinical_notes(run):
    pid = patient(run)
    e = run("POST", "/encounters", {"patient_id": pid, "definition_key": "opd_visit"}, "k_dr")
    listing, fill, final = calls("clinical_notes.md")
    page = run(listing[0], listing[1].replace("pat_123", pid), key="k_dr")[0]["id"]
    run(fill[0], fill[1].replace("page_123", page), fill[2], "k_dr")
    assert run(final[0], final[1].replace("page_123", page), final[2], "k_dr")["status"] == "finalized"
    assert {o["code"] for o in run("GET", f"/observations?patient_id={pid}", key="k_dr")} >= {"bp_systolic", "bp_diastolic"}
    assert run("GET", f"/emr/encounter_base/get_encounter_by_id?encounter_id={e['id']}", key="k_dr")["page_id"] == page
    run("POST", "/emr/clinical_notes/add_page", {"encounter_id": e["id"], "name": "Extra"}, "k_dr")


def test_evidence(run):
    (ask,) = calls("evidence.md")
    top = run(*ask, key="k_dr")["results"][0]
    assert top["definition"] == "protocol:evidence_chronic_kidney_disease"
    assert "pmid_32970396" in {e["id"] for e in top["evidence"]}


@pytest.mark.parametrize("page", sorted(p.name for p in DOCS.glob("*.md")))
def test_routes_exist(page):
    """Every `METHOD /v1/...` a page names is served. Agent routes need clinestra-agents."""
    from clinestra_platform import ai
    if not ai.enabled():
        pytest.skip("clinestra-agents is not installed")
    spec = create_app(Harness(packs=()), auth=APIKeyAuth(KEYS)).openapi()["paths"]
    shape = lambda p: re.sub(r"\{[^}]*\}|(?<=/)[a-z]+_\d+", "{}", p.split("?")[0].rstrip("/"))
    served = {(m.upper(), shape(p)) for p, ops in spec.items() for m in ops}
    missing = [f"{m} {p}" for m, p in re.findall(r"`(GET|POST|PUT|PATCH|DELETE) (/v1/[^\s`]*)`", (DOCS / page).read_text(encoding="utf-8"))
               if (m, shape(p)) not in served and "{path}" not in p and "{resource}" not in p]
    assert not missing

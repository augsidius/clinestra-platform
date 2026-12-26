"""
Administration and patient-portal routes:

    /v1/admin/...    staff keys, administrators, navigation, portal settings, the administration log
    /v1/portal/...   patient portal: code sign-in, sessions, site config, and the voice interview when the agents are installed

All state is per site. Admin = role ``admin`` or listed in the site's admins.
"""

import json
import os
import re
import secrets
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from clinestra.base import ROLES, Actor
from clinestra.inprocess import AGENT_ID, PORTAL_ID, HarnessError, identity
from clinestra.state import SiteState

from . import ai
from .defaults import DEFAULT_FEATURES, DEFAULT_NAV
from .portal import sessions as portal

__all__ = ["mount_admin", "PortalSessionAuth", "default_site"]


class PortalSessionAuth:
    """Wraps an authenticator: ``pt-...`` bearer tokens are patient portal sessions; anything else goes to ``inner``."""

    def __init__(self, inner, store):
        self.inner, self.store = inner, store

    def __getattr__(self, name):  # keys, _path ... of the wrapped authenticator
        return getattr(self.inner, name)

    def __call__(self, request: Request) -> Actor:
        header = request.headers.get("authorization", "")
        token = header[7:] if header.lower().startswith("bearer ") else ""
        if token.startswith(portal.SESSION_PREFIX):
            site = portal.site_of_token(token)
            actor = portal.session_actor(SiteState(self.store, site), token) if site else None
            if not actor:
                raise HTTPException(401, "Your session has ended. Please sign in again.")
            return actor
        return self.inner(request)


def _keys(auth) -> Dict[str, Any]:
    return getattr(auth, "keys", None) or {}


def _any_admin_role(auth) -> bool:
    """True once any configured key has role admin. CLINESTRA_ADMINS is then ignored."""
    for value in _keys(auth).values():
        role = value.role if isinstance(value, Actor) else (value.get("role") if isinstance(value, dict) else None)
        if role == "admin":
            return True
    return False


def _keys_path(auth) -> Optional[str]:
    return getattr(auth, "_path", None)


def default_site(auth) -> str:
    """The install's main site: ``CLINESTRA_SITE``, else the portal service's site in the keys file, else the first
    staff key's site. Used where there is no signed-in actor (portal sign-in, ``/v1/health``)."""
    if os.environ.get("CLINESTRA_SITE"):
        return os.environ["CLINESTRA_SITE"]
    actors = [v if isinstance(v, Actor) else Actor(**v) for v in _keys(auth).values()]
    for a in actors:
        if a.id == PORTAL_ID:
            return a.site
    staff = [a.site for a in actors if a.role != "patient"]
    return staff[0] if staff else "dev_site"


def _mask(value: Optional[str]) -> str:
    """A hint that identifies a key without revealing it."""
    v = value or ""
    return "" if not v else ("•" * 6 if len(v) < 12 else f"{v[:4]}…{v[-4:]}")


def mount_admin(app: FastAPI, h, auth) -> None:
    store = h.store
    iv = ai.module("interview") if ai.enabled() else None

    # ───────────────────────── identity ─────────────────────────
    def st_for(site: str) -> SiteState:
        st = SiteState(store, site)
        if st.kv_get("admins") is None and not _any_admin_role(auth):
            st.kv_set("admins", [a.strip() for a in os.environ.get("CLINESTRA_ADMINS", "").split(",") if a.strip()])
        return st

    def svc(actor_id: str, site: str) -> Actor:
        return identity(actor_id, site, _keys(auth))

    def who(request: Request) -> dict:
        actor = auth(request)
        st = st_for(actor.site)
        me = actor.model_dump()
        listed = actor.id in (st.kv_get("admins") or [])
        # Once a key has role admin, CLINESTRA_ADMINS and the site list cannot promote a clinician.
        if _any_admin_role(auth):
            me["is_admin"] = actor.actor_type != "agent" and actor.role == "admin"
        else:
            me["is_admin"] = actor.actor_type != "agent" and (listed or actor.role == "admin")
        me["_actor"] = actor
        return me

    def admin(me: dict = Depends(who)) -> dict:
        if not me.get("is_admin"):
            raise HTTPException(403, "Administrator access required")
        return me

    A, ADMIN = Depends(who), Depends(admin)

    def public(me: dict) -> dict:
        return {k: v for k, v in me.items() if k != "_actor"}

    def portal_site(site: Optional[str] = None) -> str:
        """Site served by the unauthenticated portal endpoints (one portal per install unless ?site= is given)."""
        return site or default_site(auth)

    def herr(e: HarnessError):
        return HTTPException(e.status, e.detail)

    @app.get("/v1/admin/me", tags=["Administration"])
    def admin_me(me: dict = A):
        return public(me)

    @app.get("/v1/admin/log", tags=["Administration"])
    def admin_actions(limit: int = 200, me: dict = ADMIN):
        rows = sorted(st_for(me["site"]).records("_ai.admin_log"), key=lambda r: r["at"], reverse=True)[:min(limit, 1000)]
        return [{"id": r["id"], "at": r["at"], "actor": r["actor"], "action": r["action"],
                 "detail": json.dumps(r["detail"]) if r.get("detail") is not None else None} for r in rows]

    # ───────────────────────── staff & access (API keys file) ─────────────────────────
    def _read_keys() -> dict:
        path = _keys_path(auth)
        if not path or not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def _write_keys(k: dict) -> None:
        path = _keys_path(auth)
        if not path:
            raise HTTPException(501, "Staff keys are managed by your identity provider, not a keys file")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(k, f, indent=2)
        os.replace(tmp, path)  # the authenticator reloads the file on its next request

    @app.get("/v1/admin/staff", tags=["Administration"])
    def staff(me: dict = ADMIN):
        admins = st_for(me["site"]).kv_get("admins", []) or []
        return [{**v, "key_hint": _mask(k), "is_admin": v["id"] in admins or v.get("role") == "admin"}
                for k, v in _read_keys().items() if v.get("site") == me["site"] and not k.startswith(portal.SESSION_PREFIX)]

    class StaffIn(BaseModel):
        id: str
        role: str
        site: Optional[str] = None
        actor_type: str = "human"
        patient_id: Optional[str] = None

    @app.post("/v1/admin/staff", status_code=201, tags=["Administration"])
    def add_staff(body: StaffIn, me: dict = ADMIN):
        if body.role not in ROLES:
            raise HTTPException(400, f"Role must be one of {list(ROLES)}")
        if not re.fullmatch(r"[a-z0-9_]{2,40}", body.id):
            raise HTTPException(400, "User id: lowercase letters, digits, underscore")
        keys = _read_keys()
        if any(v["id"] == body.id for v in keys.values()):
            raise HTTPException(409, "That user id already has a key; use Rotate")
        key = f"{me['site'][:8]}-{body.id}-{secrets.token_urlsafe(18)}"
        entry: Dict[str, Any] = {"id": body.id, "site": me["site"], "role": body.role}
        if body.actor_type == "agent":
            entry["actor_type"] = "agent"
        if body.patient_id:
            entry["patient_id"] = body.patient_id
        keys[key] = entry
        _write_keys(keys)
        st_for(me["site"]).admin_log(me["id"], "staff.added", entry)
        return {"user": entry, "api_key": key, "note": "Shown once. Hand it to the user securely."}

    @app.post("/v1/admin/staff/{uid}/rotate", tags=["Administration"])
    def rotate_staff(uid: str, me: dict = ADMIN):
        keys = _read_keys()
        old = next((k for k, v in keys.items() if v["id"] == uid and v.get("site") == me["site"]), None)
        if not old:
            raise HTTPException(404, "No such user")
        entry = keys.pop(old)
        key = f"{me['site'][:8]}-{uid}-{secrets.token_urlsafe(18)}"
        keys[key] = entry
        _write_keys(keys)
        st_for(me["site"]).admin_log(me["id"], "staff.rotated", {"id": uid})
        return {"user": entry, "api_key": key, "note": "Shown once. The old key stopped working."}

    @app.delete("/v1/admin/staff/{uid}", tags=["Administration"])
    def revoke_staff(uid: str, me: dict = ADMIN):
        if uid == me["id"]:
            raise HTTPException(400, "You cannot revoke your own key")
        keys = _read_keys()
        keep = {k: v for k, v in keys.items() if not (v["id"] == uid and v.get("site") == me["site"])}
        if len(keep) == len(keys):
            raise HTTPException(404, "No such user")
        _write_keys(keep)
        st_for(me["site"]).admin_log(me["id"], "staff.revoked", {"id": uid})
        return {"ok": True}

    @app.put("/v1/admin/admins", tags=["Administration"])
    def set_admins(body: List[str], me: dict = ADMIN):
        if me["id"] not in body and me["role"] != "admin":
            raise HTTPException(400, "Keep yourself in the admin list (another admin can remove you)")
        st = st_for(me["site"])
        st.kv_set("admins", sorted(set(body)))
        st.admin_log(me["id"], "admins.saved", body)
        return st.kv_get("admins")

    # ───────────────────────── console configuration (navigation, features, branding) ─────────────────────────
    def _nav(st: SiteState) -> List[dict]:
        saved = {n["id"]: n for n in (st.kv_get("navigation") or [])}
        return [{**d, **saved.get(d["id"], {})} for d in DEFAULT_NAV]

    def _features(st: SiteState) -> dict:
        return {**DEFAULT_FEATURES, **(st.kv_get("features") or {})}

    def _ai_state(st: SiteState) -> dict:
        if not ai.enabled():
            return {"connected": False, "enabled": False}
        policy = {**ai.module("defaults").DEFAULT_POLICY, **(st.kv_get("policy") or {})}
        return {"connected": ai.module("routes").connected(st), "enabled": policy.get("ai_enabled", True)}

    @app.get("/v1/ai/config", tags=["AI"], summary="AI features and navigation for this user")
    def ai_config(me: dict = A):
        """What the console needs at start: navigation for this role, feature switches, agents available to this user."""
        st = st_for(me["site"])
        role = me.get("role")
        nav = [n for n in _nav(st) if n["enabled"] and (role in n["roles"] or me.get("is_admin"))]
        agents = [] if not ai.enabled() else [{k: a.get(k) for k in ("id", "name", "description", "scope", "level", "kind", "color", "icon", "is_default", "skills",
                                         "owner_id", "care_team_key", "care_team_name")}
                  for a in ai.module("agents").visible_to(h, st, me, svc(AGENT_ID, me["site"]))]
        return {"me": public(me), "navigation": nav, "features": _features(st), "agents": agents,
                "ai": _ai_state(st)}

    @app.get("/v1/admin/navigation", tags=["Administration"])
    def get_navigation(me: dict = ADMIN):
        st = st_for(me["site"])
        return {"navigation": _nav(st), "features": _features(st)}

    @app.put("/v1/admin/navigation", tags=["Administration"])
    def put_navigation(body: Dict[str, Any], me: dict = ADMIN):
        st = st_for(me["site"])
        if "navigation" in body:
            st.kv_set("navigation", [{k: n[k] for k in ("id", "label", "group", "roles", "enabled") if k in n} for n in body["navigation"]])
        if "features" in body:
            st.kv_set("features", {k: v for k, v in body["features"].items() if k in DEFAULT_FEATURES})
        st.admin_log(me["id"], "navigation.saved", body)
        return {"navigation": _nav(st), "features": _features(st)}

    # ───────────────────────── patient portal ─────────────────────────
    class PhoneIn(BaseModel):
        phone: str
        site: Optional[str] = None

    class VerifyIn(BaseModel):
        phone: str
        otp: str
        site: Optional[str] = None

    class SessionIn(BaseModel):
        patient_id: str
        ticket: Optional[str] = None
        site: Optional[str] = None

    def _portal_ctx(site: Optional[str] = None):
        s = portal_site(site)
        return st_for(s), svc(PORTAL_ID, s)

    @app.get("/v1/portal/config", tags=["Patient portal"])
    def portal_config(site: Optional[str] = None):
        st, service = _portal_ctx(site)
        s = portal.settings(st)
        out = {k: s[k] for k in ("enabled", "app_name", "tagline", "primary_color", "logo_url", "tabs", "coach_agent_id", "languages", "otp_length")}
        out["dev_mode"] = s["otp_provider"] in ("dev_screen", "dev_fixed")
        org = s["organization"]
        out["organization"] = org
        try:
            directory = portal.public_directory(h, st, service)
        except HarnessError:
            directory = {"programs": [], "providers": []}
        out["programs"] = directory["programs"] if s.get("show_programs", True) else []
        out["providers"] = directory["providers"] if s.get("show_providers", True) else []
        name = org.get("short_name") or org.get("name") or s["app_name"]
        out["interview"] = {"enabled": False, "title": "", "subtitle": "", "max_minutes": 0}
        if iv:
            ivs = iv.interview_settings(s)
            rt = iv.realtime_settings(st)
            out["interview"] = {"enabled": bool(ivs["enabled"] and rt["enabled"] and rt["key_configured"]), "title": ivs["title"].replace("{org}", name),
                                "subtitle": ivs["subtitle"], "max_minutes": rt["max_minutes"]}
        return out

    @app.get("/v1/portal/site/{site_key}/config", tags=["Patient portal"])
    def portal_site_config(site_key: str, site: Optional[str] = None):
        st, service = _portal_ctx(site)
        if not portal.settings(st)["enabled"]:
            raise HTTPException(403, "Profile has been disabled")
        if site_key.lower() != portal.site_id(st):
            raise HTTPException(404, "Site not found")
        return portal.site_config(h, st, service, portal_config(site)["interview"])

    @app.get("/v1/portal/site", tags=["Patient portal"])
    def portal_default_site(site: Optional[str] = None):
        st, _ = _portal_ctx(site)
        return {"site_id": portal.site_id(st)}

    @app.post("/v1/portal/otp/request", tags=["Patient portal"])
    def portal_otp_request(body: PhoneIn, request: Request):
        st, service = _portal_ctx(body.site)
        try:
            ip = request.client.host if request.client else None
            return portal.request_otp(h, st, service, body.phone, ip=ip)
        except (ValueError, PermissionError) as e:
            raise HTTPException(400, str(e))

    @app.post("/v1/portal/otp/verify", tags=["Patient portal"])
    def portal_otp_verify(body: VerifyIn):
        st, service = _portal_ctx(body.site)
        try:
            return portal.verify_otp(h, st, service, body.phone, body.otp)
        except ValueError as e:
            raise HTTPException(400, str(e))

    def _bearer(request: Request) -> Optional[str]:
        header = request.headers.get("authorization", "")
        return header[7:] if header.lower().startswith("bearer ") else None

    @app.post("/v1/portal/session", tags=["Patient portal"])
    def portal_session(body: SessionIn, request: Request):
        token = _bearer(request)
        site = body.site or (portal.site_of_token(token) if token and not body.ticket else None)
        st, service = _portal_ctx(site)
        try:
            return portal.start_session(h, st, service, body.ticket, body.patient_id, current_token=None if body.ticket else token)
        except (ValueError, PermissionError) as e:
            raise HTTPException(400, str(e))

    @app.post("/v1/portal/logout", tags=["Patient portal"])
    def portal_logout(request: Request):
        token = _bearer(request) or ""
        site = portal.site_of_token(token)
        if site:
            portal.end_session(st_for(site), token)
        return {"ok": True}

    @app.get("/v1/admin/portal", tags=["Administration"])
    def get_portal(me: dict = ADMIN):
        st = st_for(me["site"])
        return {"settings": portal.settings(st), "sessions": portal.active_sessions(st)}

    @app.put("/v1/admin/portal", tags=["Administration"])
    def put_portal(body: Dict[str, Any], me: dict = ADMIN):
        st = st_for(me["site"])
        clean = {k: v for k, v in body.items() if k in portal.DEFAULT_PORTAL}
        cur = st.kv_get("portal") or {}
        if "organization" in clean:
            clean["organization"] = {**(cur.get("organization") or {}), **clean["organization"]}
        st.kv_set("portal", {**cur, **clean})
        portal.clear_cache(st.site)
        st.admin_log(me["id"], "portal.saved", {k: v for k, v in clean.items() if k != "otp_webhook_url"})
        return {"settings": portal.settings(st), "sessions": portal.active_sessions(st)}

    @app.post("/v1/admin/portal/purge", tags=["Administration"])
    def purge_portal(me: dict = ADMIN):
        return {"removed": portal.purge(st_for(me["site"]))}

    if iv is None:
        return

    # ───────────────────────── voice interview ─────────────────────────
    class InterviewIn(BaseModel):
        patient_id: Optional[str] = None
        language: Optional[str] = None   # the language chosen in the app (en, hi ...)

    class FinishIn(BaseModel):
        patient_id: Optional[str] = None
        transcript: List[dict] = Field(default_factory=list)   # [{role: user|assistant, text}]
        findings: Optional[dict] = None                         # finish_interview arguments from the model

    def _patient(me: dict) -> Actor:
        if me.get("role") != "patient":
            raise HTTPException(403, "The voice interview is for patients signed in to the portal")
        return me["_actor"]

    @app.post("/v1/portal/interview/session", tags=["Patient portal"])
    def interview_session(body: InterviewIn, me: dict = A):
        patient = _patient(me)
        st = st_for(me["site"])
        s = portal.settings(st)
        org = s["organization"].get("short_name") or s["organization"].get("name") or s["app_name"]
        try:
            cfg = {**iv.interview_settings(s), "open_language": (s.get("languages") or ["en"])[0], "language": body.language}
            return iv.create_session(h, st, patient, body.patient_id, org, cfg)
        except LookupError as e:
            raise HTTPException(503, str(e))
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except HarnessError as e:
            raise herr(e)
        except Exception as e:  # httpx errors, OpenAI refusals
            if isinstance(e, RuntimeError) or type(e).__module__.startswith("httpx"):
                raise HTTPException(502, str(e))
            raise

    @app.post("/v1/portal/site/{site_key}/interview/guest-session", tags=["Patient portal"],
              summary="Speak first: a voice session before sign-in (no record access; rate limited)")
    def interview_guest_session(site_key: str, request: Request, site: Optional[str] = None):
        st, _ = _portal_ctx(site)
        s = portal.settings(st)
        if not s["enabled"] or site_key.lower() != portal.site_id(st):
            raise HTTPException(404, "Site not found")
        org = s["organization"].get("short_name") or s["organization"].get("name") or s["app_name"]
        try:
            peer = request.client.host if request.client else "unknown"
            # Behind a local reverse proxy (dev server, nginx) every caller is loopback: use the forwarded client address.
            fwd = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()  # the hop our proxy appended
            ip = fwd if fwd and peer in ("127.0.0.1", "::1", "localhost") else peer
            return iv.create_guest_session(st, ip, org, iv.interview_settings(s))
        except LookupError as e:
            raise HTTPException(503, str(e))
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except OverflowError as e:
            raise HTTPException(429, str(e))
        except Exception as e:  # httpx errors, OpenAI refusals
            if isinstance(e, RuntimeError) or type(e).__module__.startswith("httpx"):
                raise HTTPException(502, str(e))
            raise

    @app.post("/v1/portal/interview/finish", tags=["Patient portal"])
    def interview_finish(body: FinishIn, me: dict = A):
        patient = _patient(me)
        st = st_for(me["site"])
        try:
            return iv.finish(h, st, patient, svc(AGENT_ID, me["site"]), svc(PORTAL_ID, me["site"]), body.patient_id, body.transcript,
                             body.findings, iv.interview_settings(portal.settings(st)))
        except ValueError as e:
            raise HTTPException(400, str(e))
        except HarnessError as e:
            raise herr(e)

    @app.get("/v1/admin/realtime", tags=["Administration"])
    def get_realtime(me: dict = ADMIN):
        st = st_for(me["site"])
        return {"settings": iv.realtime_settings(st), "interview": iv.interview_settings(portal.settings(st))}

    @app.put("/v1/admin/realtime", tags=["Administration"])
    def put_realtime(body: Dict[str, Any], me: dict = ADMIN):
        st = st_for(me["site"])
        if "interview" in body:
            cur = st.kv_get("portal") or {}
            cur["interview"] = {**(cur.get("interview") or {}), **{k: v for k, v in body["interview"].items() if k in iv.DEFAULT_INTERVIEW}}
            st.kv_set("portal", cur)
        return {"settings": iv.save_realtime(st, body.get("settings") or {}, me["id"]), "interview": iv.interview_settings(portal.settings(st))}

    @app.post("/v1/admin/realtime/test", tags=["Administration"])
    def test_realtime(me: dict = ADMIN):
        return iv.test_key(st_for(me["site"]))

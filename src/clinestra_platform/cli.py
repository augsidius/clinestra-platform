"""Command line for the platform: the SDK's commands plus setup, serving, keys and checks."""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import importlib.util
import json
import os
import platform
import re
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from clinestra import cli as sdk
from clinestra.cli import (
    EXIT_FAIL, EXIT_OK, EXIT_USAGE, Stop, _as_url, _db_kind, _db_url, _dump, _env_path,
    _load, _open_store, _require_existing_sqlite, _sqlite_path, _write_private, redact_url,
)

from . import packs as platform_packs
from ._version import __version__

DEFAULT_DB = "sqlite:///clinestra.db"
DEFAULT_PACKS = ",".join(platform_packs.DEFAULT)

LOOPBACK = ("127.0.0.1", "localhost", "::1")
HASHED_FORMAT = "hashed-v1"
DEV_PEPPER = "clinestra-dev-pepper"
DB_VARS = ("CLINESTRA_DATABASE_URL", "DATABASE_URL", "CLINESTRA_DB")

# name, default, description
SETTINGS = (
    ("CLINESTRA_MODE", "pilot", "pilot allows unapproved content; production does not"),
    ("CLINESTRA_DATABASE_URL", DEFAULT_DB, "sqlite:///file.db, postgresql://... or mysql://..."),
    ("DATABASE_URL", None, "Used when CLINESTRA_DATABASE_URL is not set"),
    ("CLINESTRA_DB", None, "SQLite file (older setting)"),
    ("CLINESTRA_PACKS", DEFAULT_PACKS, "Comma-separated packs"),
    ("CLINESTRA_HOST", "127.0.0.1", "Address to bind"),
    ("CLINESTRA_PORT", "8000", "Port to bind"),
    ("CLINESTRA_CORS_ORIGINS", None, "Browser origins allowed to call the API"),
    ("CLINESTRA_API_KEYS", None, "Path to the API keys file"),
    ("CLINESTRA_KEY_PEPPER", None, "Secret mixed into stored API key hashes"),
    ("CLINESTRA_MASTER_KEY", None, "Encrypts stored provider keys"),
    ("CLINESTRA_MASTER_KEY_FILE", None, "File holding the master key"),
    ("CLINESTRA_ADMIN_ALL_ROLES", "0", "1 lets admins act as clinicians (pilots only)"),
    ("CLINESTRA_ADMINS", None, "Bootstrap admin ids"),
    ("CLINESTRA_DEV_AUTH", None, "1 trusts identity headers (local only)"),
    ("CLINESTRA_ENV", None, "development enables local-only conveniences"),
    ("CLINESTRA_AI", None, "0 turns the AI routes off"),
    ("CLINESTRA_ALLOW_UNREVIEWED_PACKS", None, "1 reports unreviewed content but allows it"),
    ("CLINESTRA_REGIMEN_COUNTER_SIGN", None, "Regimen counter-signing policy"),
    ("CLINESTRA_SITE", None, "Default site"),
    ("CLINESTRA_BOOTSTRAP_USER", None, "First user created on an empty install"),
    ("CLINESTRA_DICTATION_PROMPT_FILE", None, "Your own dictation prompt"),
)
KNOWN = {s[0] for s in SETTINGS}
NOT_SECRET = {"CLINESTRA_API_KEYS", "CLINESTRA_MASTER_KEY_FILE"}


def _is_secret(name: str) -> bool:
    return name not in NOT_SECRET and bool(re.search(r"KEY|PEPPER|SECRET|PASSWORD|TOKEN", name))


def _shown(name: str, value):
    if value is None or value == "":
        return value
    return "***" if _is_secret(name) else redact_url(value)


def _read_env(path) -> dict:
    """Parse a .env file for display and checks. Loading into the process is clinestra.settings.load_env."""
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = re.sub(r"^export\s+", "", name.strip())
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = re.sub(r"\s+#.*$", "", value)
        out[name] = value
    return out


def _env_value(value: str) -> str:
    if not re.search(r"[\s#'\"]", value):
        return value
    return f"'{value}'" if "'" not in value else '"' + value.replace('"', '\\"') + '"'


def _new_key() -> str:
    return secrets.token_urlsafe(32)


def _hash_key(raw: str, pepper: str) -> str:
    return hmac.new(pepper.encode(), raw.encode(), hashlib.sha256).hexdigest()


def _key_entry(raw: str, actor: dict, pepper: str, expires=None) -> dict:
    return {"key_id": "key_" + secrets.token_hex(8), "prefix": raw[:6], "hash": _hash_key(raw, pepper), "actor": actor,
            "created_at": datetime.now(timezone.utc).isoformat(), "expires_at": expires, "last_used_at": None,
            "revoked": False}


def _keys_path(args) -> Path:
    path = getattr(args, "file", None) or os.environ.get("CLINESTRA_API_KEYS")
    if not path:
        raise Stop("No keys file. Pass --file, or set CLINESTRA_API_KEYS (clinestra-platform init does this).", EXIT_USAGE)
    return Path(path)


def _read_keys(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not (isinstance(data, dict) and data.get("format") == HASHED_FORMAT):
        raise Stop(f"{path} holds plaintext keys. Hash it first: clinestra-platform keys import --file {path} --out keys.hashed.json")
    return data


def _pepper() -> str:
    pepper = os.environ.get("CLINESTRA_KEY_PEPPER")
    if pepper:
        return pepper
    if os.environ.get("CLINESTRA_MODE") == "production":
        raise Stop("Production needs CLINESTRA_KEY_PEPPER. Generate an environment with: clinestra-platform init", EXIT_USAGE)
    print("Warning: CLINESTRA_KEY_PEPPER is not set; using the development pepper.", file=sys.stderr)
    return DEV_PEPPER


def _expiry(text):
    if not text:
        return None
    match = re.fullmatch(r"(\d+)d", text)
    if match:
        return (datetime.now(timezone.utc) + timedelta(days=int(match[1]))).isoformat()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).isoformat()
    except ValueError:
        raise Stop("--expires takes a number of days such as 90d, or an ISO date such as 2027-01-31.", EXIT_USAGE)


def _valid_master_key(value: str) -> bool:
    try:
        return len(base64.urlsafe_b64decode(value.encode())) == 32
    except (ValueError, TypeError):
        return False


def _valid_db_url(url: str) -> bool:
    return _db_kind(url) in ("postgresql", "mysql", "sqlite") and (bool(urlsplit(url).hostname) or url.startswith("sqlite:///"))


def _serve(args):
    _load(args)
    host = args.host or os.environ.get("CLINESTRA_HOST") or "127.0.0.1"
    try:
        port = int(args.port or os.environ.get("CLINESTRA_PORT") or 8000)
    except ValueError:
        raise Stop("CLINESTRA_PORT must be a number.", EXIT_USAGE)
    if args.dev and host not in LOOPBACK:
        sys.exit(f"Refusing --dev on {host}: it trusts identity headers. Use --keys, or bind to 127.0.0.1.")
    try:
        import uvicorn
    except ImportError:
        sys.exit("Serving needs uvicorn: pip install -e .")
    if args.db or args.database_url:
        for name in DB_VARS:
            os.environ.pop(name, None)
    if args.db:
        os.environ["CLINESTRA_DATABASE_URL"] = _as_url(args.db)
        if _sqlite_path(_as_url(args.db)):
            os.environ["CLINESTRA_DB"] = args.db  # the master key file is kept next to this
    if args.database_url:
        os.environ["CLINESTRA_DATABASE_URL"] = args.database_url
    if args.packs:
        os.environ["CLINESTRA_PACKS"] = args.packs
    if args.keys:
        os.environ["CLINESTRA_API_KEYS"] = args.keys
    if args.cors_origin:
        os.environ["CLINESTRA_CORS_ORIGINS"] = ",".join(args.cors_origin)
    if args.mode:
        os.environ["CLINESTRA_MODE"] = args.mode
    if args.allow_unreviewed_packs:
        os.environ["CLINESTRA_ALLOW_UNREVIEWED_PACKS"] = "1"
    if args.dev:
        os.environ["CLINESTRA_DEV_AUTH"] = "1"
        os.environ.setdefault("CLINESTRA_ENV", "development")
        print("Development auth is ON: identity is taken from X-Actor-* headers. Never expose this beyond localhost.")
    from .app import create_app
    try:
        app = create_app()
    except RuntimeError as exc:
        sys.exit(redact_url(exc))
    url = _db_url()
    auth = "development headers" if os.environ.get("CLINESTRA_DEV_AUTH") else f"API keys ({os.environ.get('CLINESTRA_API_KEYS')})"
    print(f"Clinestra Clinical API {__version__} on http://{host}:{port}  (docs at /docs)")
    print(f"  mode      {os.environ.get('CLINESTRA_MODE', 'pilot')}")
    print(f"  database  {redact_url(url)}")
    print(f"  packs     {os.environ.get('CLINESTRA_PACKS') or DEFAULT_PACKS}")
    print(f"  auth      {auth}")
    if args.reload:
        here = str(Path(__file__).resolve().parent)
        uvicorn.run("clinestra_platform.app:create_app", factory=True, host=host, port=port, log_level="info",
                    reload=True, reload_dirs=[here])
    else:
        uvicorn.run(app, host=host, port=port, log_level="info")


def _ask(label: str, default=None, choices=None, secret=False) -> str:
    hint = f" [{default}]" if default not in (None, "") else ""
    options = f" ({'/'.join(choices)})" if choices else ""
    while True:
        prompt = f"{label}{options}{hint}: "
        value = (getpass.getpass(prompt) if secret else input(prompt)).strip() or (default or "")
        if value and (not choices or value in choices):
            return value
        print("Please enter a valid value.")


# --database choice: name, URL kind, example URL
SERVERS = {"postgres": ("Postgres", "postgresql", "postgresql://user:password@host:5432/db"),
           "mysql": ("MySQL", "mysql", "mysql://user:password@host:3306/db")}


def _init(args):
    root = Path(args.dir)
    interactive = not args.yes
    if interactive and not sys.stdin.isatty():
        raise Stop("No terminal to ask questions on. Pass --yes and the options you want.", EXIT_USAGE)
    mode, database, url, sqlite_path = args.mode, args.database, args.database_url, args.sqlite_path
    packs, host, port, cors, admin, site = args.packs, args.host, args.port, args.cors_origin, args.admin_id, args.site
    if url and not database:
        database = {"postgresql": "postgres", "mysql": "mysql"}.get(_db_kind(url), "sqlite")
    if interactive:
        print("Clinestra setup. Press Enter to accept a default.\n")
        mode = _ask("Mode", mode or "pilot", ("pilot", "production"))
        database = _ask("Database", database or "sqlite", ("sqlite", "postgres", "mysql"))
        if database in SERVERS and not url:
            url = _ask(f"{SERVERS[database][0]} URL, {SERVERS[database][2]} (hidden)", secret=True)
        elif database == "sqlite":
            sqlite_path = _ask("SQLite file", sqlite_path or "clinestra.db")
        packs = _ask("Packs", packs or DEFAULT_PACKS)
        host = _ask("Host", host or "127.0.0.1")
        port = int(_ask("Port", str(port or 8000)))
        if not cors:
            answer = input("Browser origins allowed to call the API, comma-separated (optional): ").strip()
            cors = [c.strip() for c in answer.split(",") if c.strip()]
        site = _ask("Site id", site or "main")
        admin = _ask("First admin id", admin or "admin")
    mode, database, sqlite_path = mode or "pilot", database or "sqlite", sqlite_path or "clinestra.db"
    packs, host, port, site, admin = packs or DEFAULT_PACKS, host or "127.0.0.1", port or 8000, site or "main", admin or "admin"
    if database in SERVERS:
        name, kind, example = SERVERS[database]
        if not url:
            raise Stop(f"{name} needs --database-url {example}", EXIT_USAGE)
        if _db_kind(url) != kind or not urlsplit(url).hostname:
            raise Stop(f"Not a {name} URL: {redact_url(url)}", EXIT_USAGE)
    elif not url:
        url = f"sqlite:///{Path(sqlite_path).as_posix()}"
    env_file, keys_file = root / args.env_name, root / args.keys_name
    existing = [str(p) for p in (env_file, keys_file) if p.exists()]
    if existing and not args.force:
        raise Stop(f"Already exists: {', '.join(existing)}. Pass --force to replace it; existing API keys stop working.")
    root.mkdir(parents=True, exist_ok=True)
    pepper, raw = secrets.token_urlsafe(32), _new_key()
    master = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    values = [("CLINESTRA_MODE", mode), ("CLINESTRA_DATABASE_URL", url), ("CLINESTRA_PACKS", packs),
              ("CLINESTRA_HOST", host), ("CLINESTRA_PORT", str(port)), ("CLINESTRA_API_KEYS", args.keys_name),
              ("CLINESTRA_KEY_PEPPER", pepper), ("CLINESTRA_MASTER_KEY", master)]
    if cors:
        values.append(("CLINESTRA_CORS_ORIGINS", ",".join(cors)))
    body = "# Created by clinestra-platform init. Keep this file secret and out of version control.\n"
    body += "".join(f"{k}={_env_value(v)}\n" for k, v in values)
    entry = _key_entry(raw, {"id": admin, "site": site, "role": "admin"}, pepper)
    _write_private(env_file, body)
    _write_private(keys_file, json.dumps({"format": HASHED_FORMAT, "keys": [entry]}, indent=2) + "\n")
    ignored = _update_gitignore(root, [args.env_name, args.keys_name] +
                                ([Path(sqlite_path).name] if _sqlite_path(url) else []))
    print(f"Wrote {env_file} and {keys_file}.")
    if ignored:
        print("Added them to .gitignore.")
    print(f"\nFirst admin key for {admin}. It is shown once, so store it now:\n\n  {raw}\n")
    print("Next:\n  clinestra-platform doctor\n  clinestra-platform db migrate\n  clinestra-platform serve")
    if database in SERVERS:
        print(f'\n{SERVERS[database][0]} also needs its driver: pip install -e ".[{database}]"')
    print("\nBack up CLINESTRA_MASTER_KEY: encrypted provider keys cannot be recovered without it.")


def _update_gitignore(root: Path, names) -> bool:
    here = root.resolve()
    if not any((p / ".git").exists() for p in (here, *here.parents)):
        return False
    path = root / ".gitignore"
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    missing = [n for n in names if n not in current.splitlines()]
    if missing:
        prefix = current + ("" if not current or current.endswith("\n") else "\n")
        path.write_text(prefix + "".join(n + "\n" for n in missing), encoding="utf-8")
    return True


def _env_show(args):
    path = _env_path(args)
    if not path.is_file():
        raise Stop(f"No env file at {path}. Create one with: clinestra-platform init", EXIT_USAGE)
    shown = {k: _shown(k, v) for k, v in _read_env(path).items()}
    if args.json:
        _dump(shown)
    else:
        for k, v in shown.items():
            print(f"{k}={v}")


def _env_check(args):
    path = _env_path(args)
    if not path.is_file():
        raise Stop(f"No env file at {path}. Create one with: clinestra-platform init", EXIT_USAGE)
    env = _read_env(path)
    problems, warnings = [], []
    if env.get("CLINESTRA_MODE", "pilot") not in ("pilot", "production"):
        problems.append("CLINESTRA_MODE must be pilot or production")
    if "CLINESTRA_PORT" in env and not (env["CLINESTRA_PORT"].isdigit() and 0 < int(env["CLINESTRA_PORT"]) < 65536):
        problems.append("CLINESTRA_PORT must be a port number")
    url = env.get("CLINESTRA_DATABASE_URL") or env.get("DATABASE_URL")
    if url and not _valid_db_url(url):
        problems.append(f"Database URL is not valid: {redact_url(url)}")
    if not url and not env.get("CLINESTRA_DB"):
        warnings.append("No database is set, so data is kept in SQLite: clinestra.db")
    if "CLINESTRA_MASTER_KEY" in env and not _valid_master_key(env["CLINESTRA_MASTER_KEY"]):
        problems.append("CLINESTRA_MASTER_KEY must be a Fernet key (32 url-safe base64 bytes)")
    if "CLINESTRA_KEY_PEPPER" in env and len(env["CLINESTRA_KEY_PEPPER"]) < 16:
        problems.append("CLINESTRA_KEY_PEPPER must be at least 16 characters")
    keys = env.get("CLINESTRA_API_KEYS")
    if keys and not (path.parent / keys).is_file() and not Path(keys).is_file():
        problems.append(f"CLINESTRA_API_KEYS points to a missing file: {keys}")
    if env.get("CLINESTRA_MODE") == "production":
        for name in ("CLINESTRA_KEY_PEPPER", "CLINESTRA_MASTER_KEY", "CLINESTRA_API_KEYS"):
            if not env.get(name):
                problems.append(f"Production needs {name}")
        if env.get("CLINESTRA_DEV_AUTH"):
            problems.append("Remove CLINESTRA_DEV_AUTH in production")
    for name in env:
        if name.startswith("CLINESTRA_") and name not in KNOWN:
            warnings.append(f"Unknown setting {name}; check the spelling")
    if args.json:
        _dump({"ok": not problems, "file": str(path), "problems": problems, "warnings": warnings})
    else:
        print(f"{path}: {len(problems)} problems, {len(warnings)} warnings")
        for p in problems:
            print(f"  error: {p}")
        for w in warnings:
            print(f"  warning: {w}")
    return EXIT_OK if not problems else EXIT_FAIL


def _config(args):
    path = _env_path(args)
    if getattr(args, "env_file", None) and not path.is_file():
        raise Stop(f"No env file at {path}", EXIT_USAGE)
    from_file = _read_env(path) if path.is_file() else {}
    rows = []
    for name, default, description in SETTINGS:
        if name in os.environ:
            value, source = os.environ[name], "environment"
        elif name in from_file:
            value, source = from_file[name], str(path)
        elif default is not None and not (name == "CLINESTRA_DATABASE_URL" and any(
                n in os.environ or n in from_file for n in DB_VARS)):
            value, source = default, "default"
        else:
            continue
        rows.append({"name": name, "value": _shown(name, value), "source": source, "description": description})
    if args.json:
        _dump(rows)
    else:
        for r in rows:
            print(f"{r['name']:34} {str(r['value']):44} {r['source']}")


def _keys_import(args):
    _load(args)
    with open(args.file, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and data.get("format") == HASHED_FORMAT:
        sys.exit("That file is already hashed.")
    pepper = os.environ.get("CLINESTRA_KEY_PEPPER") or DEV_PEPPER
    entries = [_key_entry(raw, actor, pepper) for raw, actor in data.items()]
    for e in entries:
        e["created_at"] = None
    short = [raw for raw in data if len(raw) < 32]
    _write_private(Path(args.out), json.dumps({"format": HASHED_FORMAT, "keys": entries}, indent=2))
    print(f"Wrote {len(entries)} hashed keys to {args.out}.")
    print("Set CLINESTRA_KEY_PEPPER to the pepper used for this import, then delete the plaintext file.")
    if short:
        print(f"Warning: {len(short)} keys are shorter than 32 characters. Rotate them.")


def _keys_generate(_args):
    print(_new_key())


def _keys_create(args):
    from clinestra.base import ROLES
    _load(args)
    if args.role not in ROLES:
        raise Stop(f"Unknown role '{args.role}'. Roles: {', '.join(ROLES)}", EXIT_USAGE)
    path = _keys_path(args)
    data = _read_keys(path) if path.exists() else {"format": HASHED_FORMAT, "keys": []}
    expires = _expiry(args.expires)
    raw = _new_key()
    entry = _key_entry(raw, {"id": args.id, "site": args.site, "role": args.role}, _pepper(), expires)
    data["keys"].append(entry)
    _write_private(path, json.dumps(data, indent=2) + "\n")
    print(f"Created {entry['key_id']} for {args.id} ({args.role}, {args.site}). It is shown once:\n\n  {raw}\n")


def _keys_list(args):
    _load(args)
    path = _keys_path(args)
    if not path.is_file():
        raise Stop(f"No keys file at {path}. Create one with: clinestra-platform init", EXIT_USAGE)
    rows = [{"key_id": e["key_id"], "prefix": e.get("prefix"), **{k: e["actor"].get(k) for k in ("id", "site", "role")},
             "created_at": e.get("created_at"), "expires_at": e.get("expires_at"), "revoked": bool(e.get("revoked"))}
            for e in _read_keys(path)["keys"]]
    if args.json:
        _dump(rows)
        return
    for r in rows:
        state = "revoked" if r["revoked"] else "active"
        print(f"{r['key_id']:22} {r['prefix']:8} {r['id']:18} {r['role']:12} {r['site']:12} {state}")


def _keys_revoke(args):
    _load(args)
    path = _keys_path(args)
    if not path.is_file():
        raise Stop(f"No keys file at {path}", EXIT_USAGE)
    data = _read_keys(path)
    entry = next((e for e in data["keys"] if e["key_id"] == args.key_id), None)
    if not entry:
        raise Stop(f"No key with id {args.key_id}. See: clinestra-platform keys list")
    entry["revoked"] = True
    _write_private(path, json.dumps(data, indent=2) + "\n")
    print(f"Revoked {args.key_id}.")


def _doctor(args):
    _load(args)
    checks = []

    def add(name, ok, detail="", warn=False, fix=""):
        checks.append({"check": name, "status": "ok" if ok else ("warn" if warn else "fail"),
                       "detail": detail, "fix": "" if ok else fix})

    prod = args.production or os.environ.get("CLINESTRA_MODE") == "production"
    env = os.environ.get
    add("python", sys.version_info >= (3, 10), platform.python_version(), fix="Install Python 3.10 or later")
    for mod, extra in (("fastapi", "-e ."), ("uvicorn", "-e ."), ("clinestra_agents", "-e ../clinestra-agents")):
        found = importlib.util.find_spec(mod) is not None
        add(f"module {mod}", found, "" if found else "not installed", warn=True, fix=f'pip install {extra}')
    add("admin separation of duties", env("CLINESTRA_ADMIN_ALL_ROLES", "0") not in ("1", "true", "on"),
        "CLINESTRA_ADMIN_ALL_ROLES is on", warn=not prod, fix="Remove CLINESTRA_ADMIN_ALL_ROLES")
    add("development auth off", not env("CLINESTRA_DEV_AUTH"), "CLINESTRA_DEV_AUTH is set", warn=not prod,
        fix="Remove CLINESTRA_DEV_AUTH")
    if prod:
        add("master key", bool(env("CLINESTRA_MASTER_KEY")), "not set", fix="clinestra-platform init, or set CLINESTRA_MASTER_KEY from a secrets manager")
        add("production mode", env("CLINESTRA_MODE") == "production", "not set", fix="Set CLINESTRA_MODE=production in .env")
        add("key pepper", bool(env("CLINESTRA_KEY_PEPPER")), "not set", fix="clinestra-platform init, or set CLINESTRA_KEY_PEPPER")
    db_url = None
    if args.db and _sqlite_path(_as_url(args.db)):
        db_path = _sqlite_path(_as_url(args.db))
        try:
            if not Path(db_path).is_file():
                raise OSError("file not found")
            con = sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)
            res = con.execute("PRAGMA quick_check").fetchone()[0]
            con.close()
            add("database", res == "ok", res, fix="Restore the database from a backup")
        except (OSError, sqlite3.Error) as exc:
            add("database", False, str(exc), fix="Check the --db path")
    else:
        db_url = _as_url(args.db) if args.db else _doctor_url()
        if db_url and not (prod and not args.db and not any(map(env, DB_VARS))):
            try:
                _require_existing_sqlite(db_url)
                _open_store(db_url).ping()
                add("database", True, redact_url(db_url))
            except Exception as exc:
                add("database", False, redact_url(exc), fix="clinestra-platform db migrate, and check CLINESTRA_DATABASE_URL")
            if prod and _sqlite_path(db_url):
                add("production database", False, "SQLite", warn=True, fix="Use Postgres or MySQL: set CLINESTRA_DATABASE_URL")
        else:
            add("database", False, "none set", warn=not prod, fix="clinestra-platform init, or set CLINESTRA_DATABASE_URL")
    keys = args.keys or env("CLINESTRA_API_KEYS")
    if keys:
        try:
            data = json.loads(Path(keys).read_text(encoding="utf-8"))
            hashed = isinstance(data, dict) and "format" in data and "keys" in data
            add("API keys hashed", hashed, "plaintext", warn=not prod, fix=f"clinestra-platform keys import --file {keys} --out keys.hashed.json")
        except (OSError, ValueError) as exc:
            add("API keys", False, str(exc), fix="clinestra-platform init, or fix CLINESTRA_API_KEYS")
    elif prod:
        add("API keys", False, "no keys file", fix="clinestra-platform init, or set CLINESTRA_API_KEYS")
    packs = args.packs or env("CLINESTRA_PACKS") or DEFAULT_PACKS
    if packs:
        from clinestra.packs_loader import load_pack
        for name in filter(None, packs.split(",")):
            try:
                add(f"pack {name}", True, load_pack(name).version)
            except Exception as exc:
                add(f"pack {name}", False, str(exc), fix="clinestra-platform packs")
    failed = sum(c["status"] == "fail" for c in checks)
    if args.json:
        _dump({"version": __version__, "ok": not failed, "checks": checks})
    else:
        print(f"Clinestra {__version__}")
        for c in checks:
            shown = "" if c["status"] == "ok" and c["check"].startswith(("module", "admin", "development", "API keys hashed")) else c["detail"]
            print(f"  [{c['status']:4}] {c['check']}" + (f": {shown}" if shown else ""))
            if c["fix"]:
                print(f"         fix: {c['fix']}")
        print("Problems found." if failed else "No blocking problems.")
    return EXIT_FAIL if failed else EXIT_OK


def _doctor_url():
    try:
        return _db_url()
    except ImportError:
        return None


def _commands(sub, cmd, env_p, json_p):
    p = cmd(sub, "init", "Create .env, a hashed keys file and the first admin key", _init, examples=(
        "clinestra-platform init",
        "clinestra-platform init --yes --database sqlite",
        "clinestra-platform init --yes --database-url postgresql://user:pass@db:5432/clinestra --mode production"))
    p.add_argument("--dir", default=".", help="Project folder (default: current folder)")
    p.add_argument("--yes", action="store_true", help="Ask nothing; use options and defaults")
    p.add_argument("--force", action="store_true", help="Replace existing files; existing API keys stop working")
    p.add_argument("--mode", choices=("pilot", "production"))
    p.add_argument("--database", choices=("sqlite", *SERVERS))
    p.add_argument("--database-url", metavar="URL", help="Connection URL of your database")
    p.add_argument("--sqlite-path", metavar="PATH", help="SQLite file (default: clinestra.db)")
    p.add_argument("--packs", help="Comma-separated packs (default: core and the starter evidence packs)")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--cors-origin", action="append", default=[], metavar="URL", help="Allowed browser origin (repeatable)")
    p.add_argument("--site", help="Site id of the first admin (default: main)")
    p.add_argument("--admin-id", help="Id of the first admin (default: admin)")
    p.add_argument("--env-name", default=".env", help=argparse.SUPPRESS)
    p.add_argument("--keys-name", default="keys.json", help=argparse.SUPPRESS)

    p = cmd(sub, "serve", "Run the Clinical API server; reads .env", _serve, [env_p], (
        "clinestra-platform serve", "clinestra-platform serve --dev --db care.db", "clinestra-platform serve --env-file prod.env --port 9000"))
    p.add_argument("--host", help="Address to bind (default: CLINESTRA_HOST or 127.0.0.1)")
    p.add_argument("--port", type=int, help="Port (default: CLINESTRA_PORT or 8000)")
    p.add_argument("--db", help="SQLite file to persist to")
    p.add_argument("--database-url", metavar="URL", help="Database URL; overrides .env")
    p.add_argument("--packs", help="Comma-separated packs: names or folder paths (default: core and the starter evidence packs)")
    p.add_argument("--keys", help="JSON file of API keys")
    p.add_argument("--dev", action="store_true", help="Trust X-Actor-* headers (local development only)")
    p.add_argument("--reload", action="store_true", help="Restart when library code changes (development)")
    p.add_argument("--mode", choices=("pilot", "production"), help="pilot allows unapproved content; production does not")
    p.add_argument("--allow-unreviewed-packs", action="store_true", help="Health reports unreviewed_content; pack load stays allowed")
    p.add_argument("--cors-origin", action="append", default=[], metavar="URL",
                   help="Browser origin allowed to call the API, e.g. http://localhost:5173 (repeatable)")

    p = cmd(sub, "doctor", "Check the install and deployment, with fixes (read-only); reads .env", _doctor, [env_p, json_p],
            ("clinestra-platform doctor", "clinestra-platform doctor --production"))
    p.add_argument("--production", action="store_true", help="Treat unsafe settings as failures")
    p.add_argument("--db", help="SQLite file to check instead of the configured database")
    p.add_argument("--keys", help="API keys file to check")
    p.add_argument("--packs", help="Comma-separated packs to load")

    cmd(sub, "config", "Show effective settings and where each came from (secrets hidden)", _config, [env_p, json_p],
        ("clinestra-platform config", "clinestra-platform config --json"))

    env = cmd(sub, "env", "Inspect the .env file (secrets hidden)")
    group = env.add_subparsers(dest="env_cmd", required=True, metavar="action")
    cmd(group, "show", "Print the .env file with secrets and passwords hidden", _env_show, [env_p, json_p], ("clinestra-platform env show",))
    cmd(group, "check", "Validate the .env file; exit 1 on problems", _env_check, [env_p, json_p],
        ("clinestra-platform env check", "clinestra-platform env check --env-file prod.env"))

    keys = cmd(sub, "keys", "Create, list, revoke, hash or generate API keys")
    group = keys.add_subparsers(dest="keys_cmd", required=True, metavar="action")
    file_help = "Keys file (default: CLINESTRA_API_KEYS)"
    p = cmd(group, "create", "Add a key for one person or service (shown once)", _keys_create, [env_p],
            ("clinestra-platform keys create --id dr_rao --site clinic_1 --role clinician", "clinestra-platform keys create --id lab --site clinic_1 --role system --expires 90d"))
    p.add_argument("--id", required=True, help="Actor id")
    p.add_argument("--site", required=True)
    p.add_argument("--role", required=True, help="clinician, nurse, chw, coordinator, admin, clinical_lead, patient or system")
    p.add_argument("--expires", help="When the key stops working: 90d or an ISO date")
    p.add_argument("--file", help=file_help)
    p = cmd(group, "list", "List keys without their secrets", _keys_list, [env_p, json_p], ("clinestra-platform keys list",))
    p.add_argument("--file", help=file_help)
    p = cmd(group, "revoke", "Revoke a key by id", _keys_revoke, [env_p], ("clinestra-platform keys revoke key_0123456789abcdef",))
    p.add_argument("key_id")
    p.add_argument("--file", help=file_help)
    p = cmd(group, "import", "Hash a plaintext keys file. Does not delete the source.", _keys_import, [env_p])
    p.add_argument("--file", required=True)
    p.add_argument("--out", required=True)
    cmd(group, "generate", "Print one new random key without storing it (shown once)", _keys_generate)


def main(argv=None):
    sdk.DEFAULT_DB_URL = DEFAULT_DB
    parser = sdk.build_parser("clinestra-platform", __version__, extend=_commands, start="""  clinestra-platform init                          create .env, keys and a first admin key
  clinestra-platform doctor                        check the setup
  clinestra-platform db migrate                    prepare the database
  clinestra-platform serve                         run the API
""")
    return sdk.main(argv, parser, reads_env_itself=(_init, _config, _env_show, _env_check))


if __name__ == "__main__":
    raise SystemExit(main())

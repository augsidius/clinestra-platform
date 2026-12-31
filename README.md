# clinestra-platform

**A working care platform on the [clinestra](https://github.com/augsidius/clinestra) SDK.** Fork this repository and make it yours. It is not published to PyPI.

> **Status: alpha.** Clinestra is decision support: a clinician keeps the judgement. Review all clinical content before using it with patients.

## What is in it

| Part | What it does |
|---|---|
| Clinical API | REST routes for every concept, generated from the SDK, with the same rules |
| Database | SQLite out of the box. Set `CLINESTRA_DATABASE_URL` in `.env` for Postgres, MySQL or MariaDB. |
| Clinical evidence | Starter packs for hypertension, type 2 diabetes, chronic kidney disease, heart failure and depression |
| Sign-in | Accounts, API keys, or your own identity provider |
| Patient portal | Sign-in by one-time code, sessions and site settings |
| Consent forms | Templates, signing links and export |
| Clinical notes | Canvas pages, dictation and document export. Dictation needs the agents and an OpenAI key. |
| Command line | `init`, `serve`, `doctor`, `keys`, and everything the `clinestra` command does |

## Run it

```bash
git clone https://github.com/augsidius/clinestra-platform
cd clinestra-platform
pip install -e .
clinestra-platform serve --dev --db care.db
```

Open <http://127.0.0.1:8000/docs>. `--dev` trusts identity headers, so it only runs on localhost.

For a real setup:

```bash
clinestra-platform init --yes --database sqlite --site clinic_1
clinestra-platform db migrate
clinestra-platform doctor
clinestra-platform serve
```

## Add AI agents

The platform works without AI. To add the agents, install [clinestra-agents](https://github.com/augsidius/clinestra-agents) in the same environment:

```bash
pip install -e ".[agents]"           # or, for your own fork: pip install -e ../clinestra-agents
```

Restart the server and the AI routes appear. `CLINESTRA_AI=0` turns them off.

## Build your own app

Six [examples](docs/examples.md) each give a screen, a Python script, the routes and a prompt for a coding agent.

## Docs

| Doc | Covers |
|---|---|
| [quickstart.md](docs/quickstart.md) | Install to first API call |
| [setup.md](docs/setup.md), [configuration.md](docs/configuration.md), [deployment.md](docs/deployment.md) | Databases, settings and production |
| [accounts.md](docs/accounts.md), [portal.md](docs/portal.md) | Staff sign-in, and the patient portal |
| [consent_forms.md](docs/consent_forms.md), [clinical_notes.md](docs/clinical_notes.md) | Signed forms, notes and dictation |
| [evidence.md](docs/evidence.md) | The starter evidence packs, and adding your own |
| [guides.md](docs/guides.md), [flows.md](docs/flows.md) | One task at a time, and complete scenarios |
| [api_basics.md](docs/api_basics.md), [api.md](docs/api.md) | The route pattern and the full list |
| [cli.md](docs/cli.md) | Every command |

## Licence

AGPL-3.0-or-later. See [LICENSE](LICENSE) and [LICENSE-NOTICE.md](LICENSE-NOTICE.md). The clinestra SDK it builds on is Apache-2.0.

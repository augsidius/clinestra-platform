# Changelog

## 0.1.0

First release as its own repository. The code comes from `clinestra` 0.3 (`clinestra.server` and `clinestra.emr`).

- Every route from `clinestra` 0.3 is still there when clinestra-agents is installed.
- `clinestra serve` is now `clinestra-platform serve`, and the same for `init`, `doctor`, `config`, `env` and `keys`.
- `from clinestra.server import create_app` is now `from clinestra_platform import create_app`.
- The AI agents are optional. `CLINESTRA_AI=0` turns off only the agents: accounts, administration and the patient portal stay on.
- An existing `.env`, keys file and database work without changes.
- Runs on SQLite by default. Postgres, MySQL and MariaDB are set in `.env`. With no database set, data was held in memory; it now goes to `clinestra.db`.
- Five starter evidence packs load by default. An existing `.env` with `CLINESTRA_PACKS=core` keeps only `core`.
- Dictation uses a short built-in prompt. Set your own with `CLINESTRA_DICTATION_PROMPT_FILE`.

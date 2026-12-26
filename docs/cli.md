# CLI

Run `clinestra-platform <command> --help` for every option. Commands that read data accept `--json`.

Exit codes are `0` for success, `1` when a check or action failed, and `2` for a usage error or missing configuration.

The command includes everything the SDK's `clinestra` command does.

## Typical setup

```bash
clinestra-platform init --yes --database sqlite --site clinic_1
clinestra-platform doctor
clinestra-platform db migrate
clinestra-platform serve
```

## Project

| Command | Does |
|---|---|
| `clinestra-platform init` | Creates `.env`, a hashed keys file and the first admin key |
| `clinestra-platform doctor` | Checks the install and suggests fixes. Changes nothing. |
| `clinestra-platform doctor --production` | Treats unsafe settings as failures |
| `clinestra-platform config` | Shows each setting and where it came from |
| `clinestra-platform env show` | Prints `.env` with secrets hidden |
| `clinestra-platform env check` | Validates `.env` |
| `clinestra-platform demo` | Walks one patient through the system |
| `clinestra-platform version` | Prints the version |

Useful `init` options are `--dir`, `--force`, `--mode`, `--database`, `--database-url`, `--packs`, `--host`, `--port`, `--cors-origin`, `--site` and `--admin-id`. `--force` replaces existing files, and existing API keys stop working.

## Server

```bash
clinestra-platform serve
clinestra-platform serve --env-file prod.env --port 9000
clinestra-platform serve --packs core,./my_pack
```

| Option | Does |
|---|---|
| `--env-file` | Reads another env file |
| `--host`, `--port` | Sets the address |
| `--db`, `--database-url` | Sets the database |
| `--packs` | Sets packs, as built-in names or folders |
| `--keys` | Sets the API keys file |
| `--mode` | `pilot` or `production` |
| `--cors-origin` | Allows a browser origin. Repeatable. |
| `--allow-unreviewed-packs` | Allows unreviewed content, and reports it on health |
| `--reload` | Restarts on code changes |
| `--dev` | Trusts `X-Actor-*` headers. Local development only. |

## Database

These work on SQLite, Postgres and MySQL.

| Command | Does |
|---|---|
| `clinestra-platform db url` | Prints the URL with the password hidden |
| `clinestra-platform db check` | Tests the connection |
| `clinestra-platform db migrate` | Creates or updates tables. Safe to run again. |
| `clinestra-platform db info` | Shows the database type and record counts |
| `clinestra-platform db copy --from SOURCE --to TARGET` | Copies everything into an empty database and verifies it |

## Keys

```bash
clinestra-platform keys create --id dr_rao --site clinic_1 --role clinician --expires 90d
```

| Command | Does |
|---|---|
| `clinestra-platform keys create` | Adds a key and shows it once |
| `clinestra-platform keys list` | Lists keys without secrets |
| `clinestra-platform keys revoke KEY_ID` | Revokes a key |
| `clinestra-platform keys import --file IN --out OUT` | Hashes a plaintext keys file |
| `clinestra-platform keys generate` | Prints a random key without storing it |

## Packs

| Command | Does |
|---|---|
| `clinestra-platform packs` | Lists built-in and project packs |
| `clinestra-platform pack info PACK` | Shows what a pack contains |
| `clinestra-platform pack new ID` | Creates a starter pack |
| `clinestra-platform pack validate PACK` | Checks a pack, and exits `1` on errors |
| `clinestra-platform pack install PATH` | Validates and copies a pack to `packs/`. Add `--enable` to turn it on. For a built-in pack, pass its name. |
| `clinestra-platform pack review-sheet PACK --out FILE` | Writes a CSV for clinical review |

## Reference and audit

| Command | Does |
|---|---|
| `clinestra-platform concepts` | Lists resources and states. Add a name to see its fields. |
| `clinestra-platform schema KIND` | Prints the config schema of a definition kind |
| `clinestra-platform audit verify --site SITE` | Verifies timelines and the records they describe, and exits `1` if any was altered. Add `--patient ID` for one patient. |

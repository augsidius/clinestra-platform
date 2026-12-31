# Setup

## Choose an install

| Command | Adds |
|---|---|
| `pip install -e .` | The platform: API, sign-in, portal, consent forms and notes |
| `pip install -e ".[postgres]"` | Adds the Postgres driver, `psycopg` |
| `pip install -e ".[mysql]"` | Adds the MySQL and MariaDB driver, `PyMySQL` |
| `pip install -e ".[agents]"` | Adds the AI agents from clinestra-agents |

SQLite needs no driver.

## Create a project

Run the wizard in an empty folder:

```bash
clinestra-platform init
```

Or answer everything with flags, for scripts:

```bash
clinestra-platform init --yes --database sqlite --site clinic_1
```

`init` creates two files:

| File | Contents |
|---|---|
| `.env` | Mode, database, packs, host, port, and generated `CLINESTRA_MASTER_KEY` and `CLINESTRA_KEY_PEPPER` |
| `keys.json` | Hashed API keys, including the first admin key |

The first admin key is printed once. `init` refuses to replace existing files unless you pass `--force`, and `--force` stops existing API keys from working.

Keep `.env` and `keys.json` out of version control. Back up `CLINESTRA_MASTER_KEY`: encrypted provider keys can't be recovered without it.

## Choose a database

| Database | Use it for | Setting |
|---|---|---|
| SQLite | One server, local work, small sites | `CLINESTRA_DATABASE_URL=sqlite:///clinestra.db` |
| Postgres | Production and several server processes | `CLINESTRA_DATABASE_URL=postgresql://...` |
| MySQL 8 or MariaDB 10.6+ | Production and several server processes | `CLINESTRA_DATABASE_URL=mysql://...` |

If none is configured, data goes to SQLite in `clinestra.db` in the current folder. To switch, change `CLINESTRA_DATABASE_URL` in `.env` and restart. [`.env.example`](../.env.example) has a line for each.

### Use your own Postgres

1. Install the driver:

   ```bash
   pip install -e ".[postgres]"
   ```

2. Create an empty database and a user who can create tables in it.

3. Add its connection string to `.env`:

   ```bash
   CLINESTRA_DATABASE_URL=postgresql://clinestra:YOUR_PASSWORD@db.example.org:5432/clinestra
   ```

   Or set it when you create the project:

   ```bash
   clinestra-platform init --yes --database-url postgresql://clinestra:YOUR_PASSWORD@db.example.org:5432/clinestra
   ```

4. Check the connection and create the tables:

   ```bash
   clinestra-platform db check
   clinestra-platform db migrate
   clinestra-platform db info
   ```

5. Start the server:

   ```bash
   clinestra-platform serve
   ```

Clinestra uses the first of these that is set: `CLINESTRA_DATABASE_URL`, `DATABASE_URL`, `CLINESTRA_DB`. Variables already set in the real environment win over `.env`. Passwords are hidden in command output and error messages.

### Use your own MySQL or MariaDB

The steps are the same as for Postgres, with these two differences:

```bash
pip install -e ".[mysql]"
```

```bash
CLINESTRA_DATABASE_URL=mysql://clinestra:YOUR_PASSWORD@db.example.org:3306/clinestra
```

- The user needs the `CREATE`, `SELECT`, `INSERT`, `UPDATE` and `DELETE` privileges on the database.
- Percent-encode special characters in the password: `@` is `%40`, `/` is `%2F`.
- Add `?ssl=true` for a verified TLS connection, or `?ssl_ca=/path/ca.pem` to use your provider's certificate authority.
- Writes use MySQL's named locks, which one server holds. Send every write to the same primary; clusters that write to several nodes aren't supported.
- Large documents need a high enough `max_allowed_packet`. MySQL 8 allows 64 MB by default, MariaDB 16 MB.

**Postgres notes**

- Postgres can't store the NUL character in text, so a record containing one is refused with a clear error.
- To move existing SQLite data, run `clinestra-platform db copy --from care.db --to postgresql://...`. The target must be empty.
- Set `CLINESTRA_MASTER_KEY` with Postgres or MySQL. Without it, outside production, a key file is created in the current folder. `clinestra-platform init` sets it for you.

## Check the setup

```bash
clinestra-platform doctor
clinestra-platform doctor --production
clinestra-platform config
```

`doctor` reports problems and how to fix each. `--production` treats unsafe settings as failures. `config` shows each effective setting and where it came from, with secrets hidden.

## Add people and services

People can sign in with a username and password: see [Sign-in and accounts](accounts.md). Services and agents use API keys:

```bash
clinestra-platform keys create --id dr_rao --site clinic_1 --role clinician
clinestra-platform keys list
clinestra-platform keys revoke key_0123456789abcdef
```

Restart the server after changing keys, because it reads the file when it starts.

## Clinical evidence

Five starter evidence packs load by default: `evidence_hypertension`, `evidence_type_2_diabetes`, `evidence_chronic_kidney_disease`, `evidence_heart_failure` and `evidence_depression`. Each lists a few well-known trials and reviews with the main finding, its limits and a PubMed link. They answer the `fetch_evidence` tool, which the agents use too:

```bash
curl -X POST http://127.0.0.1:8000/v1/tools/call -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"name": "fetch_evidence", "args": {"query": "SGLT2 inhibitor in kidney disease"}, "scope": "general"}'
```

They are a starting point, not a guideline or a full review, and are marked `draft` until your clinicians review them. See [Evidence packs](evidence.md).

## Add content

```bash
clinestra-platform pack new htn
clinestra-platform pack validate htn
clinestra-platform pack install ./htn --enable
```

See [Packs](https://github.com/augsidius/clinestra/blob/main/docs/packs.md).

## Next

- [Configuration](configuration.md): every setting
- [Sign-in and accounts](accounts.md): set the first password
- [Deployment](deployment.md): production

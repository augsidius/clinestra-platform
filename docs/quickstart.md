# Quickstart

This guide covers installation through the first API call. It requires Python 3.10 or later.

## 1. Install

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
git clone https://github.com/augsidius/clinestra-platform
cd clinestra-platform
pip install -e .
```

Try the guided tour:

```bash
clinestra-platform demo
```

## 2. Set up a project

```bash
clinestra-platform init --yes --database sqlite --site clinic_1
clinestra-platform db migrate
```

This writes `.env` and `keys.json`, and prints the first admin key once. Save that key.

To use your own Postgres or MySQL database, see [Setup](setup.md).

## 3. Start the server

```bash
clinestra-platform serve
```

The interactive API reference is at <http://127.0.0.1:8000/docs>.

## 4. Make your first call

In a second terminal, create a clinician key and use it:

```bash
clinestra-platform keys create --id dr_rao --site clinic_1 --role clinician

export AUTH="Authorization: Bearer <the key it printed>"
curl -s localhost:8000/v1/patients -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name": "Asha K", "country": "IN", "gender": "female", "age_years": 34}'
```

The response is the new patient record.

## Next

- [Sign-in and accounts](accounts.md): set the first admin password
- [Setup](setup.md): every setup option, including Postgres and MySQL
- [How-to guides](guides.md): one task at a time
- [Example flows](flows.md): complete scenarios
- [CLI](cli.md): every command
- [API conventions](api_basics.md): the pattern every route follows

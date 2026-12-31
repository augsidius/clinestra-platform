# Sign-in and accounts

Staff can sign in with a username and password. Programs, devices and agents use [API keys](cli.md#keys). Both identify one actor with one role and one site.

## Set the first password

A new server has one account, `admin`, with no password. Set it as soon as the server starts, before other people can reach it: until then, anyone who can reach the server can claim the account.

```bash
curl -s $API/auth/setup
# {"username": "admin", "password_unset": true}

curl -s $API/auth/password -H 'Content-Type: application/json' \
  -d '{"username": "admin", "new_password": "<your password>"}'
```

The response has a `token`. `CLINESTRA_BOOTSTRAP_USER` changes the username. Passwords need at least 8 characters.

## Sign in

```bash
curl -s $API/auth/login -H 'Content-Type: application/json' \
  -d '{"username": "admin", "password": "<your password>"}'
```

```json
{"must_change_password": false, "token": "st-...", "actor": {"id": "admin", "site": "clinic_1", "role": "admin", "actor_type": "human"}}
```

Send the token as `Authorization: Bearer st-...`. It lasts 7 days, or until `POST /v1/auth/logout`.

Repeated failures return `429` for a few minutes.

## Add people

An admin adds an account with a temporary password:

```bash
curl -s $API/admin/accounts -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"username": "dr_rao", "role": "clinician", "password": "<temporary password>"}'
```

At first sign-in, the response has `"must_change_password": true` and a `setup_token` valid for 15 minutes. Send it as the bearer token to `POST /v1/auth/password` with `new_password`. No other call works until the password is replaced.

## Routes

| Route | Does |
|---|---|
| `GET /v1/auth/setup` | Shows whether the first account still needs a password |
| `POST /v1/auth/login` | Signs in |
| `POST /v1/auth/password` | Sets a first or replacement password |
| `POST /v1/auth/logout` | Ends the session |
| `GET /v1/admin/accounts` | Lists the site's accounts |
| `POST /v1/admin/accounts` | Adds an account |
| `GET /v1/me` | Shows who the current token belongs to |

Patients don't have accounts. They sign in through the [patient portal](portal.md).

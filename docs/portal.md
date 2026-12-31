# Patient portal

The portal routes let patients sign in with a code sent to their phone, then use the same API as everyone else. The platform provides the routes. You build the app.

## Sign-in

| Step | Route | Result |
|---|---|---|
| 1. Ask for a code | `POST /v1/portal/otp/request` | A code goes to the phone, if it is registered |
| 2. Check the code | `POST /v1/portal/otp/verify` | A `ticket`, and the people who share that number |
| 3. Choose a person | `POST /v1/portal/session` | A session token |

```bash
curl -s $API/portal/otp/request -H 'Content-Type: application/json' -d '{"phone": "9800000001", "site": "clinic_1"}'
# {"sent": true, "phone": "919800000001", "expires_in": 300}

curl -s $API/portal/otp/verify -H 'Content-Type: application/json' -d '{"phone": "9800000001", "otp": "123456", "site": "clinic_1"}'
# {"ticket": "...", "profiles": [{"id": "pat_123", "name": "Asha K", ...}]}

curl -s $API/portal/session -H 'Content-Type: application/json' -d '{"ticket": "...", "patient_id": "pat_123", "site": "clinic_1"}'
# {"token": "pt-...", "patient_id": "pat_123", "represents": [], ...}
```

The phone number comes from the patient's `demographics.phone`. Known and unknown numbers get the same response, so the route doesn't reveal who is registered. In development the response also has the code, as `dev_otp`.

## What a patient can do

The token identifies a `patient` actor, limited to one person and the people they are guardian for. They can:

- read their own record;
- add journal entries and patient-reported assessments;
- grant and withdraw consent;
- take part in conversations.

A session lasts 12 hours. `POST /v1/portal/session` with a current token and another `patient_id` switches between people on the same number. `POST /v1/portal/logout` ends it.

## Send codes in production

Production refuses the development providers. Point the portal at your own SMS service:

```bash
curl -s -X PUT $API/admin/portal -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"otp_provider": "webhook", "otp_webhook_url": "https://sms.example.org/send"}'
```

The webhook receives `{"phone": "...", "otp": "...", "app": "..."}`. Use HTTPS, and keep the address private.

| Limit | Value |
|---|---|
| Code length and life | 6 digits, 5 minutes. Set `otp_length` and `otp_ttl_seconds` to change them |
| Wrong attempts | 5 for each code |
| New code | Once every 30 seconds for each number |
| Requests | 8 in 10 minutes for each address |

## Settings

`GET /v1/admin/portal` reads the settings and `PUT` changes any of them.

| Setting | Default | Purpose |
|---|---|---|
| `enabled` | `true` | Turns the portal on or off |
| `app_name`, `tagline`, `logo_url`, `primary_color` | | Branding for your app |
| `organization` | | Name, address and contact details shown before sign-in |
| `country_code` | `91` | Added to 10-digit numbers |
| `languages` | `["en"]` | Languages your app offers |
| `session_hours` | `12` | How long a session lasts |
| `show_programs`, `show_providers` | `true` | What the public page lists |
| `coach_agent_id` | `patient_coach` | The agent patients talk to, with clinestra-agents |

`GET /v1/portal/config` returns the public part, so an app can brand itself before sign-in.

## Voice interview

With clinestra-agents installed, a patient can describe a problem by voice. The transcript, a draft note and a review task go to the care team, and red flags make the task urgent. Nothing is final until a clinician reviews it.

| Route | Does |
|---|---|
| `POST /v1/portal/interview/session` | Starts an interview for a signed-in patient. Needs `ai` consent |
| `POST /v1/portal/site/{site_key}/interview/guest-session` | Starts one before sign-in, with no access to records |
| `POST /v1/portal/interview/finish` | Saves the transcript and findings |

It needs an OpenAI realtime key, set at `PUT /v1/admin/realtime`. The browser connects to OpenAI directly with a short-lived token, and the key stays on the server.

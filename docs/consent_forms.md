# Consent forms

Build a form, send it to a patient, collect every signature and store the signed copy. If the form covers a consent scope, signing it also grants that consent.

## Start from a template

The library has five templates.

| Template | Scope granted | Signed by |
|---|---|---|
| `general_treatment` | `treatment` | Patient, clinician |
| `general_treatment_hi` (Hindi) | `treatment` | Patient, clinician |
| `ai_in_care` | `ai` | Patient |
| `procedure` | `procedure` | Patient, clinician, witness |
| `data_sharing` | `data_sharing` | Patient |

Install one, review the wording, then publish it:

```bash
curl -s -X POST $API/consent-forms/library/ai_in_care/install -H "$AUTH"
# {"id": "def_123", "key": "consent_ai_in_care", "status": "draft", ...}

curl -s $API/definitions/def_123/transition -H "$AUTH" -H 'Content-Type: application/json' -d '{"to": "published"}'
```

Have the text checked against the law where you work before using it.

## Send it

```bash
curl -s $API/consent-forms/sessions -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"definition_key": "consent_ai_in_care", "patient_id": "pat_123"}'
# {"id": "cfs_123", "status": "open", "signers": ["patient"], "patient_link": "/sign/clinic_1~...", ...}
```

`patient_link` is a path in your own app. The last part is the token your signing page uses:

| Route | Does |
|---|---|
| `GET /v1/public/consent/{token}` | Gets the form. No sign-in |
| `POST /v1/public/consent/{token}/otp` | Sends a code to the patient's phone, if the template requires one |
| `POST /v1/public/consent/{token}/otp/verify` | Checks the code |
| `POST /v1/public/consent/{token}/sign` | Signs, with `values` and `signatures` |

A link works for 30 minutes unless the template sets `link_expiry_minutes`. Anyone with the link can open the form, so set `require_otp` when it is sent over an open channel.

## Clinicians and witnesses

They sign with their own key or account:

```bash
curl -s $API/consent-forms/sessions/cfs_123/sign -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"signer": "clinician", "signer_name": "Dr Rao", "values": {}, "signatures": {"clinician_signature": "data:image/png;base64,..."}}'
```

A signature is a PNG, JPEG or SVG image under 400 KB. The keys are in the session's `fields`.

## When everyone has signed

1. The form is rendered once and hashed with SHA-256.
2. It is stored as a `clinical_document`.
3. The template's `consent_scope` is recorded as a granted `consent`, unless the patient declined.

`GET /v1/consent-forms/sessions/{sid}/fhir` returns the result as a FHIR R4 `Consent`.

If the sender isn't a clinician and no clinician signs, the document stays a draft for a clinician to release.

## Write your own template

A template is a `clinical_document` definition with `doc_type: consent_form`. Its `body_template` is HTML, with variables and fields:

```html
<p>I, {{patient_name}}, agree to the procedure explained by {{clinician_name}}.</p>
<p><span data-field="radio" data-signer="patient" data-name="choice" data-label="My choice"
         data-options="I agree,I do not agree" data-required="true"></span></p>
<p><span data-field="signature" data-signer="patient" data-name="patient_signature"
         data-label="Patient signature" data-required="true"></span></p>
```

| Part | Values |
|---|---|
| `data-field` | `text`, `textarea`, `number`, `email`, `date`, `checkbox`, `radio`, `select`, `signature` |
| `data-signer` | `patient`, `clinician`, `witness` |

`GET /v1/consent-forms/variables` lists the variables. `POST /v1/consent-forms/preview-fields` shows how a template will be read.

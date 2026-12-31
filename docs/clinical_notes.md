# Clinical notes

A note is a `note_page` in the encounter's clinical record. There are two ways to work with it.

| Use | Routes | For |
|---|---|---|
| Structured blocks | `/v1/note-pages` | Most apps. You read and write named fields |
| Note canvas | `/v1/emr` | A section-based editor with dictation and live editing |

Both save to the same record, and both follow the same signing rules.

## Structured blocks

An encounter opens the note pages its definition lists. Fill the blocks, then finalize:

```bash
curl -s "$API/note-pages?patient_id=pat_123&status=drafted" -H "$AUTH"

curl -s -X PATCH $API/note-pages/page_123 -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"blocks": {"chief_complaint": "Headache", "bp_systolic": 150, "bp_diastolic": 96, "assessment_plan": "Start plan"}}'

curl -s $API/note-pages/page_123/transition -H "$AUTH" -H 'Content-Type: application/json' -d '{"to": "finalized"}'
```

Finalizing checks the required blocks, freezes the page and writes its coded blocks as observations. To correct a finalized page, [add an addendum](guides.md#correct-a-signed-note).

## Note canvas

| Route, under `/v1/emr` | Does |
|---|---|
| `GET /encounter_base/get_encounter_by_id` | Gets the encounter, the patient and a page's sections |
| `GET /clinical_notes/get_clinical_notes_templates/` | Lists the published case sheets |
| `POST /clinical_notes/add_page` | Adds a page, from a template or blank |
| `POST /clinical_notes/update_clinical_note_pages/` | Saves sections |
| `POST /clinical_notes/finalize_clinical_note/` | Finalizes the page |
| `POST /socket-ticket` | Gets a 10-minute ticket for the live-editing socket |

People who have the same page open over the socket see each other's changes. Every canvas template is a published [`note_page`](https://github.com/augsidius/clinestra/blob/main/docs/definitions.md#note_page) definition.

## Dictation

Dictation fills the page while the clinician talks. It needs [clinestra-agents](https://github.com/augsidius/clinestra-agents/blob/main/docs/running.md) and two settings:

- an OpenAI key at `PUT /v1/admin/realtime`, for transcription. Audio is sent to OpenAI.
- a model routed to the `case_sheet` feature, which places the text in the right sections. The transcript and the page's contents are sent to that model.

| Route, under `/v1/emr/clinical_notes` | Does |
|---|---|
| `POST /process_audio_in_fragments/` | Transcribes one piece of audio, up to 25 MB, and updates the page |
| `POST /voice_to_clinical_notes_sse/` | Finishes the recording and streams the last changes |

Dictated text stays a draft until the clinician finalizes the page. `CLINESTRA_DICTATION_PROMPT_FILE` replaces the built-in prompt.

Recordings in progress and open sockets are held in memory. With several server processes, route all traffic for one page to the same process.

"""Console navigation and feature switches an administrator can change."""

DEFAULT_NAV = [  # centred on patients: upcoming and recent patients sit under these in the sidebar
    {"id": "today", "label": "Today", "group": "Workspace", "roles": ["clinician", "nurse", "coordinator", "chw", "admin"], "enabled": True},
    {"id": "inbox", "label": "Inbox", "group": "Workspace", "roles": ["clinician", "nurse", "coordinator", "chw", "admin"], "enabled": True},
    {"id": "my_patients", "label": "My Patients", "group": "Workspace", "roles": ["clinician", "nurse", "coordinator", "chw", "admin"], "enabled": True},
    {"id": "agents", "label": "Agents", "group": "Configure", "roles": ["clinician", "coordinator", "admin"], "enabled": True},
    {"id": "library", "label": "Library", "group": "Configure", "roles": ["clinician", "coordinator", "admin"], "enabled": True},
    {"id": "consents", "label": "Consent forms", "group": "Configure", "roles": ["clinician", "coordinator", "admin"], "enabled": True},
]

DEFAULT_FEATURES = {
    "landing": "today",                # first screen after sign-in: Today, shaped by the person's role
    "ai_everywhere": True,             # AI buttons, synopsis cards and copilot on every screen
    "show_proposal_badges": True,
    "emr_dictation": True,
    "emr_autofill": True,
    "allow_ad_hoc_sections": True,     # clinicians may add sections not in the template
    "case_sheet_ui": "standard",       # "standard" (page editor) or "canvas" (free-form note canvas)
    "brand_name": "Clinestra",
    "brand_tagline": "AI Care Harness",
}

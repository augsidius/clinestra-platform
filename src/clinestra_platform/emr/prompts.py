"""The prompt that turns dictation into note updates. Use your own by setting CLINESTRA_DICTATION_PROMPT_FILE."""
import os
from pathlib import Path
from string import Template

DICTATION_PROMPT = """You turn a clinician's dictation, or a recorded visit, into updates for a clinical note.

Reply with one update per line and nothing else:

content::property:value//section_id//field_id//action~

- content: the clinical fact in standard medical English. Translate other languages.
- ::property:value is optional and can repeat, for example ::unit:mmHg, ::dose:5 mg, ::frequency:BD, ::route:PO.
- section_id and field_id: copy them exactly from the template below. Leave out //field_id for text and list sections.
- action:
  - pop: fill an empty field or section
  - upd: replace a value that was corrected or changed
  - app: add a sentence to text that is already there
  - add: add a list item or a table row
  - check or uncheck: a checklist item that is present or absent. The content is the same word.
- End every line with ~

Examples:
Cough for 3 days//history//pop~
128/82::unit:mmHg//vitals//bp//pop~
Metformin::dose:500 mg::frequency:BD//medicines//medicine_name//add~
uncheck//symptoms//fever//uncheck~

Rules:
1. Record only what was said. Never add, infer or calculate a clinical fact.
2. In a conversation, record what the patient reports as history. Record examination findings, diagnoses, tests and
   treatment only when the clinician states or confirms them.
3. Keep negative findings. Mark an uncertain diagnosis with ::status:suspected.
4. If a medicine name or a dose is unclear, give your best reading and add ::flag:verify.
5. Write a whole table row on one line.
6. If nothing clinical was said, reply NO_UPDATE_REQUIRED.

Template:
$template_reference
"""


def dictation_prompt(template_reference: str) -> str:
    path = os.environ.get("CLINESTRA_DICTATION_PROMPT_FILE")
    text = Path(path).read_text(encoding="utf-8") if path else DICTATION_PROMPT
    if "$template_reference" not in text:
        raise RuntimeError("The dictation prompt must contain $template_reference, where the note's template goes")
    return Template(text).safe_substitute(template_reference=template_reference)

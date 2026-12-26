"""Starter evidence packs: a few well-known studies per condition, with links. Loaded by default beside ``core``.

Importing this module lets every pack command and ``Harness(packs=[...])`` find them by name.
"""
from pathlib import Path

from clinestra import packs_loader

EVIDENCE = ("evidence_hypertension", "evidence_type_2_diabetes", "evidence_chronic_kidney_disease",
            "evidence_heart_failure", "evidence_depression")
DEFAULT = ("core", *EVIDENCE)

if Path(__file__).parent not in packs_loader.PACK_DIRS:
    packs_loader.PACK_DIRS.append(Path(__file__).parent)
packs_loader.DEFAULT_PACKS[:] = DEFAULT

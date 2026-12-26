"""Out of the box: SQLite, starter evidence, and a dictation prompt that can be replaced."""
import json
import os

import pytest
from clinestra import Actor, Harness
from clinestra.packs_loader import builtin_packs, load_pack
from clinestra.tools import registry

from clinestra_platform import app as app_module
from clinestra_platform import packs
from clinestra_platform.cli import main
from clinestra_platform.emr.emru import emru_syntax_parser
from clinestra_platform.emr.prompts import DICTATION_PROMPT, dictation_prompt

DR = Actor(id="dr", site="s", role="clinician")


@pytest.fixture
def clean(tmp_path, monkeypatch):
    before = dict(os.environ)
    for name in [k for k in os.environ if k.startswith(("CLINESTRA_", "AUGSIDIUS_")) or k == "DATABASE_URL"]:
        monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    yield tmp_path
    os.environ.clear()
    os.environ.update(before)


def test_sqlite_and_evidence_without_any_settings(clean):
    h = app_module._harness_from_env()
    assert (clean / "clinestra.db").is_file() and set(h.packs) == set(packs.DEFAULT)
    p = h.create(DR, "patient", {"name": "Asha", "country": "IN", "gender": "female", "age_years": 50})
    assert app_module._harness_from_env().get(DR, "patient", p.id).name == "Asha"        # still there after a restart
    for query, key in (("SGLT2 inhibitor kidney disease", "chronic_kidney_disease"), ("home blood pressure monitoring", "hypertension"),
                       ("metformin prevention", "type_2_diabetes"), ("spironolactone", "heart_failure"), ("antidepressants", "depression")):
        out = registry(h).call(DR, "fetch_evidence", {"query": query}, {"scope": "general"})
        assert out["results"][0]["definition"] == f"protocol:evidence_{key}", query


def test_env_file_chooses_the_database(clean):
    (clean / ".env").write_text("CLINESTRA_DATABASE_URL=sqlite:///other.db\nCLINESTRA_PACKS=core\n", encoding="utf-8")
    assert set(app_module._harness_from_env().packs) == {"core"} and (clean / "other.db").is_file()
    assert not (clean / "clinestra.db").exists()


def test_commands_know_the_default_database_and_packs(clean, capsys):
    assert main(["db", "migrate"]) == 0 and (clean / "clinestra.db").is_file()
    capsys.readouterr()
    assert main(["packs", "--json"]) == 0
    assert set(packs.EVIDENCE) <= {p["pack_id"] for p in json.loads(capsys.readouterr().out)}
    assert main(["doctor", "--json"]) == 0
    assert {f"pack {n}" for n in packs.DEFAULT} <= {c["check"] for c in json.loads(capsys.readouterr().out)["checks"]}
    assert main(["init", "--yes", "--database", "mysql", "--database-url", "mysql://u:hideme@h/d"]) == 0
    assert "hideme" not in capsys.readouterr().out and "CLINESTRA_DATABASE_URL=mysql://u:hideme@h/d" in (clean / ".env").read_text()


def test_evidence_is_complete_and_marked_for_review():
    assert set(packs.EVIDENCE) <= set(builtin_packs())
    seen = set()
    for name in packs.EVIDENCE:
        [d] = load_pack(name).definitions
        assert d["review_status"] == "draft" and not d["config"]["templates"]
        assert Harness(packs=("core",))._citations_ok(d["config"])
        for item in d["config"]["evidence"]:
            assert item["url"] == f"https://pubmed.ncbi.nlm.nih.gov/{item['pmid']}/" and item["finding"] and item["note"]
            seen.add(item["pmid"])
    assert len(seen) == 20


def test_dictation_prompt_examples_parse_and_the_prompt_can_be_replaced(clean, monkeypatch):
    examples = DICTATION_PROMPT.split("Examples:\n")[1].split("\n\n")[0].splitlines()
    got = [emru_syntax_parser(line) for line in examples]
    assert [g["update_type"] for g in got] == ["pop", "pop", "add", "uncheck"] and got[2]["properties"]["dose"] == "500 mg"
    assert dictation_prompt("vitals : Vitals").rstrip().endswith("vitals : Vitals")
    (clean / "mine.md").write_text("Mine. $template_reference", encoding="utf-8")
    monkeypatch.setenv("CLINESTRA_DICTATION_PROMPT_FILE", "mine.md")
    assert dictation_prompt("T") == "Mine. T"
    (clean / "mine.md").write_text("No place for the template", encoding="utf-8")
    with pytest.raises(RuntimeError):
        dictation_prompt("T")

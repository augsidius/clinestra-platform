from pathlib import Path

# The MDD pack is example content: it is not clinically reviewed.
TEST_PACKS = ("core", str(Path(__file__).resolve().parent / "packs" / "mdd"))

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.rules_loader import load_rules  # noqa: E402

PROJECT_RULES = Path(__file__).resolve().parents[2] / "rules" / "rules.yaml"


def test_project_rules_file_is_valid():
    rules = load_rules(str(PROJECT_RULES))
    assert len(rules) >= 1
    for r in rules:
        assert {"id", "description", "type", "severity"} <= r.keys()


def test_duplicate_ids_rejected(tmp_path):
    import pytest
    p = tmp_path / "r.yaml"
    p.write_text("rules:\n  - {id: a, type: new_value}\n  - {id: a, type: rate}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(str(p))

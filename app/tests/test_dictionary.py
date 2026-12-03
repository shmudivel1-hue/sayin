import json

from diktovka.dictionary import Dictionary
from diktovka.dictionary_rules import Rule, RuleSet


def make(tmp_path, base_rules=()):
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"rules": [{"heard": h, "written": w} for h, w in base_rules]}), encoding="utf-8")
    return Dictionary(base, tmp_path / "user.json")


def test_word_boundaries_and_case():
    rs = RuleSet([Rule("клод", "Claude")])
    assert rs.apply("Клод и клоды, клод.") == "Claude и клоды, Claude."


def test_longer_phrase_wins():
    rs = RuleSet([Rule("гит", "git"), Rule("гит хаб", "GitHub")])
    assert rs.apply("залей на гит  хаб через гит") == "залей на GitHub через git"


def test_lowercase_written_capitalized_at_sentence_start():
    assert RuleSet([Rule("пайтон", "python")]).apply("Пайтон хорош") == "Python хорош"


def test_user_overrides_base_and_remove_base_disables(tmp_path):
    d = make(tmp_path, [("апи", "API")])
    assert d.apply("дай апи") == "дай API"
    d.set_rule("апи", "Api")
    assert d.apply("дай апи") == "дай Api"
    d.remove_rule("апи")
    assert d.apply("дай апи") == "дай апи"


def test_second_same_correction_enables_rule(tmp_path):
    d = make(tmp_path)
    assert d.add_suggestion("тремор", "Tremor") == "suggested"
    assert d.apply("тремор") == "тремор"
    assert [s.heard for s in d.suggestions] == ["тремор"]
    assert d.add_suggestion("тремор", "Tremor") == "enabled"
    assert d.apply("тремор") == "Tremor"
    assert d.suggestions == []
    assert d.add_suggestion("тремор", "Tremor") == "known"


def test_persisted_and_reloaded_on_external_change(tmp_path):
    d = make(tmp_path)
    d.set_rule("стримлит", "Streamlit")
    other = Dictionary(tmp_path / "base.json", tmp_path / "user.json")
    assert other.apply("стримлит") == "Streamlit"
    data = json.loads((tmp_path / "user.json").read_text(encoding="utf-8"))
    data["rules"].append({"heard": "некст", "written": "Next"})
    (tmp_path / "user.json").write_text(json.dumps(data), encoding="utf-8")
    import os
    os.utime(tmp_path / "user.json", (1, 1))
    assert d.apply("некст") == "Next"


def test_export_import(tmp_path):
    d = make(tmp_path)
    d.set_rule("кьюдрант", "Qdrant")
    assert d.export_to(tmp_path / "out.json") == 1
    d2 = Dictionary(tmp_path / "base.json", tmp_path / "user2.json")
    assert d2.import_from(tmp_path / "out.json") == 1
    assert d2.apply("кьюдрант") == "Qdrant"


def test_shipped_base_dictionary_is_valid():
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "data" / "base_dictionary.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["rules"] and all(r["heard"] and r["written"] for r in data["rules"])

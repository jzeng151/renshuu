import re

from app.engine.lesson_content import LESSONS
from app.engine.scenarios import SCENARIOS


def test_each_visible_scenario_has_six_distinct_targets_in_translated_examples():
    assert set(LESSONS) == {s["title"] for s in SCENARIOS if not s.get("hidden")}
    for title, lesson in LESSONS.items():
        assert {"goal", "retell", "words"} <= lesson.keys(), title
        assert re.search("[A-Za-z]", lesson["goal"]), title
        assert re.search("[A-Za-z]", lesson["retell"]), title
        assert lesson["goal"] != lesson["retell"], title
        assert isinstance(lesson["words"], list) and len(lesson["words"]) == 6, title
        seen = set()
        for word in lesson["words"]:
            assert {"expression", "reading", "meaning", "example", "translation", "level"} <= word.keys()
            expression = word["expression"]
            assert expression not in seen, (title, expression)
            seen.add(expression)
            assert re.search(r"[ぁ-んァ-ヶ一-龯]", expression), word
            assert re.fullmatch(r"[ぁ-んァ-ヶー]+", word["reading"]), word
            assert expression in word["example"] and word["example"] != expression, word
            assert re.search("[A-Za-z]", word["meaning"]), word
            assert re.search("[A-Za-z]", word["translation"]), word
            assert type(word["level"]) is int and 1 <= word["level"] <= 5, word


def test_first_checkout_lesson_teaches_declining_a_bag_but_requesting_a_receipt():
    first = LESSONS["コンビニで買い物"]["words"][:3]
    assert [word["expression"] for word in first] == ["コンビニ", "レジ袋", "レシート"]
    assert "レジ袋は要りません" in first[1]["example"]
    assert "レシートはお願いします" in first[2]["example"]


def test_directions_teach_the_physical_gate_and_the_direction_away_from_the_speaker():
    words = {w["expression"]: w for w in LESSONS["道を聞く"]["words"]}
    assert words["改札"]["reading"] == "かいさつ"
    assert "ticket gate" in words["改札"]["meaning"]
    assert "over there" in words["あちら"]["meaning"]
    assert "that way" in words["あちら"]["translation"]


def test_everyday_vocabulary_gaps_are_recall_targets_not_just_words_in_examples():
    targets = {word["expression"] for lesson in LESSONS.values() for word in lesson["words"]}
    assert {
        "おにぎり", "スマホ", "充電", "改札", "終電", "ラーメン", "アレルギー", "アプリ", "テイクアウト",
    } <= targets


def test_phone_examples_answer_the_caller_without_honoring_our_own_colleague():
    examples = [w["example"] for w in LESSONS["電話の取り次ぎ"]["words"]]
    assert any("田中は" in line and "席を外しております" in line for line in examples)
    assert all("田中様" not in line and "田中さん" not in line for line in examples)

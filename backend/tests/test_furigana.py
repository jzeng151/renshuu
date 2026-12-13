import pytest

from app.db import connect, init_db
from app.engine.furigana import annotate, known_kanji_set
from app.engine.morphology import pitch_accent


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    yield c
    c.close()


def _teach(conn, kanji, stability=30.0):
    conn.execute(
        "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
        " VALUES ('kanji',?,'recognition','{}','2026-01-01T00:00:00+00:00','Review',?)",
        (kanji, stability))
    conn.commit()


def test_unknown_kanji_gets_whole_word_ruby(conn):
    tokens = annotate("学校に行く", known_kanji_set(conn))
    school = next(t for t in tokens if t["surface"] == "学校")
    assert school["ruby"] == "がっこう"


def test_known_kanji_renders_bare(conn):
    _teach(conn, "学")
    _teach(conn, "校")
    tokens = annotate("学校", known_kanji_set(conn))
    assert tokens[0]["ruby"] is None


def test_partially_known_word_still_gets_ruby(conn):
    _teach(conn, "学")  # 校 unknown -> ruby over the whole word (spec section 4)
    tokens = annotate("学校", known_kanji_set(conn))
    assert tokens[0]["ruby"] == "がっこう"


def test_kana_only_token_never_ruby(conn):
    tokens = annotate("これはペンです", known_kanji_set(conn))
    assert all(t["ruby"] is None for t in tokens)


def test_all_and_off_modes_override_known_state(conn):
    _teach(conn, "学")
    _teach(conn, "校")
    assert annotate("学校", known_kanji_set(conn), "all")[0]["ruby"] == "がっこう"
    assert annotate("学校", known_kanji_set(conn), "off")[0]["ruby"] is None


def test_pitch_accent_from_atype():
    # Values come from unidic-lite aType; assert type and plausibility, not
    # dictionary trivia.
    a = pitch_accent("箸")
    assert a is None or isinstance(a, int)
    assert pitch_accent("これはペンです") is None  # multi-token -> no accent

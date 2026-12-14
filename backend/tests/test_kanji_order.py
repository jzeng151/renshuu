import json

from app.db import connect, init_db
from app.engine.kanji_order import next_lessons


def seed(conn):
    for comp, strokes in (("口", 3), ("日", 4), ("木", 4)):
        conn.execute("INSERT INTO components(component,strokes) VALUES (?,?)", (comp, strokes))
    rows = [
        ("口", 5, 3, ["口"], 0),
        ("日", 5, 4, ["日"], 1),
        ("唱", 1, 11, ["口", "日"], 3),
        ("林", 4, 8, ["木", "木"], 2),
    ]
    for kanji, lvl, strokes, comps, topo in rows:
        conn.execute(
            "INSERT INTO kanji_items(kanji,jlpt_level,strokes,meanings,on_readings,kun_readings,components,topo_order)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (kanji, lvl, strokes, "[]", "[]", "[]", json.dumps(comps, ensure_ascii=False), topo))
    for i, expr in enumerate(["合唱", "唱える", "山"]):
        conn.execute(
            "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,3)",
            (expr, "x", "x"))
        conn.execute(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,'recognition','{}','2026-01-01T00:00:00+00:00','Review',30)",
            (str(i + 1),))
    conn.commit()


def test_prioritizes_kanji_unlocking_known_words(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed(conn)
    lessons = next_lessons(conn, n=2)
    kinds = [(lesson["kind"], lesson["target"]) for lesson in lessons]
    assert kinds[:3] == [("component", "口"), ("component", "日"), ("kanji", "唱")]
    assert ("kanji", "口") in kinds


def test_repeated_previews_do_not_teach_prerequisites(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed(conn)
    first = next_lessons(conn, n=1)
    assert [entry['target'] for entry in first] == ['口', '日', '唱']
    assert next_lessons(conn, n=1) == first


def test_no_component_lesson_for_kanji_taught_in_same_batch(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed(conn)
    conn.execute("DELETE FROM knowledge_state")
    conn.commit()
    lessons = next_lessons(conn, n=4)
    kinds = [(lesson["kind"], lesson["target"]) for lesson in lessons]
    assert kinds == [("kanji", "口"), ("kanji", "日"), ("component", "木"),
                     ("kanji", "林"), ("kanji", "唱")]


def test_pace_preview_projection():
    from app.engine.kanji_order import projected_daily_reviews
    assert projected_daily_reviews(7) == 84
    assert projected_daily_reviews(3) == 36

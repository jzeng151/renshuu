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
    # known spoken words: 唱 unlocks two of them, 林 none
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
    kinds = [(l["kind"], l["target"]) for l in lessons]
    # 唱 wins on unlock count; its untaught components come first
    assert kinds[:3] == [("component", "口"), ("component", "日"), ("kanji", "唱")]
    # second pick is 林 (unlock 0) via topo order vs 口/日 as kanji? 口 has lower topo -> next kanji is 口
    assert ("kanji", "口") in kinds


def test_marks_components_taught(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed(conn)
    next_lessons(conn, n=1, commit_taught=True)
    taught = {r["component"] for r in conn.execute("SELECT component FROM components WHERE taught=1")}
    assert taught == {"口", "日"}


def test_no_component_lesson_for_kanji_taught_in_same_batch(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed(conn)
    conn.execute("DELETE FROM knowledge_state")
    conn.commit()
    lessons = next_lessons(conn, n=4)
    kinds = [(l["kind"], l["target"]) for l in lessons]
    assert kinds == [("kanji", "口"), ("kanji", "日"), ("component", "木"),
                     ("kanji", "林"), ("kanji", "唱")]


def test_pace_preview_projection():
    from app.engine.kanji_order import projected_daily_reviews
    # steady state: pace kanji/day x 2 cards x 6 modeled review offsets
    assert projected_daily_reviews(7) == 84
    assert projected_daily_reviews(3) == 36

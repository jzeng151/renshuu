KNOWN_STABILITY_DAYS = 14.0  # spec section 4; tune after two weeks of use


def known_vocab_ids(conn):
    # Recognition only: production rows (conversation grader, spec section 5)
    # are a separate skill and must not inflate the input-coverage known set.
    rows = conn.execute(
        "SELECT item_id FROM knowledge_state"
        " WHERE item_type='vocab' AND direction='recognition'"
        " AND state='Review' AND stability >= ?", (KNOWN_STABILITY_DAYS,))
    return {r["item_id"] for r in rows}

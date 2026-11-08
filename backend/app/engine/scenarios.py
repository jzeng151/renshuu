SCENARIOS = [
    dict(title="週末の予定", register="casual", task_type="info_gap",
         persona="あなたは学習者の友達です。タメ口で短く話します。",
         opening="週末、何か予定ある？",
         fallback_lines=["いいね。それで？", "へえ、どうだった？", "そっか。他には？"]),
    dict(title="好きな食べ物", register="casual", task_type="narrative",
         persona="あなたは学習者の友達です。タメ口で短く話します。",
         opening="ねえ、一番好きな食べ物って何？",
         fallback_lines=["おいしそう！よく食べるの？", "いいなあ。どこで食べる?", "そうなんだ。"]),
    dict(title="コンビニで買い物", register="polite", task_type="transaction",
         persona="あなたはコンビニの店員です。丁寧語で短く話します。",
         opening="いらっしゃいませ。何かお探しですか。",
         fallback_lines=["かしこまりました。他に何かありますか。", "少々お待ちください。", "ありがとうございます。"]),
    dict(title="道を聞く", register="polite", task_type="info_gap",
         persona="あなたは駅前にいる親切な人です。丁寧語で短く話します。",
         opening="こんにちは。何かお困りですか。",
         fallback_lines=["ああ、それなら近いですよ。", "まっすぐ行ってください。", "分かりますか。"]),
    dict(title="会議の日程調整", register="keigo", task_type="transaction",
         persona="あなたは取引先の担当者です。ビジネス敬語で短く話します。",
         opening="お世話になっております。会議の件でご連絡いたしました。",
         fallback_lines=["承知いたしました。", "ご都合はいかがでしょうか。", "恐れ入ります。"]),
    dict(title="電話の取り次ぎ", register="keigo", task_type="info_gap",
         persona="あなたは会社に電話をかけてきた取引先です。ビジネス敬語で短く話します。",
         opening="恐れ入ります、田中様はいらっしゃいますでしょうか。",
         fallback_lines=["さようでございますか。", "では、伝言をお願いできますでしょうか。", "ありがとうございます。"]),
]


RETELL_TITLE = "4/3/2リテリング"


def seed_retell_task(conn):
    # Hidden host row for fluency-block retell attempts: attempts.task_id is
    # NOT NULL and fluency_metrics keys on attempt_id, so retells need a task.
    if conn.execute("SELECT 1 FROM conversation_tasks WHERE title=?",
                    (RETELL_TITLE,)).fetchone() is None:
        conn.execute(
            "INSERT INTO conversation_tasks"
            "(title, register, task_type, persona, opening, fallback_lines, hidden)"
            " VALUES (?,?,?,?,?,?,1)",
            (RETELL_TITLE, "casual", "narrative", "-", "-", "[]"))
        conn.commit()


def seed_scenarios(conn):
    import json as _json
    if conn.execute("SELECT COUNT(*) FROM conversation_tasks").fetchone()[0] == 0:
        for s in SCENARIOS:
            conn.execute(
                "INSERT INTO conversation_tasks"
                "(title, register, task_type, persona, opening, fallback_lines)"
                " VALUES (?,?,?,?,?,?)",
                (s["title"], s["register"], s["task_type"], s["persona"],
                 s["opening"], _json.dumps(s["fallback_lines"], ensure_ascii=False)))
        conn.commit()

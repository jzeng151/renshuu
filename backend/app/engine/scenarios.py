RESTAURANT = "レストランで注文する"
CARD_REPLY = "はい、クレジットカードが使えます。こちらにタッチしてください。"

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
    dict(title=RESTAURANT, register="polite", task_type="transaction",
         persona="あなたは和食レストランの店員です。おすすめを紹介し、注文や支払いの希望を一つずつ丁寧に聞きます。",
         opening="ご注文はお決まりですか。",
         fallback_lines=["今日は焼き魚定食がおすすめです。", "ご飯の量は普通でよろしいですか。",
                         "かしこまりました。ご飯は少なめにしますね。", "お支払いはどうなさいますか。",
                         CARD_REPLY, "ありがとうございました。"]),
    dict(title="駅で乗り換えを聞く", register="polite", task_type="info_gap",
         persona="あなたは駅員です。行き先を確認し、乗り場や乗り換えを短く丁寧に案内します。",
         opening="はい、何かお困りですか。",
         fallback_lines=["切符はお持ちですか。", "では、乗り場をご案内しますね。",
                         "三番線です。もうすぐ快速が来ますよ。", "はい、京都にも停まります。",
                         "乗り換えは必要ありません。", "次の快速でそのまま京都まで行けますよ。"]),
    dict(title="ホテルでチェックイン", register="polite", task_type="transaction",
         persona="あなたはホテルのフロント係です。予約を確認し、宿泊客の質問に短く丁寧に答えます。",
         opening="いらっしゃいませ。チェックインですか。",
         fallback_lines=["ご予約のお名前をお願いします。", "予約番号はお分かりですか。",
                         "確認できました。何かご質問はございますか。", "朝食は一階で七時からです。",
                         "チェックアウトは十一時です。", "はい、フロントでお預かりします。"]),
    dict(title="忘れ物を探してもらう", register="polite", task_type="info_gap",
         persona="あなたはカフェの店員です。忘れ物を探すため、席や持ち物の特徴を一つずつ丁寧に聞きます。",
         opening="いらっしゃいませ。どうされましたか。",
         fallback_lines=["何をお忘れですか。", "少々お待ちください。確認いたします。",
                         "何色ですか。", "何か目印はありますか。", "念のため、中に何が入っているか教えていただけますか。",
                         "ありがとうございます。こちらでお間違いないですか。"]),
]


RETELL_TITLE = "4/3/2リテリング"


def scripted_reply(title, lines, turn, user_text):
    # Splitting the bill is optional and can shift the card question by a turn.
    # Leave a learner's own replacement script alone.
    if title == RESTAURANT and CARD_REPLY in lines:
        if '別々' in user_text or 'べつべつ' in user_text:
            return 'はい、別々にお支払いいただけます。'
        if 'カード' in user_text:
            return CARD_REPLY
    return lines[turn % len(lines)]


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
    # Titles are the lesson keys. Keep existing rows (even hidden ones) and
    # their attempt IDs intact when a release adds new scenarios.
    with conn:
        for s in SCENARIOS:
            conn.execute(
                "INSERT INTO conversation_tasks"
                "(title, register, task_type, persona, opening, fallback_lines)"
                " SELECT :title, :register, :task_type, :persona, :opening, :fallback_lines"
                " WHERE NOT EXISTS (SELECT 1 FROM conversation_tasks WHERE title=:title)",
                {**s, "fallback_lines": _json.dumps(s["fallback_lines"], ensure_ascii=False)})

import json

# Coarse N5/N4 groups per spec section 7 ("short checklist by N5/N4 grammar
# groups, coarse is fine"). Patterns follow the Tanos CC-BY enumeration
# groupings; explanations are original. Fine-grained N3 points get authored
# through the API over time.
GRAMMAR_SEED = [
    # (pattern, level, explanation, [examples])
    ("です・だ (copula)", 5, "Plain and polite 'to be'; noun and na-adjective predicates.", ["学生です。", "静かだ。"]),
    ("助詞 は・が・を", 5, "Topic, subject, and direct-object particles.", ["私は水を飲む。"]),
    ("助詞 に・で・へ・と", 5, "Direction, location of action, destination, accompaniment.", ["学校で友達と話す。"]),
    ("て形 (requests, sequencing, 〜ている)", 5, "Te-form: linking actions, requests, ongoing state.", ["座ってください。", "食べている。"]),
    ("ない形 (negation)", 5, "Plain negative of verbs and adjectives.", ["行かない。", "高くない。"]),
    ("た形 (past)", 5, "Plain past; also 〜たことがある experience.", ["食べた。", "行ったことがある。"]),
    ("形容詞の活用", 5, "I- and na-adjective conjugation, adverbial forms.", ["安くなる。", "静かに話す。"]),
    ("〜たい (desire)", 5, "Speaker's desire with verb stem + たい.", ["日本に行きたい。"]),
    ("〜ましょう・〜ませんか", 5, "Suggestions and invitations.", ["行きましょう。", "食べませんか。"]),
    ("あります・います (existence)", 5, "Existence of things vs animate beings.", ["猫がいる。", "時間がある。"]),
    ("〜から・〜ので (reason)", 5, "Giving reasons; ので is softer.", ["暑いから窓を開ける。"]),
    ("比較 〜より・〜のほうが", 5, "Comparatives and superlatives.", ["犬のほうが猫より大きい。"]),
    ("可能形", 4, "Potential form: can do.", ["漢字が読める。"]),
    ("〜てもいい・〜てはいけない", 4, "Permission and prohibition.", ["帰ってもいい。", "入ってはいけない。"]),
    ("〜なければならない", 4, "Obligation: must do.", ["勉強しなければならない。"]),
    ("受身形", 4, "Passive voice, including adversative passive.", ["雨に降られた。"]),
    ("使役形", 4, "Causative: make or let someone do.", ["子供に野菜を食べさせる。"]),
    ("〜そうです (様態・伝聞)", 4, "Looks-like vs hearsay そうです.", ["雨が降りそうだ。", "雨が降るそうだ。"]),
    ("条件 〜たら・〜ば・〜と・〜なら", 4, "The four conditionals and their ranges.", ["安ければ買う。", "春になると暖かい。"]),
    ("授受 〜てあげる・〜てくれる・〜てもらう", 4, "Giving and receiving actions; benefactives.", ["友達が手伝ってくれた。"]),
    ("〜ようになる・〜ことになる", 4, "Change of state and externally decided outcomes.", ["泳げるようになった。"]),
    ("意向形 + と思う", 4, "Volitional plus と思う for intentions.", ["日本で働こうと思う。"]),
    ("〜かもしれない・〜でしょう", 4, "Conjecture and probability.", ["明日は雨かもしれない。"]),
    ("〜し、〜し (listing reasons)", 4, "Listing multiple reasons or qualities.", ["安いし、近いし、便利だ。"]),
]


def seed_grammar(conn):
    if conn.execute("SELECT COUNT(*) FROM grammar_points").fetchone()[0] > 0:
        return
    for pattern, level, expl, examples in GRAMMAR_SEED:
        conn.execute(
            "INSERT INTO grammar_points(pattern, jlpt_level, explanation, examples)"
            " VALUES (?,?,?,?)",
            (pattern, level, expl, json.dumps(examples, ensure_ascii=False)))
    conn.commit()

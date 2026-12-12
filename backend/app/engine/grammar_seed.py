import json

# Coarse N5/N4 groups per spec section 7 ("short checklist by N5/N4 grammar
# groups, coarse is fine"). Patterns follow the Tanos CC-BY enumeration
# groupings; explanations and the intermediate practice set are original.
CONDITIONALS = "条件 〜たら・〜ば・〜と・〜なら"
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
    (CONDITIONALS, 4,
     "Use 〜たら for what to do once something happens, including requests. "
     "Use 〜ば for a condition that makes something possible. "
     "Use 〜と for a predictable result, not a request. "
     "Use 〜なら to respond to a premise, as when someone tells you their plans.",
     ["駅に着いたら、電話して。", "今出れば、終電に間に合います。",
      "この道をまっすぐ行くと、駅があります。", "京都に行くなら、秋がおすすめです。"]),
    ("授受 〜てあげる・〜てくれる・〜てもらう", 4, "Giving and receiving actions; benefactives.", ["友達が手伝ってくれた。"]),
    ("〜ようになる・〜ことになる", 4, "Change of state and externally decided outcomes.", ["泳げるようになった。"]),
    ("意向形 + と思う", 4, "Volitional plus と思う for intentions.", ["日本で働こうと思う。"]),
    ("〜かもしれない・〜でしょう", 4, "Conjecture and probability.", ["明日は雨かもしれない。"]),
    ("〜し、〜し (listing reasons)", 4, "Listing multiple reasons or qualities.", ["安いし、近いし、便利だ。"]),
    ("〜ことにする", 3,
     "Use a dictionary-form or negative verb + ことにする for your own decision. "
     "Compare ことになる when describing what was arranged or decided for you.",
     ["週末は家で休むことにした。", "今日は外で食べないことにしました。"]),
    ("〜ようにする", 3,
     "Use a dictionary-form or negative verb + ようにする to make a deliberate effort. "
     "ようにしている describes a habit you work at keeping.",
     ["毎日、日本語で話すようにしています。", "終電に遅れないようにします。"]),
    ("〜うちに", 3,
     "Do something while a particular state lasts, before it changes. "
     "Use a plain present form, a な-adjective + な, or a noun + の before うちに.",
     ["温かいうちに食べてください。", "忘れないうちに、メモしておきます。"]),
    ("〜ばかり (recent event)", 3,
     "Verb in the た form + ばかり means something feels recent to the speaker. "
     "It doesn't have to be the instant after it happened.",
     ["今、駅に着いたばかりです。", "先月、日本に来たばかりなんです。"]),
    ("〜ということです (relaying a message)", 3,
     "Use a plain clause + ということです to pass along information from someone else. "
     "Name the source so the listener knows whose message it is.",
     ["田中さんから、少し遅れるということです。", "先方によると、会議は延期になったということです。"]),
    ("〜ていただけませんか", 3,
     "Use the て form + いただけませんか to politely ask someone to do something for you. "
     "For permission to do it yourself, ask 〜てもいいですか instead.",
     ["もう一度、言っていただけませんか。", "日程を変更していただけませんか。"]),
]


def seed_grammar(conn):
    with conn:
        for pattern, level, expl, examples in GRAMMAR_SEED:
            encoded = json.dumps(examples, ensure_ascii=False)
            conn.execute(
                "INSERT INTO grammar_points(pattern, jlpt_level, explanation, examples)"
                " VALUES (?,?,?,?) ON CONFLICT(pattern) DO NOTHING",
                (pattern, level, expl, encoded))
            if pattern == CONDITIONALS:
                # Keep the original id (review history) and any user-authored notes.
                conn.execute(
                    "UPDATE grammar_points SET explanation=?, examples=?"
                    " WHERE pattern=? AND jlpt_level=4 AND explanation=? AND examples=?",
                    (expl, encoded, pattern, "The four conditionals and their ranges.",
                     json.dumps(["安ければ買う。", "春になると暖かい。"], ensure_ascii=False)))

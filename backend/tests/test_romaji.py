from app.engine.romaji import kana_to_romaji, romanize


def test_basic_kana():
    assert kana_to_romaji("あいうえお") == "aiueo"
    assert kana_to_romaji("さかな") == "sakana"


def test_hepburn_irregulars():
    assert kana_to_romaji("しつじ") == "shitsuji"
    assert kana_to_romaji("ちかてつ") == "chikatetsu"
    assert kana_to_romaji("ふじ") == "fuji"


def test_digraphs():
    assert kana_to_romaji("きょう") == "kyou"
    assert kana_to_romaji("しゅくだい") == "shukudai"
    assert kana_to_romaji("じゃあ") == "jaa"


def test_sokuon_doubles_the_next_consonant():
    assert kana_to_romaji("がっこう") == "gakkou"
    assert kana_to_romaji("ざっし") == "zasshi"
    assert kana_to_romaji("いっち") == "itchi"


def test_syllabic_n():
    assert kana_to_romaji("にほん") == "nihon"
    assert kana_to_romaji("しんぶん") == "shinbun"
    # apostrophe keeps ん + vowel apart from the na-row
    assert kana_to_romaji("きんえん") == "kin'en"
    assert kana_to_romaji("ほんや") == "hon'ya"


def test_katakana_and_long_vowel_mark():
    assert kana_to_romaji("コーヒー") == "koohii"
    assert kana_to_romaji("ペン") == "pen"
    assert kana_to_romaji("ファイル") == "fairu"


def test_non_kana_passes_through():
    assert kana_to_romaji("N3") == "N3"
    assert kana_to_romaji("い.く") == "i.ku"
    assert kana_to_romaji("") == ""


def test_romanize_reads_kanji_via_morphology():
    assert romanize("学校に行く") == "gakkou ni iku"


def test_romanize_keeps_morphemes_of_one_word_together():
    # UniDic splits these; romanizing the pieces would give "sumi mase n"
    assert romanize("すみません") == "sumimasen"
    assert romanize("やってみて") == "yatte mite"


def test_romanize_writes_topic_particle_as_said():
    assert romanize("これは本です。") == "kore wa hon desu."


def test_romanize_converts_japanese_punctuation():
    assert romanize("はい、そうです。") == "hai, sou desu."


def test_romanize_passes_english_through_untouched():
    # grammar patterns mix Japanese with an English gloss
    assert romanize("て形 (requests, sequencing, 〜ている)") == "tekei (requests, sequencing, ~te iru)"
    assert romanize("先にPlacementをやってみて。") == "saki ni Placement wo yatte mite."


def test_romanize_empty():
    assert romanize("") == ""

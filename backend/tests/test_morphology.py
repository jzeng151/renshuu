from app.engine.morphology import analyze, content_lemmas, mora_count


def test_analyze_returns_lemma_pos_reading():
    toks = analyze("昨日映画を見ました")
    surfaces = [t["surface"] for t in toks]
    assert "映画" in surfaces
    eiga = next(t for t in toks if t["surface"] == "映画")
    assert eiga["lemma"] == "映画"
    assert eiga["pos1"] == "名詞"
    mi = next(t for t in toks if t["surface"] == "見")
    assert mi["lemma"] == "見る"
    assert mi["pos1"] == "動詞"


def test_content_lemmas_excludes_function_words():
    lemmas = content_lemmas("昨日映画を見ました")
    assert "映画" in lemmas and "見る" in lemmas
    assert "を" not in lemmas       # particle
    assert "ます" not in lemmas     # auxiliary


def test_content_lemmas_excludes_proper_nouns_and_interjections():
    lemmas = content_lemmas("えっと、田中さんは東京に行きます")
    assert "行く" in lemmas
    assert "えっと" not in lemmas   # interjection
    assert "田中" not in lemmas     # proper noun
    assert "東京" not in lemmas     # proper noun


def test_mora_count():
    assert mora_count("きょう") == 2       # small yoon does not count
    assert mora_count("コーヒー") == 4     # long-vowel mark counts
    assert mora_count("がっこう") == 4     # sokuon counts
    assert mora_count("にほん") == 3       # n counts

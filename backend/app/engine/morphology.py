import fugashi

# Lazily initialized, unlocked singleton: morphology is only ever called from
# the asyncio event-loop thread. Do not call these functions from
# run_in_threadpool without adding a lock here first.
_tagger = None

CONTENT_POS1 = {"名詞", "動詞", "形容詞", "副詞", "形状詞"}
SMALL_KANA = set("ゃゅょぁぃぅぇぉャュョァィゥェォゎヮ")


def _get_tagger():
    global _tagger
    if _tagger is None:
        _tagger = fugashi.Tagger()
    return _tagger


def analyze(text):
    tokens = []
    for word in _get_tagger()(text):
        f = word.feature
        lemma = f.lemma if f.lemma else word.surface
        tokens.append({
            "surface": word.surface,
            "lemma": lemma,
            "pos1": f.pos1,
            "pos2": f.pos2,
            "reading": f.pron or f.kana or "",
            # pron writes long vowels as ー (ガッコー), which is what mora
            # counting wants but wrong for ruby; kana keeps the spelling.
            "kana": f.kana or f.pron or "",
        })
    return tokens


def is_content(token):
    if token["pos1"] not in CONTENT_POS1:
        return False
    if token["pos2"] == "固有名詞":
        return False
    return True


def content_lemmas(text):
    return {t["lemma"] for t in analyze(text) if is_content(t)}


def pitch_accent(text):
    # UniDic aType: accent nucleus mora (0 = heiban). Only meaningful for a
    # single lexical unit; multi-token input returns None. '*' or '' = unknown.
    words = _get_tagger()(text)
    if len(words) != 1:
        return None
    a = words[0].feature.aType
    if not a or a == "*":
        return None
    try:
        return int(str(a).split(",")[0])
    except ValueError:
        return None


def mora_count(kana):
    return sum(1 for ch in kana if ch not in SMALL_KANA and not ch.isspace())

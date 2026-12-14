import fugashi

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
            "kana": f.kana or f.pron or "",
        })
    return tokens


def reading_tokens(text, readings=None):
    tokens = analyze(text)
    if not readings:
        return tokens
    result = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        end = i + 1
        surface = token["surface"]
        for j in range(i, len(tokens)):
            if j > i:
                surface += tokens[j]["surface"]
            if surface in readings:
                token = {**tokens[j], "surface": surface, "kana": readings[surface]}
                end = j + 1
            if not any(word.startswith(surface) and word != surface for word in readings):
                break
        result.append(token)
        i = end
    return result


def katakana_to_hiragana(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def is_content(token):
    return token["pos1"] in CONTENT_POS1 and token["pos2"] != "固有名詞"


def content_lemmas(text):
    return {t["lemma"] for t in analyze(text) if is_content(t)}


def pitch_accent(text, reading=None):
    words = _get_tagger()(text)
    if len(words) != 1:
        return None
    if reading:
        katakana = ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in reading)
        if words[0].feature.kana != katakana:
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

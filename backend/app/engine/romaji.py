import re
from itertools import pairwise

from app.engine.morphology import katakana_to_hiragana, reading_tokens

_TABLE = {
    "きゃ": "kya", "きゅ": "kyu", "きょ": "kyo",
    "ぎゃ": "gya", "ぎゅ": "gyu", "ぎょ": "gyo",
    "しゃ": "sha", "しゅ": "shu", "しょ": "sho", "しぇ": "she",
    "じゃ": "ja", "じゅ": "ju", "じょ": "jo", "じぇ": "je",
    "ちゃ": "cha", "ちゅ": "chu", "ちょ": "cho", "ちぇ": "che",
    "ぢゃ": "ja", "ぢゅ": "ju", "ぢょ": "jo",
    "にゃ": "nya", "にゅ": "nyu", "にょ": "nyo",
    "ひゃ": "hya", "ひゅ": "hyu", "ひょ": "hyo",
    "びゃ": "bya", "びゅ": "byu", "びょ": "byo",
    "ぴゃ": "pya", "ぴゅ": "pyu", "ぴょ": "pyo",
    "みゃ": "mya", "みゅ": "myu", "みょ": "myo",
    "りゃ": "rya", "りゅ": "ryu", "りょ": "ryo",
    "ふぁ": "fa", "ふぃ": "fi", "ふぇ": "fe", "ふぉ": "fo", "ふゅ": "fyu",
    "てぃ": "ti", "てゅ": "tyu", "でぃ": "di", "でゅ": "dyu",
    "とぅ": "tu", "どぅ": "du",
    "うぃ": "wi", "うぇ": "we", "うぉ": "wo",
    "つぁ": "tsa", "つぃ": "tsi", "つぇ": "tse", "つぉ": "tso",
    "ゔぁ": "va", "ゔぃ": "vi", "ゔぇ": "ve", "ゔぉ": "vo", "ゔ": "vu",
    "あ": "a", "い": "i", "う": "u", "え": "e", "お": "o",
    "か": "ka", "き": "ki", "く": "ku", "け": "ke", "こ": "ko",
    "が": "ga", "ぎ": "gi", "ぐ": "gu", "げ": "ge", "ご": "go",
    "さ": "sa", "し": "shi", "す": "su", "せ": "se", "そ": "so",
    "ざ": "za", "じ": "ji", "ず": "zu", "ぜ": "ze", "ぞ": "zo",
    "た": "ta", "ち": "chi", "つ": "tsu", "て": "te", "と": "to",
    "だ": "da", "ぢ": "ji", "づ": "zu", "で": "de", "ど": "do",
    "な": "na", "に": "ni", "ぬ": "nu", "ね": "ne", "の": "no",
    "は": "ha", "ひ": "hi", "ふ": "fu", "へ": "he", "ほ": "ho",
    "ば": "ba", "び": "bi", "ぶ": "bu", "べ": "be", "ぼ": "bo",
    "ぱ": "pa", "ぴ": "pi", "ぷ": "pu", "ぺ": "pe", "ぽ": "po",
    "ま": "ma", "み": "mi", "む": "mu", "め": "me", "も": "mo",
    "や": "ya", "ゆ": "yu", "よ": "yo",
    "ら": "ra", "り": "ri", "る": "ru", "れ": "re", "ろ": "ro",
    "わ": "wa", "ゐ": "wi", "ゑ": "we", "を": "wo",
    "ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o",
    "ゃ": "ya", "ゅ": "yu", "ょ": "yo", "ゎ": "wa",
}

_PUNCT = {"。": ".", "、": ",", "！": "!", "？": "?", "・": "/", "〜": "~",
          "「": '"', "」": '"', "　": " "}

_JA_RUN = re.compile(r"[ぁ-ゖァ-ヺー々〆〇一-鿿" + "".join(_PUNCT) + r"]+")

_VOWELS = set("aiueo")
_SMALL = set("ゃゅょぁぃぅぇぉゎ")

_STEM_POS1 = {"動詞", "形容詞", "助動詞"}


def kana_to_romaji(kana):
    return _romaji(katakana_to_hiragana(kana), set())


def _romaji(s, breaks):
    out, i = [], 0
    while i < len(s):
        if i in breaks and out:
            out.append(" ")
        pair = s[i:i + 2]
        if pair in _TABLE:
            out.append(_TABLE[pair])
            i += 2
            continue
        ch = s[i]
        if ch in _TABLE:
            out.append(_TABLE[ch])
        elif ch == "っ":
            nxt = _peek(s, i + 1)
            if nxt:
                out.append("t" if nxt.startswith("ch") else nxt[0])
        elif ch == "ん":
            nxt = _peek(s, i + 1)
            out.append("n'" if nxt and (nxt[0] in _VOWELS or nxt[0] == "y") else "n")
        elif ch == "ー":
            tail = out[-1][-1] if out and out[-1] else ""
            if tail in _VOWELS:
                out.append(tail)
        else:
            out.append(_PUNCT.get(ch, ch))
        i += 1
    return "".join(out)


def _peek(s, i):
    if i >= len(s):
        return ""
    return _TABLE.get(s[i:i + 2]) or _TABLE.get(s[i], "")


def romanize(text, readings=None):
    out, at = "", 0
    for m in _JA_RUN.finditer(text):
        for piece in (text[at:m.start()], _romanize_ja(m.group(), readings)):
            if not piece:
                continue
            if out and out[-1].isalnum() and piece[0].isalnum():
                out += " "
            out += piece
        at = m.end()
    out += text[at:]
    return re.sub(r" +", " ", out).replace("/ ", "/").strip()


def _romanize_ja(text, readings):
    parts, prev_pos1, attach_next = [], None, False
    for t in reading_tokens(text, readings):
        kana = katakana_to_hiragana(t["kana"] or t["surface"])
        if not kana:
            continue
        if t["pos1"] == "助詞" and t["surface"] in ("は", "へ"):
            kana = {"は": "わ", "へ": "え"}[t["surface"]]
        attaches = (attach_next or t["pos1"] in ("接尾辞", "補助記号")
                    or t["pos2"] == "接続助詞"
                    or (t["pos1"] == "助動詞" and prev_pos1 in _STEM_POS1))
        if parts and attaches:
            parts[-1] += kana
        else:
            parts.append(kana)
        prev_pos1 = t["pos1"]
        attach_next = t["pos1"] == "接頭辞" or t["surface"] == "〜"

    breaks = set()
    offset = 0
    for previous, current in pairwise(parts):
        offset += len(previous)
        if current[0] not in "んー" and current[0] not in _SMALL and not previous.endswith("っ"):
            breaks.add(offset)
    return _romaji("".join(parts), breaks)

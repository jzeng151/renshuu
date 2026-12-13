class _UniDicFeatures:
    lemma: str | None
    pos1: str
    pos2: str
    pron: str | None
    kana: str | None
    aType: str | None

class _Word:
    surface: str
    feature: _UniDicFeatures

class Tagger:
    def __call__(self, text: str) -> list[_Word]: ...

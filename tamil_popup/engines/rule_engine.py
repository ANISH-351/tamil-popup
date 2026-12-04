"""Fully offline, rule-based Thanglish -> Tamil transliteration.

How it works
------------
1. The input word is *tokenised* left to right with a longest-match-first scan into
   consonant tokens (already resolved to a Tamil base letter such as ``க``), vowel tokens
   (canonical keys such as ``"a"``, ``"A"``, ``"ai"``) and raw tokens (digits, punctuation).
   Several Latin patterns expand to *two* consonants, e.g. ``ng`` + vowel -> ``ங`` ``க``
   (as in "singam" -> சிங்கம்), ``ndr`` -> ``ன`` ``ற`` ("nandri" -> நன்றி).
2. Tokens are *rendered*: a consonant followed by a vowel takes that vowel's sign (the
   inherent "a" has no sign); a consonant followed by anything else takes the pulli (்).
   A vowel that does not follow a consonant becomes an independent vowel letter.
   Doubled consonants ("kk", "tt", "pp", ...) therefore fall out naturally as க்க, ட்ட, ப்ப.
3. A few *alternates* are produced by editing the token list (ன/ண swap, ல/ள/ழ swap,
   ர/ற swap, long/short vowel) because Thanglish spelling is genuinely ambiguous.

Conventions (documented in the README):
    * Capital ``A I U E O`` force long vowels, ``N R L S`` force ண ற ள ஸ.
    * ``ee`` -> ீ and ``oo`` -> ூ (veedu -> வீடு); type ``E``/``O`` for ே/ோ.
    * ``n`` -> ந at the start of a word, ன elsewhere; ``t``/``d`` -> த at the start, ட elsewhere.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from .base import Engine

PULLI = "்"

# --- Tamil consonant letters -------------------------------------------------------------
KA, NGA, CA, NYA, TTA, NNA, TA, NA = "க", "ங", "ச", "ஞ", "ட", "ண", "த", "ந"
PA, MA, YA, RA, LA, VA, LLLA, LLA = "ப", "ம", "ய", "ர", "ல", "வ", "ழ", "ள"
RRA, NNNA, JA, SSA, SA, HA = "ற", "ன", "ஜ", "ஷ", "ஸ", "ஹ"

# Canonical vowel key -> (independent letter, dependent vowel sign)
VOWELS: dict[str, tuple[str, str]] = {
    "a": ("அ", ""),
    "A": ("ஆ", "ா"),
    "i": ("இ", "ி"),
    "I": ("ஈ", "ீ"),
    "u": ("உ", "ு"),
    "U": ("ஊ", "ூ"),
    "e": ("எ", "ெ"),
    "E": ("ஏ", "ே"),
    "ai": ("ஐ", "ை"),
    "o": ("ஒ", "ொ"),
    "O": ("ஓ", "ோ"),
    "au": ("ஔ", "ௌ"),
}

# Latin vowel spelling -> canonical key. Order matters: longest first.
VOWEL_PATTERNS: tuple[tuple[str, str], ...] = (
    ("aa", "A"), ("ai", "ai"), ("au", "au"),
    ("ii", "I"), ("ee", "I"), ("uu", "U"), ("oo", "U"),
    ("A", "A"), ("I", "I"), ("U", "U"), ("E", "E"), ("O", "O"),
    ("a", "a"), ("i", "i"), ("u", "u"), ("e", "e"), ("o", "o"),
)
VOWEL_CHARS = frozenset("aeiouAEIOU")
LONG_OF = {"a": "A", "i": "I", "u": "U", "e": "E", "o": "O"}

# Two-letter consonant digraphs that map to a single Tamil consonant.
DIGRAPHS: dict[str, str] = {
    "zh": LLLA, "th": TA, "dh": TA, "ch": CA, "sh": SSA, "gn": NYA,
    "kh": KA, "gh": KA, "bh": PA, "ph": PA, "jh": JA,
}

# Single Latin letters (after normalisation) -> Tamil consonant. t/d/n are context dependent
# and handled separately.
SINGLES: dict[str, str] = {
    "k": KA, "g": KA, "c": KA, "q": KA,
    "s": CA, "S": SA, "j": JA, "h": HA,
    "T": TTA, "D": TTA, "N": NNA, "R": RRA, "L": LLA,
    "p": PA, "b": PA, "f": PA,
    "m": MA, "y": YA, "r": RA, "l": LA, "z": LLLA, "v": VA, "w": VA,
}

# Capital letters that carry meaning; every other capital is lower-cased.
MEANINGFUL_CAPS = frozenset("AIUEONRLS")

TokenKind = Literal["C", "V", "X"]


@dataclass(frozen=True)
class Token:
    kind: TokenKind  # C = consonant, V = vowel, X = raw passthrough
    value: str  # Tamil base consonant, canonical vowel key, or raw character
    src: str  # Latin text that produced this token (used for alternates)


def _normalise(word: str) -> str:
    """Lower-case letters whose capital form has no special meaning.

    An ALL-CAPS word (e.g. typed with Caps Lock) is lower-cased entirely.
    """
    if len(word) > 1 and word.isupper():
        return word.lower()
    return "".join(ch if ch in MEANINGFUL_CAPS else ch.lower() for ch in word)


def _match_vowel(s: str, i: int) -> tuple[int, str] | None:
    for pattern, key in VOWEL_PATTERNS:
        if s.startswith(pattern, i):
            return len(pattern), key
    return None


def _is_vowel_at(s: str, i: int) -> bool:
    return i < len(s) and s[i] in VOWEL_CHARS


def _match_consonant(
    s: str, i: int, at_start: bool, prev: Token | None
) -> tuple[int, list[str]] | None:
    """Longest-match consonant lookup at ``s[i]``. Returns (chars consumed, consonants)."""

    def starts(p: str) -> bool:
        return s.startswith(p, i)

    # --- 4-letter patterns
    if starts("thth") or starts("dhdh"):
        return 4, [TA, TA]
    if starts("chch"):
        return 4, [CA, CA]
    # --- 3-letter patterns
    if starts("ksh"):
        return 3, [KA, SSA]
    if starts("nth") or starts("ndh"):  # intha -> இந்த, vandhaan -> வந்தான்
        return 3, [NA, TA]
    if starts("ndr"):  # nandri -> நன்றி
        return 3, [NNNA, RRA]
    if starts("nch"):  # panchu -> பஞ்சு
        return 3, [NYA, CA]
    if starts("tth") or starts("ddh"):
        return 3, [TA, TA]
    if starts("cch") or starts("tch"):
        return 3, [CA, CA]
    # --- 2-letter patterns
    if starts("ng"):
        # ங is almost always followed by க in Tamil: singam -> சிங்கம்
        return (2, [NGA, KA]) if _is_vowel_at(s, i + 2) else (2, [NGA])
    if starts("nk"):
        return 2, [NGA, KA]
    if starts("nj"):
        # ஞ at word start (njaanam); mid-word it is nearly always ஞ்ச (manjal -> மஞ்சள்)
        return (2, [NYA]) if at_start else (2, [NYA, CA])
    if starts("nr"):
        return 2, [NNNA, RRA]
    if starts("nn") and not at_start:
        # Heuristic: after a short "a" the doubled nasal is usually ண்ண (thanni, kannu,
        # panna); after other vowels usually ன்ன (ennai, unnai, innum).
        if prev is not None and prev.kind == "V" and prev.value == "a":
            return 2, [NNA, NNA]
        return 2, [NNNA, NNNA]
    if (starts("nd") or starts("nt")) and not at_start:
        return 2, [NNA, TTA]  # vendaam -> வேண்டாம், kandu -> கண்டு
    if starts("tr"):
        # English-style word-initial "tr" (train) vs Tamil mid-word ற்ற (kaatru, vetri)
        return (2, [TTA, RA]) if at_start else (2, [RRA, RRA])
    if starts("rr"):
        return 2, [RRA, RRA]
    two = s[i : i + 2]
    if two in DIGRAPHS:
        return 2, [DIGRAPHS[two]]
    # --- single letters
    ch = s[i]
    if ch == "t" or ch == "d":
        return 1, [TA if at_start else TTA]
    if ch == "n":
        return 1, [NA if at_start else NNNA]
    if ch == "x":
        return 1, [KA, SA]
    if ch in SINGLES:
        return 1, [SINGLES[ch]]
    return None


def tokenize(word: str) -> list[Token]:
    """Split a single Thanglish word into consonant / vowel / raw tokens."""
    s = _normalise(word)
    tokens: list[Token] = []
    i = 0
    n = len(s)
    while i < n:
        prev = tokens[-1] if tokens else None
        at_start = prev is None or prev.kind == "X"

        vowel = _match_vowel(s, i)
        if vowel is not None:
            length, key = vowel
            if prev is not None and prev.kind == "V":
                # Two vowels in a row: Tamil inserts a glide consonant.
                if key == "i" and i + length == n:
                    # trailing "i" after a vowel: naai -> நாய், vaai -> வாய், poi -> பொய்
                    tokens.append(Token("C", YA, "i"))
                    i += length
                    continue
                if prev.value in ("i", "I", "e", "E", "ai"):
                    tokens.append(Token("C", YA, ""))  # theriala -> தெரியல
                elif prev.value in ("u", "U", "o", "O"):
                    tokens.append(Token("C", VA, ""))  # poa -> பொவ
            tokens.append(Token("V", key, s[i : i + length]))
            i += length
            continue

        consonant = _match_consonant(s, i, at_start, prev)
        if consonant is not None:
            length, letters = consonant
            src = s[i : i + length]
            tokens.extend(Token("C", letter, src) for letter in letters)
            i += length
            continue

        tokens.append(Token("X", s[i], s[i]))
        i += 1
    return tokens


def render(tokens: list[Token]) -> str:
    """Turn a token list into Tamil script."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.kind == "C":
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            if nxt is not None and nxt.kind == "V":
                out.append(tok.value + VOWELS[nxt.value][1])
                i += 2
                continue
            out.append(tok.value + PULLI)
        elif tok.kind == "V":
            out.append(VOWELS[tok.value][0])
        else:
            out.append(tok.value)
        i += 1
    return "".join(out)


# --- alternates ---------------------------------------------------------------------------


def _swap(tokens: list[Token], src: str, dst: str) -> list[Token] | None:
    """Replace every non-initial consonant ``src`` with ``dst``. None if nothing changed."""
    changed = False
    out: list[Token] = []
    for idx, tok in enumerate(tokens):
        if idx > 0 and tok.kind == "C" and tok.value == src:
            out.append(replace(tok, value=dst))
            changed = True
        else:
            out.append(tok)
    return out if changed else None


def _final_long_a(tokens: list[Token]) -> list[Token] | None:
    """amma -> அம்மா: a word-final short 'a' is often meant as ா."""
    if len(tokens) >= 2 and tokens[-1].kind == "V" and tokens[-1].value == "a" and tokens[-2].kind == "C":
        return tokens[:-1] + [replace(tokens[-1], value="A")]
    return None


def _first_vowel_variant(tokens: list[Token]) -> list[Token] | None:
    """kadhal -> காதல், veedu -> வேடு: toggle the length/quality of the first vowel."""
    for idx, tok in enumerate(tokens):
        if tok.kind != "V":
            continue
        if tok.src == "ee":
            new = "E"
        elif tok.src == "oo":
            new = "O"
        elif tok.value in LONG_OF:
            new = LONG_OF[tok.value]
        else:
            return None
        return tokens[:idx] + [replace(tok, value=new)] + tokens[idx + 1 :]
    return None


def alternates(tokens: list[Token]) -> list[list[Token]]:
    """Plausible re-spellings, most likely first."""
    candidates: list[list[Token] | None] = [
        _final_long_a(tokens),
        _swap(tokens, NNNA, NNA),
        _swap(tokens, NNA, NNNA),
        _first_vowel_variant(tokens),
        _swap(tokens, LA, LLA),
        _swap(tokens, LLA, LA),
        _swap(tokens, LLLA, LLA),
        _swap(tokens, RA, RRA),
        _swap(tokens, RRA, RA),
        _swap(tokens, LA, LLLA),
    ]
    return [c for c in candidates if c is not None]


class RuleEngine(Engine):
    """Offline Thanglish -> Tamil converter. Never raises, never touches the network."""

    name = "rules"

    def __init__(self, max_results: int = 5) -> None:
        self.max_results = max_results

    def transliterate(self, text: str) -> str:
        """Best single conversion of ``text`` (each whitespace-separated word separately)."""
        return " ".join(render(tokenize(w)) for w in text.split())

    def suggest(self, text: str) -> list[str]:
        words = text.split()
        if not words:
            return []
        if len(words) > 1:
            return [self.transliterate(text)]
        tokens = tokenize(words[0])
        results: list[str] = []
        for candidate in [tokens, *alternates(tokens)]:
            rendered = render(candidate)
            if rendered not in results:
                results.append(rendered)
            if len(results) >= self.max_results:
                break
        return results

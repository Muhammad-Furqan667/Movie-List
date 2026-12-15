"""Text preprocessing: turn raw strings into lists of clean tokens.

Two kinds of tokens are produced:

* free text (overview, tagline, keywords) -> lower-cased words with stop-words
  removed and plurals folded ("heists" and "heist" become one feature);
* names (genres, directors, actors) -> one token per name, so "Tom Hanks" is a
  single feature instead of two unrelated words.
"""

from __future__ import annotations

import re
import unicodedata

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# English stop-words plus words that say nothing about *which* movie it is.
STOPWORDS = frozenset(ENGLISH_STOP_WORDS) | {
    "film", "movie", "story", "life", "come", "find", "get", "make", "take", "tell",
    "become", "back", "time", "year", "day", "way", "new", "old", "goe",
}

_WORD = re.compile(r"[a-z0-9]+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def light_stem(word: str) -> str:
    """Fold simple English plurals. Deliberately tiny and predictable."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize_text(text: str | None) -> list[str]:
    """Lower-case, split on non-alphanumerics, drop stop-words/numbers/1-2 letter words."""
    if not text:
        return []
    tokens = []
    for word in _WORD.findall(strip_accents(str(text)).lower()):
        if len(word) < 3 or word.isdigit() or word in STOPWORDS:
            continue
        stem = light_stem(word)
        if stem not in STOPWORDS:  # "comes" -> "come" is a stop-word too
            tokens.append(stem)
    return tokens


def name_token(name: str | None) -> str:
    """'Christopher Nolan' -> 'christophernolan'; 'Sci-Fi' -> 'scifi'."""
    if not name:
        return ""
    return _NON_ALNUM.sub("", strip_accents(str(name)).lower())


def name_tokens(names: list[str]) -> list[str]:
    seen, out = set(), []
    for name in names:
        token = name_token(name)
        if token and token not in seen:
            seen.add(token)
            out.append(token)
    return out


def split_names(value: str | None, sep: str = "|") -> list[str]:
    if not value:
        return []
    return [part.strip() for part in str(value).split(sep) if part.strip()]

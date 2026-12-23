"""Which books share a cover (used by the models, so it imports nothing of ours)."""

import hashlib
import re
import unicodedata


def normalize(text: str) -> str:
    """Lower case letters and digits only: no accents, Hebrew vowel points or punctuation."""
    text = "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    ).casefold()
    text = re.sub(r"['\"’‘`´׳״]", "", text)  # O'Brien, ג'ורג'
    return " ".join(re.findall(r"[^\W_]+", text))


def cover_key(title: str, author: str) -> str:
    """The same book, however it's typed, has the same key: one lookup, one picture."""
    return hashlib.sha256(f"{normalize(title)}|{normalize(author)}".encode()).hexdigest()

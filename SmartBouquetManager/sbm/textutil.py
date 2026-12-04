"""Shared text normalisation."""
import unicodedata


def norm(value: str) -> str:
    """Case/punctuation-insensitive key. '+' is kept: 'ORF 1' and 'ORF 1+' differ."""
    folded = unicodedata.normalize("NFKC", value or "").casefold()
    return "".join(c for c in folded if c.isalnum() or c == "+")


def contains(text: str, query: str) -> bool:
    """Search like norm(), without inventing words: "uhd" must not match "Doku HD".

    A hit lies inside one word, or starts at a word boundary and spans following words.
    """
    wanted = norm(query)
    words = [w for w in (norm(part) for part in (text or "").split()) if w]
    return not wanted or any(wanted in word or "".join(words[i:]).startswith(wanted) for i, word in enumerate(words))

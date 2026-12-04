"""Shared text normalisation."""
import unicodedata


def norm(value: str) -> str:
    """Case/punctuation-insensitive key. '+' is kept: 'ORF 1' and 'ORF 1+' differ."""
    folded = unicodedata.normalize("NFKC", value or "").casefold()
    return "".join(c for c in folded if c.isalnum() or c == "+")

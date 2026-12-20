"""Ephemeral project suggestions derived only from local chat titles."""

import re
from collections import Counter

_STOP = set(
    """
and are can for from how into my the this that what with your you about new chat
auf aus bei das dem den der des die ein eine einer einen einem für ich im ist mit
mein meine nach nicht oder und von wie zum zur über was kann bitte erstellen
""".split()
)


def suggest_title(chats):
    """Prefer a repeated phrase, then shared keywords, then a short actual title."""
    titles = []
    words = Counter()
    pairs = Counter()
    labels = {}
    for chat in chats:
        title = " ".join((chat.get("title") or "").split())
        if not title.isprintable() or title.casefold() in {
            "",
            "ohne titel",
            "untitled",
            "new chat",
            "neuer chat",
        }:
            continue
        titles.append(title)
        tokens = []
        for word in re.findall(r"[^\W_]+(?:[-.][^\W_]+)*", title):
            key = word.casefold()
            if key in _STOP or word.isnumeric() or not 2 <= len(word) <= 24:
                tokens.append(None)
                continue
            labels.setdefault(key, word)
            tokens.append(key)
        words.update(dict.fromkeys((w for w in tokens if w), 1))
        pairs.update(
            dict.fromkeys(
                (
                    (a, b)
                    for a, b in zip(tokens, tokens[1:], strict=False)
                    if a and b and a != b
                ),
                1,
            )
        )
    if not titles:
        return ""
    if pairs:
        (a, b), hits = pairs.most_common(1)[0]
        if hits >= 2 and hits * 2 >= max(words.values()):
            return f"{labels[a]} {labels[b]}"
    shared = [labels[w] for w, hits in words.most_common(2) if hits >= 2]
    if shared:
        return " · ".join(shared)
    title = min(titles, key=lambda s: (len(s) < 5, len(s)))
    if len(title) <= 44:
        return title
    return title[:44].rsplit(" ", 1)[0] + "…"

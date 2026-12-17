"""Finding a library game among a service's games. Only same-name matches are made automatically; for
the rest the user picks from a list sorted by `similarity`."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Iterable, Optional

from app.models.trophies import Title
from app.services.igdb import _base, _words


def normal(name: str) -> str:
    name = re.sub(r"[™®©]", " ", name).replace("&", " and ")
    words = _words(name)
    words = re.sub(r"\b(?:ps[345]|ps ?vita|playstation ?[345])(?: (?:and )?(?:ps[345]|ps ?vita))*$", "", words).strip()
    words = re.sub(r" (?:trophies|trophy set|trophy)$", "", words)
    return " ".join(w for w in words.split() if w != "the")


def _names(title: str) -> list[str]:
    """RetroAchievements titles can list alternatives ("Rockman | Mega Man") and have tags for what isn't
    the game itself ("~Hack~ ...", "... [Subset - Bonus]")."""
    if title.startswith("~") or "[Subset" in title:
        return []
    return [normal(part) for part in title.split("|")]


def find(names: Iterable[str], options: list[Title]) -> Optional[Title]:
    """The option with one of these names: exactly, else ignoring "Remastered", "... Edition" and the like.
    If several fit (regional versions), the one used last."""
    wanted = {normal(n) for n in names} - {""}
    for simplify in (lambda n: n, _base):
        targets = {simplify(n) for n in wanted}
        hits = [o for o in options if any(simplify(n) in targets for n in _names(o.name))]
        if hits:
            return max(hits, key=lambda o: o.activity)
    return None


def similarity(query: str, title: str) -> float:
    q, t = normal(query), normal(title)
    return SequenceMatcher(None, q, t).ratio() + (1 if q and q in t else 0)

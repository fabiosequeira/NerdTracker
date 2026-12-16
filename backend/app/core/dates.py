"""Release dates.

Every media type stores ``release_date`` as an ISO string: ``YYYY-MM-DD`` when the source knows
the day, ``YYYY-MM`` / ``YYYY`` when it only knows that much (never padded to a precision the data
doesn't have). The home page sorts on it, so a January release no longer ties with a December one.

An empty string means "looked it up, the source has no date" so the backfill doesn't retry forever.
"""
import re
import time
from typing import Optional

_ISO = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?")


def clean_iso(value: Optional[str]) -> Optional[str]:
    """'2019-04-05', '2019-04-05T00:00:00Z', '2019' -> the date part; junk / '' -> None."""
    if not value or not isinstance(value, str):
        return None
    m = _ISO.match(value.strip())
    if not m or m.group(1) == "0000":
        return None
    y, mo, d = m.groups()
    if mo in (None, "00"):
        return y
    if d in (None, "00"):
        return f"{y}-{mo}"
    return f"{y}-{mo}-{d}"


def from_parts(year: Optional[int], month: Optional[int] = None, day: Optional[int] = None) -> Optional[str]:
    """AniList-style {year, month, day} (any of them may be null)."""
    if not year:
        return None
    if not month:
        return f"{year:04d}"
    if not day:
        return f"{year:04d}-{month:02d}"
    return f"{year:04d}-{month:02d}-{day:02d}"


def from_unix(ts: Optional[int]) -> Optional[str]:
    """IGDB first_release_date (unix seconds, UTC)."""
    if ts is None:
        return None
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(int(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return None

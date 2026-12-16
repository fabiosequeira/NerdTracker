"""Where a game can have been played, and which achievements that implies.

The user is asked "where did you play it?", never "which trophy system?": the answer to the first
gives the second. A PS4 copy means PSN trophies, a SNES game means RetroAchievements.

A game stores the keys (`Game.played_on`, e.g. ["ps4", "ra:snes"]). Keys are permanent: labels may
change, keys may not. No achievements service is connected yet; `achievements` and `ra_console_id`
(RetroAchievements' own console number) are here for when one is.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from fastapi import HTTPException


@dataclass(frozen=True)
class System:
    key: str
    label: str
    group: str  # "native" | "retro" | "other": the sections of the picker
    achievements: Optional[str]  # "steam" | "epic" | "psn" | "retroachievements" | None
    igdb_platforms: frozenset[int] = frozenset()  # IGDB platform ids this system covers
    ra_console_id: Optional[int] = None


def _native(key: str, label: str, achievements: str, *igdb: int) -> System:
    return System(key, label, "native", achievements, frozenset(igdb))


def _retro(key: str, label: str, ra_console_id: int, *igdb: int) -> System:
    return System(f"ra:{key}", label, "retro", "retroachievements", frozenset(igdb), ra_console_id)


SYSTEMS: tuple[System, ...] = (
    _native("steam", "Steam (PC)", "steam", 6, 14, 3, 163),
    _native("epic", "Epic Games (PC)", "epic", 6, 14),
    _native("ps5", "PS5", "psn", 167, 390),
    _native("ps4", "PS4", "psn", 48, 165),
    _native("ps3", "PS3", "psn", 9),
    _native("psvita", "PS Vita", "psn", 46),
    # Sony
    _retro("ps1", "PlayStation", 12, 7),
    _retro("ps2", "PlayStation 2", 21, 8),
    _retro("psp", "PSP", 41, 38),
    # Nintendo
    _retro("nes", "NES / Famicom", 7, 18, 99),
    _retro("fds", "Famicom Disk System", 81, 51),
    _retro("snes", "SNES / Super Famicom", 3, 19, 58),
    _retro("n64", "Nintendo 64", 2, 4, 416),
    _retro("gamecube", "GameCube", 16, 21),
    _retro("wii", "Wii", 19, 5),
    _retro("gb", "Game Boy", 4, 33),
    _retro("gbc", "Game Boy Color", 6, 22),
    _retro("gba", "Game Boy Advance", 5, 24),
    _retro("nds", "Nintendo DS", 18, 20),
    _retro("dsi", "Nintendo DSi", 78, 159),
    _retro("virtualboy", "Virtual Boy", 28, 87),
    _retro("pokemini", "Pokémon Mini", 24, 166),
    # Sega
    _retro("megadrive", "Mega Drive / Genesis", 1, 29),
    _retro("segacd", "Sega CD", 9, 78, 482),
    _retro("32x", "Sega 32X", 10, 30),
    _retro("saturn", "Saturn", 39, 32),
    _retro("dreamcast", "Dreamcast", 40, 23),
    _retro("mastersystem", "Master System", 11, 64),
    _retro("gamegear", "Game Gear", 15, 35),
    _retro("sg1000", "SG-1000", 33, 84),
    # everything else
    _retro("arcade", "Arcade", 27, 52, 79, 80, 135),
    _retro("neogeocd", "Neo Geo CD", 56, 136),
    _retro("ngp", "Neo Geo Pocket / Color", 14, 119, 120),
    _retro("pcengine", "PC Engine / TurboGrafx-16", 8, 86, 128),
    _retro("pcenginecd", "PC Engine CD", 76, 150),
    _retro("pcfx", "PC-FX", 49, 274),
    _retro("3do", "3DO", 43, 50),
    _retro("jaguar", "Atari Jaguar", 17, 62),
    _retro("jaguarcd", "Atari Jaguar CD", 77, 410),
    _retro("lynx", "Atari Lynx", 13, 61),
    _retro("atari2600", "Atari 2600", 25, 59),
    _retro("atari7800", "Atari 7800", 51, 60),
    _retro("wonderswan", "WonderSwan / Color", 53, 57, 123),
    _retro("msx", "MSX", 29, 27, 53),
    _retro("amstradcpc", "Amstrad CPC", 37, 25),
    _retro("apple2", "Apple II", 38, 75),
    _retro("pc8800", "PC-8000 / PC-8800", 47, 125),
    _retro("colecovision", "ColecoVision", 44, 68),
    _retro("intellivision", "Intellivision", 45, 67),
    _retro("vectrex", "Vectrex", 46, 70),
    _retro("odyssey2", "Magnavox Odyssey 2", 23, 133),
    _retro("channelf", "Fairchild Channel F", 57, 127),
    _retro("supervision", "Watara Supervision", 63, 415),
    _retro("megaduck", "Mega Duck", 69, 408),
    _retro("arduboy", "Arduboy", 71, 438),
    _retro("uzebox", "Uzebox", 80, 504),
    _retro("arcadia", "Arcadia 2001", 73, 473),
    _retro("vc4000", "VC 4000", 74, 138),
    _retro("elektor", "Elektor TV Games Computer", 75, 505),
    # Xbox, Switch, GOG, mobile, DOS...
    System("other", "Somewhere else", "other", None),
)
_KEYS = {s.key for s in SYSTEMS}


def public_systems() -> list[dict]:
    return [{"key": s.key, "label": s.label, "group": s.group, "achievements": s.achievements} for s in SYSTEMS]


def suggest(igdb_platform_ids: Iterable[int]) -> list[str]:
    """Keys of the systems a game with these IGDB platforms came out on."""
    ids = set(igdb_platform_ids)
    return [s.key for s in SYSTEMS if s.igdb_platforms & ids]


def clean_systems(keys: Iterable[str]) -> list[str]:
    """Validated, without duplicates, in catalogue order. 422 for a key that doesn't exist."""
    wanted = set(keys)
    unknown = wanted - _KEYS
    if unknown:
        raise HTTPException(422, f"Unknown platform: {', '.join(sorted(unknown))}")
    return [s.key for s in SYSTEMS if s.key in wanted]

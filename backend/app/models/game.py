from beanie import PydanticObjectId
from pymongo import IndexModel
from beanie import Document
from pydantic import BaseModel
from typing import Optional, List

class Trophy(BaseModel):
    name: str
    description: Optional[str] = None
    type: str  # "platinum", "gold", "silver", "bronze"
    order: int
    unlocked: bool = False
    date_unlocked: Optional[str] = None  # ISO format

class TrophyLink(BaseModel):
    """Which of a service's games this one is, for one of the platforms it was played on."""
    system: str  # key from app/core/game_systems.py
    set_id: Optional[str] = None  # None = the user said there are no trophies for it
    name: str = ""  # as the service calls it
    manual: bool = False  # chosen by the user

class Game(Document):
    owner_id: Optional[PydanticObjectId] = None  # the user whose library this is
    igdb_id: int
    title: str
    year: Optional[int] = None
    release_date: Optional[str] = None  # 'YYYY-MM-DD' (or 'YYYY-MM' / 'YYYY'); '' = source has none
    genres: list[str] = []
    game_modes: list[str] = []
    rating: Optional[float] = None
    popularity: Optional[float] = None
    rating_count: Optional[int] = None
    aggregated_rating: Optional[float] = None
    aggregated_rating_count: Optional[int] = None
    cover: Optional[str] = "https://upload.wikimedia.org/wikipedia/commons/6/65/No-Image-Placeholder.svg"
    screenshots: list[str] = []
    artworks: list[str] = []
    websites: list[str] = []
    platforms: list[str] = []
    dlcs: list[str] = []
    expansions: list[str] = []
    remakes: list[str] = []
    remasters: list[str] = []
    bundles: list[str] = []
    involved_companies: list[str] = []
    summary: Optional[str] = None
    storyline: Optional[str] = None 
    trophies: List[Trophy] = []
    # Where the user played it: keys from app/core/game_systems.py. Empty = not answered yet.
    played_on: list[str] = []
    trophy_links: List[TrophyLink] = []  # the trophies themselves: app/models/trophies.py
    class Settings:
        name = "games"
        indexes = ["igdb_id", "owner_id", IndexModel([("owner_id", 1), ("igdb_id", 1)])]

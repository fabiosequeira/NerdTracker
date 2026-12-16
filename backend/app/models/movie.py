from beanie import PydanticObjectId
from pymongo import IndexModel
from beanie import Document
from typing import Optional, List, Dict

class Movie(Document):
    owner_id: Optional[PydanticObjectId] = None  # the user whose library this is
    title: str
    year: Optional[int] = None
    release_date: Optional[str] = None  # 'YYYY-MM-DD' (or 'YYYY-MM' / 'YYYY'); '' = source has none
    genres: List[str] = []
    rating: Optional[float] = None
    rating_count: Optional[int] = None
    overview: Optional[str] = None
    runtime: Optional[int] = None
    backdrop: Optional[str] = None
    videos: List[Dict] = []  # {name, key, site, type}
    images: List[str] = []   # URLs of images
    popularity: Optional[float] = None
    adult: Optional[bool] = None
    imdb_id: Optional[str] = None
    tmdb_id: Optional[int] = None
    poster: Optional[str] = "https://upload.wikimedia.org/wikipedia/commons/6/65/No-Image-Placeholder.svg"

    class Settings:
        name = "movies"
        indexes = ["tmdb_id", "owner_id", IndexModel([("owner_id", 1), ("tmdb_id", 1)])]

from beanie import PydanticObjectId
from pymongo import IndexModel
from beanie import Document
from typing import Optional, List, Dict

class Comic(Document):
    owner_id: Optional[PydanticObjectId] = None  # the user whose library this is
    comicvine_id: Optional[int] = None
    title: str
    year: Optional[int] = None
    release_date: Optional[str] = None  # 'YYYY-MM-DD' (or 'YYYY-MM' / 'YYYY'); '' = source has none
    publisher: Optional[str] = None
    poster: Optional[str] = "https://upload.wikimedia.org/wikipedia/commons/6/65/No-Image-Placeholder.svg"
    count_of_issues: Optional[int] = None
    summary: Optional[str] = None
    site_detail_url: Optional[str] = None
    api_detail_url: Optional[str] = None
    
    class Settings:
        name = "comics"
        indexes = ["comicvine_id", "owner_id", IndexModel([("owner_id", 1), ("comicvine_id", 1)])]
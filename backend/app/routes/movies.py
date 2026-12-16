from fastapi import APIRouter, HTTPException
from beanie import PydanticObjectId
from app.models.movie import Movie
from app.core.http import get_client
from fastapi import Depends
from app.core.listing import list_documents
from app.core.auth import current_user
from app.models.user import User
from app.core.dates import clean_iso
import os
from dotenv import load_dotenv
load_dotenv()

router = APIRouter(prefix="/movies", tags=["movies"])
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
if not TMDB_API_KEY:
    raise ValueError("TMDB_API_KEY is not set in environment")


# Fields the grid doesn't need; omitted from the list by default (use ?full=true for everything).
LIST_EXCLUDE = ("overview", "backdrop", "videos", "images")


@router.get("/", response_model=list[Movie])
async def list_movies(full: bool = False, user: User = Depends(current_user)):
    return await list_documents(Movie, LIST_EXCLUDE, full, owner_id=user.id)


@router.post("/", response_model=Movie)
async def add_movie(tmdb_id: int, user: User = Depends(current_user)):
    
    #check for existing movie
    existing = await Movie.find_one({"owner_id": user.id, "tmdb_id": tmdb_id})
    if existing:
        raise HTTPException(status_code=400, detail="Movie already exists")
    
    url = f"https://api.themoviedb.org/3/movie/{tmdb_id}"
    params = {
        "api_key": TMDB_API_KEY,
        "language": "en-US",
        "append_to_response": "videos,images",
        "include_image_language": "en,null"
    }

    client = get_client()
    resp = await client.get(url, params=params)
    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail="TMDb request failed")
    details = resp.json()

    payload = {
        "title": details.get("title"),
        "year": int(details["release_date"][:4]) if details.get("release_date") else None,
        "release_date": clean_iso(details.get("release_date")) or "",
        "genres": [g["name"] for g in details.get("genres", [])],
        "rating": round(details.get("vote_average", 0), 1) if details.get("vote_average") is not None else None,
        "rating_count": details.get("vote_count"),
        "overview": details.get("overview"),
        "runtime": details.get("runtime"),
        "backdrop": f"https://image.tmdb.org/t/p/original{details['backdrop_path']}" if details.get("backdrop_path") else None,
        "videos": [
            {"name": v["name"], "key": v["key"], "site": v["site"], "type": v["type"]}
            for v in details.get("videos", {}).get("results", [])[:6]
        ],
        "images": [
            f"https://image.tmdb.org/t/p/original{i['file_path']}"
            for i in details.get("images", {}).get("backdrops", [])[:12]
        ],
        "popularity": details.get("popularity"),
        "adult": details.get("adult"),
        "imdb_id": details.get("imdb_id"),
        "tmdb_id": details.get("id"),
        "poster": f"https://image.tmdb.org/t/p/w780{details['poster_path']}" if details.get("poster_path") else None
    }

    movie = Movie(**payload, owner_id=user.id)
    await movie.insert()
    return movie


@router.delete("/{movie_id}")
async def delete_movie(movie_id: PydanticObjectId, user: User = Depends(current_user)):
    movie = await Movie.find_one({"_id": movie_id, "owner_id": user.id})
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    await movie.delete()
    return {"message": f"Movie {movie.title} deleted ✅"}


@router.get("/{movie_id}", response_model=Movie)
async def get_movie(movie_id: PydanticObjectId, user: User = Depends(current_user)):
    movie = await Movie.find_one({"_id": movie_id, "owner_id": user.id})
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    return movie

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.ai.chain import Chain
from app.config import Config
from app.deps.ai import get_chain
from app.schemas import CommunityPostRequest, CommunityPostResponse

community_router = APIRouter(prefix="/community", tags=["Community"])

@community_router.post("", response_model=CommunityPostResponse, status_code=201)
def add_post(post: CommunityPostRequest, chain: Chain = Depends(get_chain)):
    return chain.add_community_post(post.text.strip(), post.airport.upper(), post.user_uuid)

@community_router.get("", response_model=list[CommunityPostResponse], status_code=200)
def get_posts(airport: Optional[str] = Query(default=None, pattern=r"^[A-Za-z]{3}$"),
              limit: int = Query(default=50, ge=1, le=200),
              max_age_hours: float = Query(default=Config.COMMUNITY_MAX_AGE_HOURS, gt=0, le=168),
              chain: Chain = Depends(get_chain)):
    # Old reports are hidden by default: the board shows what is true now
    return chain.get_community_posts(airport=airport.upper() if airport else None,
                                     max_age_hours=max_age_hours, limit=limit)

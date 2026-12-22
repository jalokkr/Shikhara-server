from fastapi import APIRouter

from app.api.v1 import auth, events, groups, health, public, regions, spots, sync, trips

api_router = APIRouter(prefix="/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(regions.router)
api_router.include_router(sync.router)
api_router.include_router(events.router)
api_router.include_router(spots.router)
api_router.include_router(trips.router)
api_router.include_router(groups.router)
api_router.include_router(public.router)

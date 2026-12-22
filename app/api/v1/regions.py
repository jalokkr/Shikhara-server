from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import Settings, get_settings
from app.schemas.region import RegionManifest, RegionSummary
from app.services.regions import build_region_manifest, list_regions

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("", response_model=list[RegionSummary])
def get_regions() -> list[RegionSummary]:
    return list_regions()


@router.get("/{region_id}/manifest", response_model=RegionManifest)
def get_region_manifest(
    region_id: str,
    settings: Settings = Depends(get_settings),
) -> RegionManifest:
    manifest = build_region_manifest(region_id, settings)
    if manifest is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Region '{region_id}' not found",
        )
    return manifest

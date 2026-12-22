from pathlib import Path

from app.core.config import Settings
from app.schemas.region import RegionFile, RegionManifest, RegionSummary

SAMPLE_REGIONS: dict[str, RegionSummary] = {
    "sample-valley": RegionSummary(
        id="sample-valley",
        name="Triund Sample Valley (Dharamshala)",
        bbox=[76.28, 32.22, 76.38, 32.28],
        version="1.0.0",
        description="Sample trail corridor with GPX route and metadata pack for Milestone 1 testing.",
    ),
}


def list_regions() -> list[RegionSummary]:
    return list(SAMPLE_REGIONS.values())


def get_region(region_id: str) -> RegionSummary | None:
    return SAMPLE_REGIONS.get(region_id)


def build_region_manifest(region_id: str, settings: Settings) -> RegionManifest | None:
    region = get_region(region_id)
    if region is None:
        return None
    pack_dir = Path(settings.static_packs_dir) / region_id
    files: list[RegionFile] = []
    if pack_dir.exists() and pack_dir.is_dir():
        base = settings.public_base_url.rstrip("/")
        for path in sorted(pack_dir.iterdir()):
            if path.is_file():
                files.append(
                    RegionFile(
                        name=path.name,
                        url=f"{base}/static/packs/{region_id}/{path.name}",
                        bytes=path.stat().st_size,
                    )
                )
    return RegionManifest(version=region.version, files=files)

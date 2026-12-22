from pydantic import BaseModel


class RegionSummary(BaseModel):
    id: str
    name: str
    bbox: list[float]  # [min_lon, min_lat, max_lon, max_lat]
    version: str
    description: str


class RegionFile(BaseModel):
    name: str
    url: str
    bytes: int


class RegionManifest(BaseModel):
    version: str
    files: list[RegionFile]

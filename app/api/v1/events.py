from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.event import Event
from app.models.user import User

router = APIRouter(prefix="/events", tags=["events"])

ALLOWED_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@router.post("/{event_id}/photo")
async def upload_event_photo(
    event_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str | int]:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found",
        )
    if event.author_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the report author can upload its photo",
        )

    content_type = (file.content_type or "").lower()
    ext = ALLOWED_CONTENT_TYPES.get(content_type)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only JPEG, PNG, and WebP images are supported",
        )

    data = await file.read(settings.max_photo_bytes + 1)
    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    if len(data) > settings.max_photo_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Photo exceeds maximum size of {settings.max_photo_bytes} bytes",
        )

    photos_dir = Path(settings.static_media_dir) / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{event_id}{ext}"
    dest = photos_dir / filename
    dest.write_bytes(data)

    base = settings.public_base_url.rstrip("/")
    photo_url = f"{base}/static/media/photos/{filename}"

    payload = dict(event.payload or {})
    payload["photo_url"] = photo_url
    event.payload = payload
    db.add(event)
    db.commit()

    return {
        "event_id": str(event_id),
        "photo_url": photo_url,
        "bytes": len(data),
    }

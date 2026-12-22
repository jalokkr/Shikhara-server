from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    OtpRequest,
    OtpRequestResponse,
    OtpVerifyRequest,
    TokenResponse,
    UserSummary,
)
from app.services.otp import get_otp_sender

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_phone(phone: str) -> str:
    return phone.strip().replace(" ", "")


@router.post("/otp/request", response_model=OtpRequestResponse)
def request_otp(
    body: OtpRequest,
    settings: Settings = Depends(get_settings),
) -> OtpRequestResponse:
    phone = _normalize_phone(body.phone)
    sender = get_otp_sender(settings)
    sender.send_otp(phone)
    message = (
        "OTP sent (dev mode: use configured DEV_OTP_CODE)"
        if settings.app_env == "dev"
        else "OTP sent"
    )
    return OtpRequestResponse(status="sent", message=message)


@router.post("/otp/verify", response_model=TokenResponse)
def verify_otp(
    body: OtpVerifyRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    phone = _normalize_phone(body.phone)
    sender = get_otp_sender(settings)
    if not sender.verify_otp(phone, body.otp):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP",
        )

    user = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
    if user is None:
        user = User(phone=phone)
        db.add(user)
        db.commit()
        db.refresh(user)

    token = create_access_token(user.id, user.phone, settings)
    return TokenResponse(
        access_token=token,
        user=UserSummary(id=user.id, phone=user.phone, display_name=user.display_name),
    )

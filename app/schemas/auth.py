from uuid import UUID

from pydantic import BaseModel, Field


class OtpRequest(BaseModel):
    phone: str = Field(..., min_length=6, max_length=32)


class OtpRequestResponse(BaseModel):
    status: str = "sent"
    message: str


class OtpVerifyRequest(BaseModel):
    phone: str = Field(..., min_length=6, max_length=32)
    otp: str = Field(..., min_length=4, max_length=10)


class UserSummary(BaseModel):
    id: UUID
    phone: str
    display_name: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary

import hmac
import logging
from abc import ABC, abstractmethod

from app.core.config import Settings

logger = logging.getLogger(__name__)


class OtpSender(ABC):
    @abstractmethod
    def send_otp(self, phone: str) -> None:
        """Send a one-time passcode to the given phone number."""

    @abstractmethod
    def verify_otp(self, phone: str, otp: str) -> bool:
        """Return True if the provided OTP is valid for phone."""


class DevConsoleOtpSender(OtpSender):
    """Development OTP sender that logs a fixed env-configured OTP."""

    def __init__(self, dev_otp_code: str) -> None:
        self.dev_otp_code = dev_otp_code

    def send_otp(self, phone: str) -> None:
        logger.info("[DEV OTP] Phone=%s OTP=%s", phone, self.dev_otp_code)
        print(f"[DEV OTP] To {phone}: use OTP {self.dev_otp_code}", flush=True)

    def verify_otp(self, phone: str, otp: str) -> bool:
        return hmac.compare_digest(otp.strip(), self.dev_otp_code)


class SmsGatewayOtpSender(OtpSender):
    """Placeholder for a production SMS OTP provider."""

    def send_otp(self, phone: str) -> None:
        raise NotImplementedError("TODO: integrate SMS gateway for production OTP delivery")

    def verify_otp(self, phone: str, otp: str) -> bool:
        raise NotImplementedError("TODO: verify hashed OTP stored with TTL in database or Redis")


def get_otp_sender(settings: Settings) -> OtpSender:
    if settings.app_env == "dev":
        if not settings.dev_otp_code:
            raise RuntimeError("DEV_OTP_CODE must be set when APP_ENV=dev")
        return DevConsoleOtpSender(settings.dev_otp_code)
    return SmsGatewayOtpSender()

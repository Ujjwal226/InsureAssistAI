import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    """SMTP email delivery service with safe fail-closed production behaviour."""

    def send_password_reset_email(self, to_email: str, reset_url: str) -> None:
        if not settings.SMTP_HOST:
            if settings.APP_ENV.lower() == "production":
                raise RuntimeError("SMTP is not configured for production email delivery.")
            logger.info("SMTP_HOST not configured; skipping password reset email in %s.", settings.APP_ENV)
            return

        msg = EmailMessage()
        msg["Subject"] = "InsureAssist AI — Password Reset"
        msg["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "noreply@insureassist.local"
        msg["To"] = to_email
        msg.set_content(
            "You requested a password reset for your InsureAssist AI account.\n\n"
            f"Reset your password here (valid for 30 minutes):\n{reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        )

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)

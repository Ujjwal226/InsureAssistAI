
import logging
from html import escape

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"

    def send_password_reset_email(
        self,
        recipient_email: str,
        reset_url: str,
    ) -> None:
        api_key = getattr(settings, "BREVO_API_KEY", None)

        if not api_key:
            raise RuntimeError("BREVO_API_KEY is not configured")

        sender_email = settings.SMTP_FROM_EMAIL

        safe_reset_url = escape(reset_url, quote=True)

        payload = {
            "sender": {
                "name": "InsureAssist AI",
                "email": sender_email,
            },
            "to": [{"email": recipient_email}],
            "subject": "Reset your InsureAssist AI password",
            "htmlContent": f"""
                <!DOCTYPE html>
                <html>
                <body>
                    <h2>Password Reset Request</h2>
                    <p>We received a request to reset your password.</p>
                    <p>
                        <a href="{safe_reset_url}">
                            Reset your password
                        </a>
                    </p>
                    <p>This link expires in 30 minutes.</p>
                    <p>If you did not request this, ignore this email.</p>
                </body>
                </html>
            """,
        }

        try:
            response = requests.post(
                self.BREVO_API_URL,
                headers={
                    "accept": "application/json",
                    "api-key": api_key,
                    "content-type": "application/json",
                },
                json=payload,
                timeout=15,
            )

            if response.status_code not in (200, 201, 202):
                logger.error(
                    "Brevo email request failed with HTTP %s",
                    response.status_code,
                )
                raise RuntimeError("Unable to send password reset email")

            logger.info("Password reset email accepted by Brevo")

        except requests.RequestException:
            logger.exception("Brevo email API connection failed")
            raise RuntimeError("Email service is temporarily unavailable")

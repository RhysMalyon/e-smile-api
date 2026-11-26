import logging
from email.message import EmailMessage

import aiosmtplib

from app.core.config import settings

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 10


async def send_email(to: str, subject: str, text: str, html: str) -> None:
    """Send a text + HTML email. Never raises: a failed email must not fail the request.

    With MAIL__ENABLED=False the email is logged instead of sent.
    """
    mail = settings.mail

    if not mail.enabled:
        logger.info("Mail disabled, not sending. To: %s | Subject: %s", to, subject)
        return

    try:
        message = EmailMessage()
        message["From"] = mail.user
        message["To"] = to
        message["Subject"] = subject
        message.set_content(text)
        message.add_alternative(html, subtype="html")

        await aiosmtplib.send(
            message,
            hostname=mail.host,
            port=mail.port,
            username=mail.user,
            password=mail.password,
            # Port is validated to be 465 (implicit TLS) or 587 (STARTTLS).
            use_tls=mail.port == 465,
            start_tls=mail.port == 587,
            timeout=SMTP_TIMEOUT_SECONDS,
        )

        logger.info("Email sent. To: %s | Subject: %s", to, subject)
    except Exception:
        logger.exception("Email sending failed. To: %s | Subject: %s", to, subject)

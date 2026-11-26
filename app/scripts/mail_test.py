"""Tests for booking notification emails. No DB and no real mail: aiosmtplib.send is patched."""

import asyncio
from datetime import datetime
from email.message import EmailMessage

import app.core.mail as mail_module
from app.appointments.notifications import (
    build_customer_confirmation,
    build_owner_notice,
    notify_booking,
)
from app.appointments.schemas import Appointment, BookedAppointment
from app.core.config import settings
from app.core.mail import send_email
from app.courses.schemas import Course
from app.customers.schemas import Customer

NOW = datetime(2026, 1, 1)
OWNER = "owner@example.com"


def make_booking(
    last_name="山田", first_name="太郎", tel="090-1234-5678", admin_notes=None
) -> BookedAppointment:
    return BookedAppointment(
        appointment=Appointment(
            id=1,
            course_id=1,
            customer_id=1,
            date=datetime(2031, 8, 1, 10),
            price_at_booking=5500,
            admin_notes=admin_notes,
            created_at=NOW,
            updated_at=NOW,
        ),
        course=Course(
            id=1,
            name="スタンダードコース",
            length=30,
            price=5500,
            is_active=True,
            created_at=NOW,
            updated_at=NOW,
        ),
        customer=Customer(
            id=1,
            email="customer@example.com",
            first_name=first_name,
            last_name=last_name,
            first_name_phonetic="タロウ",
            last_name_phonetic="ヤマダ",
            tel=tel,
            created_at=NOW,
            updated_at=NOW,
        ),
    )


class FakeSend:
    """Stands in for aiosmtplib.send, recording calls."""

    def __init__(self, fail_for: str | None = None):
        self.calls: list[tuple[EmailMessage, dict]] = []
        self.fail_for = fail_for

    async def __call__(self, message: EmailMessage, **kwargs):
        if self.fail_for and message["To"] == self.fail_for:
            raise ConnectionError("SMTP is down")
        self.calls.append((message, kwargs))


def configure(*, enabled=True, port=465, notification_email=OWNER):
    mail = settings.mail
    mail.enabled, mail.port, mail.notification_email = enabled, port, notification_email


async def main():
    mail = settings.mail
    original = (mail.enabled, mail.port, mail.notification_email)
    original_send = mail_module.aiosmtplib.send

    try:
        # --- Builders
        booking = make_booking(admin_notes="Phone differs <b>x</b>")
        customer_email = build_customer_confirmation(booking)
        assert customer_email.to == "customer@example.com"
        assert customer_email.subject == "e-Smile 予約確認 (2031/08/01 10:00)"
        for part in (customer_email.text, customer_email.html):
            assert "山田太郎様" in part and "スタンダードコース" in part and "¥5,500" in part
            assert "2031/08/01 10:00" in part and "0287-74-5244" in part

        owner_email = build_owner_notice(booking, to=OWNER)
        assert owner_email.to == OWNER
        assert owner_email.subject == "山田太郎 - (2031/08/01 10:00)"
        assert "customer@example.com" in owner_email.text and "090-1234-5678" in owner_email.text
        assert "https://www.e-smile2525.jp/admin" in owner_email.text
        assert "Phone differs" in owner_email.text and "Phone differs" in owner_email.html
        assert "<b>x</b>" not in owner_email.html and "&lt;b&gt;x&lt;/b&gt;" in owner_email.html
        assert "備考" not in build_owner_notice(make_booking(), to=OWNER).text  # none when no note

        # --- Hostile input: HTML is escaped and the subject can't carry extra headers.
        hostile = make_booking(
            last_name="<script>alert(1)</script>",
            first_name="太郎\r\nBcc: evil@example.com",
            tel='090"><img src=x onerror=alert(1)>',
        )
        for email in (build_customer_confirmation(hostile), build_owner_notice(hostile, OWNER)):
            assert "<script>" not in email.html and "<img" not in email.html
            assert "\n" not in email.subject and "\r" not in email.subject
        assert "&lt;script&gt;" in build_owner_notice(hostile, OWNER).html
        assert 'href="tel:0901"' in build_owner_notice(hostile, OWNER).html  # digits only in href

        # --- Sender: implicit TLS on 465, STARTTLS on 587, text + HTML parts.
        fake = FakeSend()
        mail_module.aiosmtplib.send = fake
        configure(port=465)
        await send_email("a@example.com", "Subject", "plain", "<p>html</p>")
        message, kwargs = fake.calls[0]
        assert kwargs["use_tls"] is True and kwargs["start_tls"] is False
        assert kwargs["hostname"] == mail.host and kwargs["username"] == mail.user
        assert message["To"] == "a@example.com" and message["From"] == mail.user
        assert message.get_body(("plain",)).get_content().strip() == "plain"
        assert message.get_body(("html",)).get_content().strip() == "<p>html</p>"

        configure(port=587)
        await send_email("a@example.com", "Subject", "plain", "<p>html</p>")
        assert fake.calls[1][1]["use_tls"] is False and fake.calls[1][1]["start_tls"] is True

        # --- Sender: disabled means nothing is sent; failure never raises.
        configure(enabled=False)
        await send_email("a@example.com", "Subject", "plain", "<p>html</p>")
        assert len(fake.calls) == 2

        configure()
        mail_module.aiosmtplib.send = FakeSend(fail_for="a@example.com")
        await send_email("a@example.com", "Subject", "plain", "<p>html</p>")  # must not raise

        # --- notify_booking: both emails, to the right people; one failing doesn't stop the other.
        fake = FakeSend()
        mail_module.aiosmtplib.send = fake
        await notify_booking(make_booking())
        assert sorted(m["To"] for m, _ in fake.calls) == sorted([OWNER, "customer@example.com"])

        fake = FakeSend(fail_for="customer@example.com")
        mail_module.aiosmtplib.send = fake
        await notify_booking(make_booking())
        assert [m["To"] for m, _ in fake.calls] == [OWNER]

        # --- Config validation: an unsafe port or a missing notification address is rejected.
        from pydantic import ValidationError

        from app.core.config import MailSettings

        base = dict(host="h", user="u", password="p")
        for bad in (dict(port=25, notification_email=OWNER), dict(port=465, enabled=True)):
            try:
                MailSettings(**base, **bad)
                raise AssertionError(f"Expected ValidationError for {bad}")
            except ValidationError:
                pass
        MailSettings(**base, port=465, enabled=False)  # no address needed when disabled

        print("All mail checks passed.")
    finally:
        mail_module.aiosmtplib.send = original_send
        mail.enabled, mail.port, mail.notification_email = original


if __name__ == "__main__":
    asyncio.run(main())

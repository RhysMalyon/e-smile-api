"""Booking notification emails: a confirmation to the customer and a notice to the business.

The builders are pure functions (no I/O) so they are easy to test. Everything a customer typed is
HTML-escaped in the HTML body, and whitespace is collapsed in subjects so a newline can't inject
extra mail headers.
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from html import escape

from app.appointments.schemas import BookedAppointment
from app.core.config import settings
from app.core.mail import send_email

logger = logging.getLogger(__name__)

SHOP_TEL = "0287-74-5244"
ADMIN_URL = "https://www.e-smile2525.jp/admin"


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str


def _one_line(value: str) -> str:
    return " ".join(value.split())


def _full_name(booking: BookedAppointment) -> str:
    customer = booking.customer
    return f"{customer.last_name}{customer.first_name}"


def _date(booking: BookedAppointment) -> str:
    return booking.appointment.date.strftime("%Y/%m/%d %H:%M")


def _price(booking: BookedAppointment) -> str:
    return f"¥{booking.appointment.price_at_booking:,}"


def _tel_href(tel: str) -> str:
    return re.sub(r"[^\d+]", "", tel)


def build_customer_confirmation(booking: BookedAppointment) -> Email:
    name, date, course, price = (
        _full_name(booking),
        _date(booking),
        booking.course.name,
        _price(booking),
    )

    text = "\n".join(
        [
            f"{name}様",
            "",
            "e-Smileのご予約ありがとうございます。ご予約は以下の通りです：",
            "",
            f"日付： {date}",
            f"コース： {course}",
            f"価格： {price}",
            "",
            "e-smileは、完全個室の予約制となりますので、時間通りにお越しくださいませ。",
            "予約時間より早くご来店いただいても、ご案内できない場合がございますので、"
            "あらかじめご了承ください。",
            "",
            f"ご質問、お問い合わせは{SHOP_TEL}までご連絡ください。",
            "",
            "ありがとうございました。",
        ]
    )

    html = f"""
        <p>{escape(name)}様</p>
        <p>e-Smileのご予約ありがとうございます。ご予約は以下の通りです：</p>
        <p><strong>日付： </strong>{escape(date)}</p>
        <p><strong>コース： </strong>{escape(course)}</p>
        <p><strong>価格： </strong>{escape(price)}</p>
        <p>
            e-smileは、完全個室の予約制となりますので、時間通りにお越しくださいませ。<br>
            予約時間より早くご来店いただいても、ご案内できない場合がございますので、あらかじめご了承ください。
        </p>
        <p>ご質問、お問い合わせは<a href="tel:{SHOP_TEL}">{SHOP_TEL}</a>までご連絡ください。</p>
        <p>ありがとうございました。</p>
    """

    return Email(
        to=booking.customer.email,
        subject=_one_line(f"e-Smile 予約確認 ({date})"),
        text=text,
        html=html,
    )


def build_owner_notice(booking: BookedAppointment, to: str) -> Email:
    customer = booking.customer
    name, date, course, price = (
        _full_name(booking),
        _date(booking),
        booking.course.name,
        _price(booking),
    )
    admin_notes = booking.appointment.admin_notes

    text_lines = [
        "新規予約：",
        "",
        f"名前： {name}",
        f"メール： {customer.email}",
        f"電話： {customer.tel}",
        f"日付： {date}",
        f"コース： {course}",
        f"価格： {price}",
    ]
    if admin_notes:
        text_lines.append(f"備考： {admin_notes}")
    text_lines += ["", f"管理パネルに移動する： {ADMIN_URL}"]

    notes_html = f"<p><strong>備考： </strong>{escape(admin_notes)}</p>" if admin_notes else ""

    html = f"""
        <h2>新規予約：</h2>
        <hr>
        <p><strong>名前： </strong>{escape(name)}</p>
        <p><strong>メール： </strong>{escape(customer.email)}</p>
        <p><strong>電話： </strong><a href="tel:{escape(_tel_href(customer.tel))}">{escape(customer.tel)}</a></p>
        <p><strong>日付： </strong>{escape(date)}</p>
        <p><strong>コース： </strong>{escape(course)}</p>
        <p><strong>価格： </strong>{escape(price)}</p>
        {notes_html}
        <hr>
        <p><a href="{ADMIN_URL}">管理パネルに移動する</a></p>
    """

    return Email(
        to=to,
        subject=_one_line(f"{name} - ({date})"),
        text="\n".join(text_lines),
        html=html,
    )


async def notify_booking(booking: BookedAppointment) -> None:
    """Send the customer confirmation and the business notice. Never raises (send_email logs
    failures), and one failing doesn't stop the other."""
    emails = [build_customer_confirmation(booking)]

    owner_address = settings.mail.notification_email
    if owner_address:
        emails.append(build_owner_notice(booking, to=str(owner_address)))

    await asyncio.gather(
        *(send_email(email.to, email.subject, email.text, email.html) for email in emails)
    )

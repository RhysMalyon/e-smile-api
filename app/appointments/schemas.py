from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.core.types import HourAlignedDatetime
from app.courses.schemas import Course
from app.customers.schemas import CreateCustomerRequest, Customer


class Appointment(BaseModel):
    id: int
    course_id: int
    customer_id: Optional[int]
    date: datetime
    price_at_booking: int
    admin_notes: Optional[str]
    created_at: datetime
    updated_at: datetime


class PublicAppointmentResponse(BaseModel):
    """What the booking form gets back. No customer link, admin notes or timestamps."""

    id: int
    course_id: int
    date: datetime
    price_at_booking: int


class CreateAppointmentRequest(BaseModel):
    course_id: int = Field(gt=0)
    date: HourAlignedDatetime
    customer: CreateCustomerRequest


class BookedAppointment(BaseModel):
    """Everything a completed booking produced. Internal: the router turns it into the public
    response and the notification emails."""

    appointment: Appointment
    course: Course
    customer: Customer

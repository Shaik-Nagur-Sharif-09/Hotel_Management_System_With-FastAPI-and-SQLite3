
from math import isfinite
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action
from utils.date_helpers import number_of_nights


router = APIRouter(
    prefix="/billing",
    tags=["Billing"]
)


class BillInput(BaseModel):
    tax_percent: float = Field(
        default=0,
        ge=0,
        le=100,
        allow_inf_nan=False
    )

    discount: float = Field(
        default=0,
        ge=0,
        allow_inf_nan=False
    )

    @field_validator("tax_percent", "discount")
    @classmethod
    def validate_finite_amounts(cls, value):
        if not isfinite(value):
            raise ValueError("Amount must be finite")

        return value


def write_billing_audit(action, record_id, details):
    try:
        log_action(
            action,
            "bills",
            record_id,
            details
        )
    except Exception:
        # Audit failure should not undo a committed bill.
        pass


@router.post("/bookings/{booking_id}")
def create_bill(booking_id: int, data: BillInput):

    if booking_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid booking ID"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = conn.execute(
            """
            SELECT
                booking_id,
                check_in_date,
                check_out_date,
                status,
                room_price_per_night
            FROM bookings
            WHERE booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        if booking is None:
            raise HTTPException(
                status_code=404,
                detail="Booking not found"
            )

        if booking["status"] not in ("Checked-in", "Checked-out"):
            raise HTTPException(
                status_code=400,
                detail="Bill can only be created for checked-in or checked-out bookings"
            )

        existing_bill = conn.execute(
            """
            SELECT bill_id
            FROM bills
            WHERE booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        if existing_bill:
            raise HTTPException(
                status_code=409,
                detail="Bill already exists for this booking"
            )

        try:
            nights = number_of_nights(
                booking["check_in_date"],
                booking["check_out_date"]
            )
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Invalid booking dates"
            )

        room_amount = round(
            nights * booking["room_price_per_night"],
            2
        )

        service_row = conn.execute(
            """
            SELECT COALESCE(SUM(total_price), 0) AS total
            FROM booking_services
            WHERE booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        service_amount = round(
            service_row["total"],
            2
        )

        subtotal = round(
            room_amount + service_amount,
            2
        )

        if data.discount > subtotal:
            raise HTTPException(
                status_code=400,
                detail="Discount cannot be greater than subtotal"
            )

        taxable_amount = round(
            subtotal - data.discount,
            2
        )

        tax_amount = round(
            taxable_amount * data.tax_percent / 100,
            2
        )

        total_amount = round(
            taxable_amount + tax_amount,
            2
        )

        cursor = conn.execute(
            """
            INSERT INTO bills (
                booking_id,
                room_amount,
                service_amount,
                tax_amount,
                discount_amount,
                total_amount,
                payment_status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Unpaid')
            """,
            (
                booking_id,
                room_amount,
                service_amount,
                tax_amount,
                data.discount,
                total_amount
            )
        )

        bill_id = cursor.lastrowid

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=409,
            detail="Bill conflicts with an existing database record"
        )

    except sqlite3.Error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Database error while creating bill"
        )

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create bill"
        )

    finally:
        conn.close()

    write_billing_audit(
        "CREATE_BILL",
        bill_id,
        f"Bill created for booking {booking_id}"
    )

    return {
        "message": "Bill created successfully",
        "bill_id": bill_id,
        "booking_id": booking_id,
        "number_of_nights": nights,
        "room_amount": room_amount,
        "service_amount": service_amount,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "discount": round(data.discount, 2),
        "total_amount": total_amount,
        "payment_status": "Unpaid"
    }


@router.get("/bills/{bill_id}")
def get_bill(bill_id: int):

    if bill_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid bill ID"
        )

    conn = get_connection()

    try:
        bill = conn.execute(
            """
            SELECT
                b.*,
                bk.customer_id,
                bk.room_id,
                bk.check_in_date,
                bk.check_out_date
            FROM bills b
            JOIN bookings bk
                ON b.booking_id = bk.booking_id
            WHERE b.bill_id = ?
            """,
            (bill_id,)
        ).fetchone()

        if bill is None:
            raise HTTPException(
                status_code=404,
                detail="Bill not found"
            )

        result = dict(bill)

        result["subtotal"] = round(
            result["room_amount"] + result["service_amount"],
            2
        )

        return result

    except HTTPException:
        raise

    except sqlite3.Error:
        raise HTTPException(
            status_code=500,
            detail="Database error while retrieving bill"
        )

    finally:
        conn.close()

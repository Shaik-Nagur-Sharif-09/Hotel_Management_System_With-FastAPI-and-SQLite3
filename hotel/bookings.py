
from datetime import date
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action
from utils.validators import validate_date_range


router = APIRouter(
    prefix="/bookings",
    tags=["Bookings"]
)


class BookingInput(BaseModel):
    customer_id: int = Field(gt=0)
    room_id: int = Field(gt=0)
    check_in_date: str
    check_out_date: str

    @field_validator("check_in_date", "check_out_date")
    @classmethod
    def validate_date_format(cls, value):
        try:
            return date.fromisoformat(value).isoformat()
        except (ValueError, TypeError):
            raise ValueError("Date must be in YYYY-MM-DD format")


def write_booking_audit(action, booking_id, details):
    try:
        log_action(
            action,
            "bookings",
            booking_id,
            details
        )
    except Exception:
        # Production lo application logger use cheyyali.
        pass


def get_booking_or_404(connection, booking_id):
    booking = connection.execute(
        """
        SELECT *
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

    return booking


@router.post("/")
def create_booking(data: BookingInput):

    try:
        validate_date_range(
            data.check_in_date,
            data.check_out_date
        )
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    check_in = date.fromisoformat(data.check_in_date)

    if check_in < date.today():
        raise HTTPException(
            status_code=400,
            detail="Check-in date cannot be in the past"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        customer = conn.execute(
            """
            SELECT customer_id
            FROM customers
            WHERE customer_id = ?
            """,
            (data.customer_id,)
        ).fetchone()

        if customer is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        room = conn.execute(
            """
            SELECT room_id, price_per_night, status
            FROM rooms
            WHERE room_id = ?
            """,
            (data.room_id,)
        ).fetchone()

        if room is None:
            raise HTTPException(
                status_code=404,
                detail="Room not found"
            )

        if room["status"] != "Available":
            raise HTTPException(
                status_code=409,
                detail="Room is not available"
            )

        overlapping = conn.execute(
            """
            SELECT booking_id
            FROM bookings
            WHERE room_id = ?
              AND status IN ('Booked', 'Checked-in')
              AND check_in_date < ?
              AND check_out_date > ?
            LIMIT 1
            """,
            (
                data.room_id,
                data.check_out_date,
                data.check_in_date
            )
        ).fetchone()

        if overlapping:
            raise HTTPException(
                status_code=409,
                detail="Room is already booked for these dates"
            )

        cursor = conn.execute(
            """
            INSERT INTO bookings (
                customer_id,
                room_id,
                check_in_date,
                check_out_date,
                status,
                room_price_per_night
            )
            VALUES (?, ?, ?, ?, 'Booked', ?)
            """,
            (
                data.customer_id,
                data.room_id,
                data.check_in_date,
                data.check_out_date,
                room["price_per_night"]
            )
        )

        booking_id = cursor.lastrowid
        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=409,
            detail="Booking conflicts with existing database records"
        )

    except sqlite3.Error as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while creating booking: {error}"
        )

    except Exception as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to create booking: {error}"
        )

    finally:
        conn.close()

    write_booking_audit(
        "CREATE_BOOKING",
        booking_id,
        (
            f"Customer ID: {data.customer_id}, "
            f"Room ID: {data.room_id}"
        )
    )

    return {
        "message": "Booking created successfully",
        "booking_id": booking_id
    }


@router.get("/")
def get_all_bookings():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                b.*,
                c.full_name AS customer_name,
                r.room_number
            FROM bookings b
            JOIN customers c
                ON b.customer_id = c.customer_id
            JOIN rooms r
                ON b.room_id = r.room_id
            ORDER BY b.booking_id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve bookings: {error}"
        )

    finally:
        conn.close()


@router.get("/{booking_id}")
def get_booking(booking_id: int):

    conn = get_connection()

    try:
        row = conn.execute(
            """
            SELECT
                b.*,
                c.full_name AS customer_name,
                r.room_number
            FROM bookings b
            JOIN customers c
                ON b.customer_id = c.customer_id
            JOIN rooms r
                ON b.room_id = r.room_id
            WHERE b.booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Booking not found"
            )

        return dict(row)

    except HTTPException:
        raise

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve booking: {error}"
        )

    finally:
        conn.close()


@router.patch("/{booking_id}/cancel")
def cancel_booking(booking_id: int):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = get_booking_or_404(conn, booking_id)

        if booking["status"] != "Booked":
            raise HTTPException(
                status_code=400,
                detail="Only bookings with Booked status can be cancelled"
            )

        conn.execute(
            """
            UPDATE bookings
            SET status = 'Cancelled'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.Error as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while cancelling booking: {error}"
        )

    except Exception as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to cancel booking: {error}"
        )

    finally:
        conn.close()

    write_booking_audit(
        "CANCEL_BOOKING",
        booking_id,
        "Booking cancelled"
    )

    return {
        "message": "Booking cancelled successfully"
    }


@router.patch("/{booking_id}/check-in")
def check_in(booking_id: int):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = get_booking_or_404(conn, booking_id)

        if booking["status"] != "Booked":
            raise HTTPException(
                status_code=400,
                detail="Only booked reservations can be checked in"
            )

        today = date.today()

        check_in_date = date.fromisoformat(
            booking["check_in_date"]
        )

        check_out_date = date.fromisoformat(
            booking["check_out_date"]
        )

        if today < check_in_date:
            raise HTTPException(
                status_code=400,
                detail="Check-in date has not arrived yet"
            )

        if today >= check_out_date:
            raise HTTPException(
                status_code=400,
                detail="Booking checkout date has already arrived"
            )

        room = conn.execute(
            """
            SELECT status
            FROM rooms
            WHERE room_id = ?
            """,
            (booking["room_id"],)
        ).fetchone()

        if room is None:
            raise HTTPException(
                status_code=404,
                detail="Room not found"
            )

        if room["status"] != "Available":
            raise HTTPException(
                status_code=409,
                detail="Room is not ready for check-in"
            )

        conn.execute(
            """
            UPDATE bookings
            SET status = 'Checked-in'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        conn.execute(
            """
            UPDATE rooms
            SET status = 'Occupied'
            WHERE room_id = ?
            """,
            (booking["room_id"],)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.Error as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error during check-in: {error}"
        )

    except Exception as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to check in customer: {error}"
        )

    finally:
        conn.close()

    write_booking_audit(
        "CHECK_IN",
        booking_id,
        "Customer checked in"
    )

    return {
        "message": "Customer checked in successfully"
    }


@router.patch("/{booking_id}/check-out")
def check_out(booking_id: int):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = get_booking_or_404(conn, booking_id)

        if booking["status"] != "Checked-in":
            raise HTTPException(
                status_code=400,
                detail="Customer must be checked in before checkout"
            )

        conn.execute(
            """
            UPDATE bookings
            SET status = 'Checked-out'
            WHERE booking_id = ?
            """,
            (booking_id,)
        )

        conn.execute(
            """
            UPDATE rooms
            SET status = 'Cleaning'
            WHERE room_id = ?
            """,
            (booking["room_id"],)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.Error as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error during checkout: {error}"
        )

    except Exception as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to check out customer: {error}"
        )

    finally:
        conn.close()

    write_booking_audit(
        "CHECK_OUT",
        booking_id,
        "Customer checked out; room sent for cleaning"
    )

    return {
        "message": "Customer checked out successfully",
        "room_status": "Cleaning"
    }


from math import isfinite
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/services",
    tags=["Hotel Services"]
)


class ServiceInput(BaseModel):
    service_name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    price: float = Field(gt=0)

    @field_validator("service_name")
    @classmethod
    def validate_service_name(cls, value):
        value = value.strip()

        if len(value) < 2:
            raise ValueError(
                "Service name must contain at least 2 characters"
            )

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        return value.strip()

    @field_validator("price")
    @classmethod
    def validate_price(cls, value):
        if not isfinite(value):
            raise ValueError("Price must be a finite number")

        if value <= 0:
            raise ValueError("Price must be greater than zero")

        return value


class BookingServiceInput(BaseModel):
    service_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=100)


def write_service_audit(action, table_name, record_id, details):
    try:
        log_action(
            action,
            table_name,
            record_id,
            details
        )
    except Exception:
        # Production lo application logger use cheyyali.
        pass


@router.post("/")
def create_service(data: ServiceInput):
    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            INSERT INTO service_catalog (
                service_name,
                price,
                description
            )
            VALUES (?, ?, ?)
            """,
            (
                data.service_name,
                data.price,
                data.description
            )
        )

        service_id = cursor.lastrowid
        conn.commit()

    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=409,
            detail="Service name already exists"
        )

    except sqlite3.Error as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while creating service: {error}"
        )

    except Exception as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to create service: {error}"
        )

    finally:
        conn.close()

    write_service_audit(
        "CREATE_SERVICE",
        "service_catalog",
        service_id,
        data.service_name
    )

    return {
        "message": "Service created successfully",
        "service_id": service_id
    }


@router.get("/")
def get_services():
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT *
            FROM service_catalog
            ORDER BY service_id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve services: {error}"
        )

    finally:
        conn.close()


@router.post("/bookings/{booking_id}")
def add_service_to_booking(
    booking_id: int,
    data: BookingServiceInput
):
    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = conn.execute(
            """
            SELECT booking_id, status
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

        if booking["status"] != "Checked-in":
            raise HTTPException(
                status_code=400,
                detail="Services can only be added to checked-in bookings"
            )

        service = conn.execute(
            """
            SELECT service_id, price
            FROM service_catalog
            WHERE service_id = ?
            """,
            (data.service_id,)
        ).fetchone()

        if service is None:
            raise HTTPException(
                status_code=404,
                detail="Service not found"
            )

        unit_price = service["price"]
        total_price = round(unit_price * data.quantity, 2)

        cursor = conn.execute(
            """
            INSERT INTO booking_services (
                booking_id,
                service_id,
                quantity,
                total_price
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                booking_id,
                data.service_id,
                data.quantity,
                total_price
            )
        )

        booking_service_id = cursor.lastrowid
        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=409,
            detail="Booking service conflicts with database records"
        )

    except sqlite3.Error as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while adding service: {error}"
        )

    except Exception as error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to add service to booking: {error}"
        )

    finally:
        conn.close()

    write_service_audit(
        "ADD_BOOKING_SERVICE",
        "booking_services",
        booking_service_id,
        (
            f"Booking ID: {booking_id}, "
            f"Service ID: {data.service_id}, "
            f"Quantity: {data.quantity}, "
            f"Total: {total_price}"
        )
    )

    return {
        "message": "Service added to booking",
        "booking_service_id": booking_service_id,
        "total_price": total_price
    }


@router.get("/bookings/{booking_id}")
def get_booking_services(booking_id: int):
    conn = get_connection()

    try:
        booking = conn.execute(
            """
            SELECT booking_id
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

        rows = conn.execute(
            """
            SELECT
                bs.booking_service_id,
                bs.booking_id,
                bs.service_id,
                bs.quantity,
                bs.total_price,
                sc.service_name,
                sc.price AS current_service_price
            FROM booking_services bs
            JOIN service_catalog sc
                ON bs.service_id = sc.service_id
            WHERE bs.booking_id = ?
            ORDER BY bs.booking_service_id DESC
            """,
            (booking_id,)
        ).fetchall()

        return [dict(row) for row in rows]

    except HTTPException:
        raise

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve booking services: {error}"
        )

    finally:
        conn.close()

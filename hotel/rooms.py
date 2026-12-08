
from math import isfinite

import sqlite3
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from database import get_connection
from utils.validators import validate_date_range


router = APIRouter(
    prefix="/rooms",
    tags=["Rooms"]
)


class RoomInput(BaseModel):
    room_number: str = Field(min_length=1, max_length=20)
    room_type: str = Field(min_length=2, max_length=50)
    capacity: int = Field(gt=0, le=20)
    price_per_night: float = Field(ge=0)
    status: str = "Available"
    description: str | None = Field(default=None, max_length=500)

    @field_validator("room_number", "room_type")
    @classmethod
    def validate_text_fields(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("price_per_night")
    @classmethod
    def validate_price(cls, value):
        if not isfinite(value):
            raise ValueError("Price must be a finite number")

        if value < 0:
            raise ValueError("Price cannot be negative")

        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        value = value.strip()

        allowed_statuses = {
            "Available",
            "Occupied",
            "Cleaning",
            "Maintenance"
        }

        if value not in allowed_statuses:
            raise ValueError(
                "Status must be Available, Occupied, Cleaning or Maintenance"
            )

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        if value is None:
            return None

        value = value.strip()
        return value or None


def check_duplicate_room(connection, room_number, exclude_id=None):
    query = """
        SELECT room_id
        FROM rooms
        WHERE room_number = ?
    """
    params = [room_number]

    if exclude_id is not None:
        query += " AND room_id != ?"
        params.append(exclude_id)

    return connection.execute(query, params).fetchone()


@router.post("/")
def create_room(data: RoomInput):
    connection = get_connection()

    try:
        existing = check_duplicate_room(
            connection,
            data.room_number
        )

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Room number already exists"
            )

        cursor = connection.execute(
            """
            INSERT INTO rooms (
                room_number,
                room_type,
                price_per_night,
                capacity,
                status,
                description
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                data.room_number,
                data.room_type,
                data.price_per_night,
                data.capacity,
                data.status,
                data.description
            )
        )

        room_id = cursor.lastrowid
        connection.commit()

        return {
            "message": "Room added successfully",
            "room_id": room_id
        }

    except HTTPException:
        connection.rollback()
        raise

    except sqlite3.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="Room number already exists or room data conflicts with database"
        )

    except sqlite3.Error as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while adding room: {error}"
        )

    except Exception as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to add room: {error}"
        )

    finally:
        connection.close()


@router.get("/")
def get_rooms():
    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT *
            FROM rooms
            ORDER BY room_number
            """
        ).fetchall()

        return [dict(row) for row in rows]

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve rooms: {error}"
        )

    finally:
        connection.close()


@router.get("/availability")
def check_availability(
    check_in: str,
    check_out: str,
    guests: int = Query(default=1, ge=1)
):
    try:
        validate_date_range(check_in, check_out)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT r.*
            FROM rooms r
            WHERE r.capacity >= ?
              AND r.status = 'Available'
              AND NOT EXISTS (
                  SELECT 1
                  FROM bookings b
                  WHERE b.room_id = r.room_id
                    AND b.status IN ('Booked', 'Checked-in')
                    AND b.check_in_date < ?
                    AND b.check_out_date > ?
              )
            ORDER BY
                r.price_per_night,
                r.room_number
            """,
            (
                guests,
                check_out,
                check_in
            )
        ).fetchall()

        return [dict(row) for row in rows]

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to check room availability: {error}"
        )

    finally:
        connection.close()


@router.put("/{room_id}")
def update_room(room_id: int, data: RoomInput):
    if room_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid room ID"
        )

    connection = get_connection()

    try:
        existing = connection.execute(
            """
            SELECT room_id
            FROM rooms
            WHERE room_id = ?
            """,
            (room_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Room not found"
            )

        duplicate = check_duplicate_room(
            connection,
            data.room_number,
            exclude_id=room_id
        )

        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="Room number already exists"
            )

        connection.execute(
            """
            UPDATE rooms
            SET room_number = ?,
                room_type = ?,
                price_per_night = ?,
                capacity = ?,
                status = ?,
                description = ?
            WHERE room_id = ?
            """,
            (
                data.room_number,
                data.room_type,
                data.price_per_night,
                data.capacity,
                data.status,
                data.description,
                room_id
            )
        )

        connection.commit()

        return {
            "message": "Room updated successfully",
            "room_id": room_id
        }

    except HTTPException:
        connection.rollback()
        raise

    except sqlite3.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="Room number already exists or room data conflicts with database"
        )

    except sqlite3.Error as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while updating room: {error}"
        )

    except Exception as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to update room: {error}"
        )

    finally:
        connection.close()

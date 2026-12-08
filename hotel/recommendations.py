
from datetime import date
import math

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection
from utils.validators import validate_date_range


router = APIRouter(
    prefix="/recommendations",
    tags=["Room Recommendations"]
)


class RecommendationInput(BaseModel):
    check_in_date: str
    check_out_date: str
    guests: int = Field(gt=0)
    room_type: str | None = None
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)

    @field_validator("check_in_date", "check_out_date")
    @classmethod
    def validate_dates(cls, value):
        try:
            date.fromisoformat(value)
        except (TypeError, ValueError):
            raise ValueError("Date must be in YYYY-MM-DD format")
        return value

    @field_validator("room_type")
    @classmethod
    def validate_room_type(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                return None
        return value

    @field_validator("min_price", "max_price")
    @classmethod
    def validate_prices(cls, value):
        if value is not None:
            if not math.isfinite(value):
                raise ValueError("Price must be finite")
            return round(value, 2)
        return value


@router.post("/")
def recommend_rooms(data: RecommendationInput):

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

    try:
        check_in = date.fromisoformat(data.check_in_date)

        if check_in < date.today():
            raise HTTPException(
                status_code=400,
                detail="Check-in date cannot be in the past"
            )

        if (
            data.min_price is not None
            and data.max_price is not None
            and data.min_price > data.max_price
        ):
            raise HTTPException(
                status_code=400,
                detail="Minimum price cannot exceed maximum price"
            )

        conn = get_connection()

        try:
            query = """
                SELECT
                    r.room_id,
                    r.room_number,
                    r.room_type,
                    r.price_per_night,
                    r.capacity,
                    r.description
                FROM rooms r
                WHERE r.status = 'Available'
                  AND r.capacity >= ?
                  AND NOT EXISTS (
                      SELECT 1
                      FROM bookings b
                      WHERE b.room_id = r.room_id
                        AND b.status IN ('Booked', 'Checked-in')
                        AND b.check_in_date < ?
                        AND b.check_out_date > ?
                  )
            """

            params = [
                data.guests,
                data.check_out_date,
                data.check_in_date
            ]

            if data.room_type:
                query += " AND LOWER(r.room_type) = LOWER(?)"
                params.append(data.room_type)

            if data.min_price is not None:
                query += " AND r.price_per_night >= ?"
                params.append(data.min_price)

            if data.max_price is not None:
                query += " AND r.price_per_night <= ?"
                params.append(data.max_price)

            query += " ORDER BY r.price_per_night ASC"

            rows = conn.execute(
                query,
                params
            ).fetchall()

            recommended_rooms = [
                dict(row) for row in rows
            ]

            return {
                "message": (
                    "Recommended available rooms"
                    if recommended_rooms
                    else "No rooms match your requirements"
                ),
                "number_of_rooms": len(recommended_rooms),
                "search_criteria": {
                    "check_in_date": data.check_in_date,
                    "check_out_date": data.check_out_date,
                    "guests": data.guests,
                    "room_type": data.room_type,
                    "min_price": data.min_price,
                    "max_price": data.max_price
                },
                "recommended_rooms": recommended_rooms
            }

        finally:
            conn.close()

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to recommend rooms"
        )

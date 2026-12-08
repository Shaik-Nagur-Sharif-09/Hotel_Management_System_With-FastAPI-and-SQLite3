
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action
from utils.validators import validate_date_range


router = APIRouter(
    prefix="/waitlist",
    tags=["Waitlist"]
)


class WaitlistInput(BaseModel):
    customer_id: int = Field(gt=0)

    room_type: str = Field(
        min_length=2,
        max_length=50
    )

    check_in_date: str
    check_out_date: str

    @field_validator("room_type")
    @classmethod
    def validate_room_type(cls, value):
        value = value.strip()

        if len(value) < 2:
            raise ValueError(
                "Room type must contain at least 2 characters"
            )

        return value

    @field_validator("check_out_date")
    @classmethod
    def validate_dates(cls, value, info):
        check_in = info.data.get("check_in_date")

        if check_in is not None:
            validate_date_range(check_in, value)

        return value


def validate_waitlist_id(waitlist_id: int):
    if waitlist_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Waitlist ID must be greater than zero"
        )


@router.post("/")
def add_to_waitlist(data: WaitlistInput):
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

        existing = conn.execute(
            """
            SELECT waitlist_id
            FROM waitlist
            WHERE customer_id = ?
              AND room_type = ?
              AND check_in_date = ?
              AND check_out_date = ?
              AND status IN ('Waiting', 'Notified')
            LIMIT 1
            """,
            (
                data.customer_id,
                data.room_type,
                data.check_in_date,
                data.check_out_date
            )
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Customer is already on this waitlist"
            )

        cursor = conn.execute(
            """
            INSERT INTO waitlist (
                customer_id,
                room_type,
                check_in_date,
                check_out_date,
                status
            )
            VALUES (?, ?, ?, ?, 'Waiting')
            """,
            (
                data.customer_id,
                data.room_type,
                data.check_in_date,
                data.check_out_date
            )
        )

        waitlist_id = cursor.lastrowid
        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to add customer to waitlist"
        )

    finally:
        conn.close()

    log_action(
        "ADD_WAITLIST",
        "waitlist",
        waitlist_id,
        (
            f"Customer ID: {data.customer_id}, "
            f"Room Type: {data.room_type}"
        )
    )

    return {
        "message": "Customer added to waitlist successfully",
        "waitlist_id": waitlist_id,
        "customer_id": data.customer_id,
        "room_type": data.room_type,
        "check_in_date": data.check_in_date,
        "check_out_date": data.check_out_date,
        "status": "Waiting"
    }


@router.get("/")
def get_waitlist(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                w.*,
                c.full_name,
                c.phone,
                c.email
            FROM waitlist w
            JOIN customers c
                ON w.customer_id = c.customer_id
            ORDER BY w.waitlist_id ASC
            LIMIT ? OFFSET ?
            """,
            (limit, offset)
        ).fetchall()

        total = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM waitlist
            """
        ).fetchone()["total"]

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                dict(row) for row in rows
            ]
        }

    finally:
        conn.close()


@router.get("/{waitlist_id}")
def get_waitlist_entry(waitlist_id: int):
    validate_waitlist_id(waitlist_id)

    conn = get_connection()

    try:
        item = conn.execute(
            """
            SELECT
                w.*,
                c.full_name,
                c.phone,
                c.email
            FROM waitlist w
            JOIN customers c
                ON w.customer_id = c.customer_id
            WHERE w.waitlist_id = ?
            """,
            (waitlist_id,)
        ).fetchone()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Waitlist entry not found"
            )

        return dict(item)

    finally:
        conn.close()


@router.patch("/{waitlist_id}/notify")
def mark_customer_notified(waitlist_id: int):
    validate_waitlist_id(waitlist_id)

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        item = conn.execute(
            """
            SELECT waitlist_id, status
            FROM waitlist
            WHERE waitlist_id = ?
            """,
            (waitlist_id,)
        ).fetchone()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Waitlist entry not found"
            )

        if item["status"] != "Waiting":
            raise HTTPException(
                status_code=400,
                detail="Only waiting customers can be notified"
            )

        conn.execute(
            """
            UPDATE waitlist
            SET status = 'Notified'
            WHERE waitlist_id = ?
            """,
            (waitlist_id,)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update waitlist notification status"
        )

    finally:
        conn.close()

    log_action(
        "NOTIFY_WAITLIST",
        "waitlist",
        waitlist_id,
        "Customer marked as notified"
    )

    return {
        "message": "Customer marked as notified",
        "waitlist_id": waitlist_id,
        "status": "Notified"
    }


@router.patch("/{waitlist_id}/cancel")
def cancel_waitlist(waitlist_id: int):
    validate_waitlist_id(waitlist_id)

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        item = conn.execute(
            """
            SELECT waitlist_id, status
            FROM waitlist
            WHERE waitlist_id = ?
            """,
            (waitlist_id,)
        ).fetchone()

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Waitlist entry not found"
            )

        if item["status"] not in ("Waiting", "Notified"):
            raise HTTPException(
                status_code=400,
                detail="This waitlist entry cannot be cancelled"
            )

        conn.execute(
            """
            UPDATE waitlist
            SET status = 'Cancelled'
            WHERE waitlist_id = ?
            """,
            (waitlist_id,)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to cancel waitlist entry"
        )

    finally:
        conn.close()

    log_action(
        "CANCEL_WAITLIST",
        "waitlist",
        waitlist_id,
        "Waitlist entry cancelled"
    )

    return {
        "message": "Waitlist entry cancelled successfully",
        "waitlist_id": waitlist_id,
        "status": "Cancelled"
    }

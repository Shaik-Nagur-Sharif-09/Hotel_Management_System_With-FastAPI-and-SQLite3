
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/membership",
    tags=["Membership"]
)


ALLOWED_LEVELS = [
    "Bronze",
    "Silver",
    "Gold",
    "Platinum"
]


class MembershipInput(BaseModel):

    customer_id: int = Field(gt=0)

    membership_level: str = Field(
        min_length=1,
        max_length=20
    )

    @field_validator("membership_level")
    @classmethod
    def validate_membership_level(cls, value):

        value = value.strip().title()

        if value not in ALLOWED_LEVELS:
            raise ValueError(
                f"Choose one of these levels: {ALLOWED_LEVELS}"
            )

        return value


# -------------------------------------------------
# 1. CREATE MEMBERSHIP
# -------------------------------------------------

@router.post("/")
def create_membership(data: MembershipInput):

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
            SELECT membership_id
            FROM membership
            WHERE customer_id = ?
            """,
            (data.customer_id,)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Customer already has a membership"
            )

        cursor = conn.execute(
            """
            INSERT INTO membership (
                customer_id,
                membership_level
            )
            VALUES (?, ?)
            """,
            (
                data.customer_id,
                data.membership_level
            )
        )

        membership_id = cursor.lastrowid

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create membership"
        )

    finally:
        conn.close()

    log_action(
        "CREATE_MEMBERSHIP",
        "membership",
        membership_id,
        (
            f"Customer ID: {data.customer_id}, "
            f"Level: {data.membership_level}"
        )
    )

    return {
        "message": "Membership created successfully",
        "membership_id": membership_id,
        "customer_id": data.customer_id,
        "membership_level": data.membership_level
    }


# -------------------------------------------------
# 2. GET CUSTOMER MEMBERSHIP
# -------------------------------------------------

@router.get("/customer/{customer_id}")
def get_customer_membership(customer_id: int):

    if customer_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Customer ID must be greater than zero"
        )

    conn = get_connection()

    try:
        result = conn.execute(
            """
            SELECT
                m.*,
                c.full_name,
                c.email
            FROM membership m
            JOIN customers c
                ON m.customer_id = c.customer_id
            WHERE m.customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Membership not found"
            )

        return dict(result)

    finally:
        conn.close()


# -------------------------------------------------
# 3. UPDATE MEMBERSHIP
# -------------------------------------------------

@router.patch("/customer/{customer_id}")
def update_membership(
    customer_id: int,
    data: MembershipInput
):

    if customer_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Customer ID must be greater than zero"
        )

    if data.customer_id != customer_id:
        raise HTTPException(
            status_code=400,
            detail="Customer ID in URL and request body must match"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        membership = conn.execute(
            """
            SELECT
                membership_id,
                membership_level
            FROM membership
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

        if membership is None:
            raise HTTPException(
                status_code=404,
                detail="Membership not found"
            )

        old_level = membership["membership_level"]
        new_level = data.membership_level
        membership_id = membership["membership_id"]

        conn.execute(
            """
            UPDATE membership
            SET membership_level = ?
            WHERE customer_id = ?
            """,
            (
                new_level,
                customer_id
            )
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update membership"
        )

    finally:
        conn.close()

    log_action(
        "UPDATE_MEMBERSHIP",
        "membership",
        membership_id,
        (
            f"Customer ID: {customer_id}, "
            f"Old Level: {old_level}, "
            f"New Level: {new_level}"
        )
    )

    return {
        "message": "Membership updated successfully",
        "membership_id": membership_id,
        "customer_id": customer_id,
        "old_membership_level": old_level,
        "membership_level": new_level
    }

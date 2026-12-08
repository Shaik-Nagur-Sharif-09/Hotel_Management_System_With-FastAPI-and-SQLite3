
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/loyalty",
    tags=["Loyalty Points"]
)


class PointsInput(BaseModel):

    customer_id: int = Field(gt=0)

    points: int = Field(gt=0, le=1000000)

    description: str = Field(
        default="Loyalty points transaction",
        min_length=3,
        max_length=300
    )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):

        value = value.strip()

        if len(value) < 3:
            raise ValueError(
                "Description must contain at least 3 characters"
            )

        return value


# -------------------------------------------------
# HELPER: GET CUSTOMER POINTS BALANCE
# -------------------------------------------------

def get_customer_balance(conn, customer_id):

    balance_row = conn.execute(
        """
        SELECT COALESCE(
            SUM(
                CASE
                    WHEN transaction_type = 'Earned'
                        THEN points

                    WHEN transaction_type = 'Redeemed'
                        THEN -points

                    ELSE 0
                END
            ),
            0
        ) AS balance
        FROM loyalty_transactions
        WHERE customer_id = ?
        """,
        (customer_id,)
    ).fetchone()

    return balance_row["balance"]


# -------------------------------------------------
# HELPER: CHECK CUSTOMER
# -------------------------------------------------

def check_customer(conn, customer_id):

    customer = conn.execute(
        """
        SELECT customer_id
        FROM customers
        WHERE customer_id = ?
        """,
        (customer_id,)
    ).fetchone()

    if customer is None:
        raise HTTPException(
            status_code=404,
            detail="Customer not found"
        )

    return customer


# -------------------------------------------------
# 1. EARN LOYALTY POINTS
# -------------------------------------------------

@router.post("/earn")
def earn_points(data: PointsInput):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        check_customer(
            conn,
            data.customer_id
        )

        membership = conn.execute(
            """
            SELECT membership_id
            FROM membership
            WHERE customer_id = ?
            """,
            (data.customer_id,)
        ).fetchone()

        if membership is None:
            raise HTTPException(
                status_code=400,
                detail="Create membership before earning points"
            )

        cursor = conn.execute(
            """
            INSERT INTO loyalty_transactions (
                customer_id,
                points,
                transaction_type,
                description
            )
            VALUES (?, ?, 'Earned', ?)
            """,
            (
                data.customer_id,
                data.points,
                data.description
            )
        )

        transaction_id = cursor.lastrowid

        new_balance = get_customer_balance(
            conn,
            data.customer_id
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to add loyalty points"
        )

    finally:
        conn.close()

    log_action(
        "EARN_POINTS",
        "loyalty_transactions",
        transaction_id,
        (
            f"Customer ID: {data.customer_id}, "
            f"Points: {data.points}"
        )
    )

    return {
        "message": "Loyalty points added successfully",
        "transaction_id": transaction_id,
        "customer_id": data.customer_id,
        "points_added": data.points,
        "available_points": new_balance
    }


# -------------------------------------------------
# 2. REDEEM LOYALTY POINTS
# -------------------------------------------------

@router.post("/redeem")
def redeem_points(data: PointsInput):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        check_customer(
            conn,
            data.customer_id
        )

        current_balance = get_customer_balance(
            conn,
            data.customer_id
        )

        if data.points > current_balance:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Not enough points. "
                    f"Available points: {current_balance}"
                )
            )

        cursor = conn.execute(
            """
            INSERT INTO loyalty_transactions (
                customer_id,
                points,
                transaction_type,
                description
            )
            VALUES (?, ?, 'Redeemed', ?)
            """,
            (
                data.customer_id,
                data.points,
                data.description
            )
        )

        transaction_id = cursor.lastrowid

        remaining_points = get_customer_balance(
            conn,
            data.customer_id
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to redeem loyalty points"
        )

    finally:
        conn.close()

    log_action(
        "REDEEM_POINTS",
        "loyalty_transactions",
        transaction_id,
        (
            f"Customer ID: {data.customer_id}, "
            f"Points: {data.points}"
        )
    )

    return {
        "message": "Points redeemed successfully",
        "transaction_id": transaction_id,
        "customer_id": data.customer_id,
        "points_redeemed": data.points,
        "remaining_points": remaining_points
    }


# -------------------------------------------------
# 3. GET LOYALTY BALANCE AND HISTORY
# -------------------------------------------------

@router.get("/{customer_id}")
def get_loyalty_balance(customer_id: int):

    if customer_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Customer ID must be greater than zero"
        )

    conn = get_connection()

    try:
        check_customer(
            conn,
            customer_id
        )

        balance = get_customer_balance(
            conn,
            customer_id
        )

        rows = conn.execute(
            """
            SELECT *
            FROM loyalty_transactions
            WHERE customer_id = ?
            ORDER BY transaction_id DESC
            """,
            (customer_id,)
        ).fetchall()

        return {
            "customer_id": customer_id,
            "available_points": balance,
            "transactions": [
                dict(row) for row in rows
            ]
        }

    finally:
        conn.close()

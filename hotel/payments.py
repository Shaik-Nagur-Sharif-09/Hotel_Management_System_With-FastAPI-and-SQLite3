
from math import isfinite
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/payments",
    tags=["Payments"]
)


ALLOWED_PAYMENT_METHODS = {
    "Cash",
    "Card",
    "UPI",
    "Online"
}


def write_payment_audit(action, table_name, record_id, details):
    """Audit failure should not undo an already completed transaction."""
    try:
        log_action(action, table_name, record_id, details)
    except Exception:
        pass


class PaymentInput(BaseModel):
    amount: float = Field(gt=0, allow_inf_nan=False)
    payment_method: str

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value):
        if not isfinite(value):
            raise ValueError("Payment amount must be finite")
        return round(value, 2)

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value):
        value = value.strip()

        if value not in ALLOWED_PAYMENT_METHODS:
            raise ValueError(
                f"Payment method must be one of "
                f"{sorted(ALLOWED_PAYMENT_METHODS)}"
            )

        return value


class RefundInput(BaseModel):
    amount: float = Field(gt=0, allow_inf_nan=False)
    reason: str = Field(
        default="Customer refund",
        min_length=3,
        max_length=300
    )

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value):
        if not isfinite(value):
            raise ValueError("Refund amount must be finite")
        return round(value, 2)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value):
        value = value.strip()

        if len(value) < 3:
            raise ValueError(
                "Refund reason must contain at least 3 characters"
            )

        return value


def calculate_payment_status(total_paid, bill_total):
    total_paid = round(total_paid, 2)
    bill_total = round(bill_total, 2)

    if total_paid <= 0:
        return "Unpaid"

    if total_paid >= bill_total:
        return "Paid"

    return "Partially Paid"


def get_net_paid_amount(conn, bill_id):
    result = conn.execute(
        """
        SELECT
            COALESCE(
                (SELECT SUM(amount)
                 FROM payments
                 WHERE bill_id = ?), 0
            )
            -
            COALESCE(
                (SELECT SUM(r.amount)
                 FROM refunds r
                 JOIN payments p
                   ON r.payment_id = p.payment_id
                 WHERE p.bill_id = ?), 0
            ) AS net_paid
        """,
        (bill_id, bill_id)
    ).fetchone()

    return round(result["net_paid"], 2)


@router.post("/bills/{bill_id}")
def make_payment(bill_id: int, data: PaymentInput):

    if bill_id <= 0:
        raise HTTPException(400, "Invalid bill ID")

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        bill = conn.execute(
            """
            SELECT bill_id, total_amount
            FROM bills
            WHERE bill_id = ?
            """,
            (bill_id,)
        ).fetchone()

        if bill is None:
            raise HTTPException(404, "Bill not found")

        already_paid = get_net_paid_amount(conn, bill_id)

        balance = round(bill["total_amount"] - already_paid, 2)

        if balance <= 0:
            raise HTTPException(
                400,
                "This bill is already fully paid"
            )

        if data.amount > balance:
            raise HTTPException(
                400,
                f"Payment exceeds remaining balance: {balance:.2f}"
            )

        cursor = conn.execute(
            """
            INSERT INTO payments (
                bill_id, amount, payment_method
            )
            VALUES (?, ?, ?)
            """,
            (bill_id, data.amount, data.payment_method)
        )

        payment_id = cursor.lastrowid

        total_paid = round(already_paid + data.amount, 2)

        payment_status = calculate_payment_status(
            total_paid,
            bill["total_amount"]
        )

        remaining_balance = round(
            bill["total_amount"] - total_paid, 2
        )

        conn.execute(
            """
            UPDATE bills
            SET payment_status = ?
            WHERE bill_id = ?
            """,
            (payment_status, bill_id)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.Error:
        conn.rollback()
        raise HTTPException(
            500,
            "Database error while processing payment"
        )

    except Exception:
        conn.rollback()
        raise HTTPException(
            500,
            "Unexpected error while processing payment"
        )

    finally:
        conn.close()

    write_payment_audit(
        "MAKE_PAYMENT",
        "payments",
        payment_id,
        (
            f"Bill ID: {bill_id}, "
            f"Amount: {data.amount}, "
            f"Method: {data.payment_method}"
        )
    )

    return {
        "message": "Payment recorded successfully",
        "payment_id": payment_id,
        "amount_paid_now": data.amount,
        "total_paid": total_paid,
        "remaining_balance": remaining_balance,
        "payment_status": payment_status
    }


@router.get("/bills/{bill_id}")
def get_payment_history(bill_id: int):

    if bill_id <= 0:
        raise HTTPException(400, "Invalid bill ID")

    conn = get_connection()

    try:
        bill = conn.execute(
            """
            SELECT bill_id, total_amount, payment_status
            FROM bills
            WHERE bill_id = ?
            """,
            (bill_id,)
        ).fetchone()

        if bill is None:
            raise HTTPException(404, "Bill not found")

        rows = conn.execute(
            """
            SELECT *
            FROM payments
            WHERE bill_id = ?
            ORDER BY payment_id DESC
            """,
            (bill_id,)
        ).fetchall()

        net_paid = get_net_paid_amount(conn, bill_id)

        return {
            "bill_id": bill_id,
            "bill_total": bill["total_amount"],
            "payment_status": bill["payment_status"],
            "total_net_paid": net_paid,
            "remaining_balance": round(
                bill["total_amount"] - net_paid, 2
            ),
            "payments": [dict(row) for row in rows]
        }

    except HTTPException:
        raise

    except sqlite3.Error:
        raise HTTPException(
            500,
            "Database error while retrieving payment history"
        )

    finally:
        conn.close()


@router.post("/{payment_id}/refund")
def refund_payment(payment_id: int, data: RefundInput):

    if payment_id <= 0:
        raise HTTPException(400, "Invalid payment ID")

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        payment = conn.execute(
            """
            SELECT payment_id, bill_id, amount
            FROM payments
            WHERE payment_id = ?
            """,
            (payment_id,)
        ).fetchone()

        if payment is None:
            raise HTTPException(404, "Payment not found")

        already_refunded = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM refunds
            WHERE payment_id = ?
            """,
            (payment_id,)
        ).fetchone()["total"]

        remaining_refundable = round(
            payment["amount"] - already_refunded, 2
        )

        if remaining_refundable <= 0:
            raise HTTPException(
                400,
                "This payment has already been fully refunded"
            )

        if data.amount > remaining_refundable:
            raise HTTPException(
                400,
                f"Refund exceeds refundable amount: "
                f"{remaining_refundable:.2f}"
            )

        cursor = conn.execute(
            """
            INSERT INTO refunds (
                payment_id, amount, reason
            )
            VALUES (?, ?, ?)
            """,
            (payment_id, data.amount, data.reason)
        )

        refund_id = cursor.lastrowid
        bill_id = payment["bill_id"]

        total_paid = get_net_paid_amount(conn, bill_id)

        bill = conn.execute(
            """
            SELECT total_amount
            FROM bills
            WHERE bill_id = ?
            """,
            (bill_id,)
        ).fetchone()

        if bill is None:
            raise HTTPException(404, "Related bill not found")

        payment_status = calculate_payment_status(
            total_paid,
            bill["total_amount"]
        )

        if total_paid <= 0:
            original_payments = conn.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM payments
                WHERE bill_id = ?
                """,
                (bill_id,)
            ).fetchone()["total"]

            if original_payments > 0:
                payment_status = "Refunded"

        conn.execute(
            """
            UPDATE bills
            SET payment_status = ?
            WHERE bill_id = ?
            """,
            (payment_status, bill_id)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.Error:
        conn.rollback()
        raise HTTPException(
            500,
            "Database error while processing refund"
        )

    except Exception:
        conn.rollback()
        raise HTTPException(
            500,
            "Unexpected error while processing refund"
        )

    finally:
        conn.close()

    write_payment_audit(
        "REFUND_PAYMENT",
        "refunds",
        refund_id,
        (
            f"Payment ID: {payment_id}, "
            f"Amount: {data.amount}, "
            f"Reason: {data.reason}"
        )
    )

    return {
        "message": "Refund recorded successfully",
        "refund_id": refund_id,
        "payment_id": payment_id,
        "refunded_amount": data.amount,
        "remaining_paid_amount": total_paid,
        "bill_payment_status": payment_status
    }


@router.get("/{payment_id}/refunds")
def get_refunds(payment_id: int):

    if payment_id <= 0:
        raise HTTPException(400, "Invalid payment ID")

    conn = get_connection()

    try:
        payment = conn.execute(
            """
            SELECT payment_id
            FROM payments
            WHERE payment_id = ?
            """,
            (payment_id,)
        ).fetchone()

        if payment is None:
            raise HTTPException(404, "Payment not found")

        rows = conn.execute(
            """
            SELECT *
            FROM refunds
            WHERE payment_id = ?
            ORDER BY refund_id DESC
            """,
            (payment_id,)
        ).fetchall()

        return [dict(row) for row in rows]

    except HTTPException:
        raise

    except sqlite3.Error:
        raise HTTPException(
            500,
            "Database error while retrieving refund history"
        )

    finally:
        conn.close()

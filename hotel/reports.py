
from fastapi import APIRouter, Query

from database import get_connection


router = APIRouter(
    prefix="/reports",
    tags=["Reports"]
)


@router.get("/dashboard")
def dashboard_report():

    conn = get_connection()

    try:
        customers = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM customers
            """
        ).fetchone()["total"]

        rooms = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM rooms
            """
        ).fetchone()["total"]

        bookings = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            """
        ).fetchone()["total"]

        active_bookings = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM bookings
            WHERE status IN ('Booked', 'Checked-in')
            """
        ).fetchone()["total"]

        occupied_rooms = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM rooms
            WHERE status = 'Occupied'
            """
        ).fetchone()["total"]

        total_payments = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM payments
            """
        ).fetchone()["total"]

        total_refunds = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM refunds
            """
        ).fetchone()["total"]

        net_revenue = total_payments - total_refunds

        return {
            "total_customers": customers,
            "total_rooms": rooms,
            "total_bookings": bookings,
            "active_bookings": active_bookings,
            "occupied_rooms": occupied_rooms,
            "total_payments": round(total_payments, 2),
            "total_refunds": round(total_refunds, 2),
            "net_revenue": round(net_revenue, 2)
        }

    finally:
        conn.close()


@router.get("/monthly-revenue")
def monthly_revenue():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            WITH monthly_payments AS (
                SELECT
                    strftime('%Y-%m', payment_date) AS month,
                    SUM(amount) AS total_payments
                FROM payments
                GROUP BY strftime('%Y-%m', payment_date)
            ),

            monthly_refunds AS (
                SELECT
                    strftime('%Y-%m', refund_date) AS month,
                    SUM(amount) AS total_refunds
                FROM refunds
                GROUP BY strftime('%Y-%m', refund_date)
            ),

            all_months AS (
                SELECT month FROM monthly_payments

                UNION

                SELECT month FROM monthly_refunds
            )

            SELECT
                all_months.month,

                ROUND(
                    COALESCE(monthly_payments.total_payments, 0),
                    2
                ) AS total_payments,

                ROUND(
                    COALESCE(monthly_refunds.total_refunds, 0),
                    2
                ) AS total_refunds,

                ROUND(
                    COALESCE(monthly_payments.total_payments, 0)
                    -
                    COALESCE(monthly_refunds.total_refunds, 0),
                    2
                ) AS revenue

            FROM all_months

            LEFT JOIN monthly_payments
                ON all_months.month = monthly_payments.month

            LEFT JOIN monthly_refunds
                ON all_months.month = monthly_refunds.month

            ORDER BY all_months.month
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


@router.get("/bookings")
def booking_report():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                status,
                COUNT(*) AS total_bookings
            FROM bookings
            GROUP BY status
            ORDER BY status
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


@router.get("/room-status")
def room_status_report():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                status,
                COUNT(*) AS total_rooms
            FROM rooms
            GROUP BY status
            ORDER BY status
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


@router.get("/payments")
def payment_report():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                payment_method,
                COUNT(*) AS total_transactions,
                ROUND(COALESCE(SUM(amount), 0), 2) AS total_amount
            FROM payments
            GROUP BY payment_method
            ORDER BY total_amount DESC
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


@router.get("/refunds")
def refund_report():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                reason,
                COUNT(*) AS total_refunds,
                ROUND(COALESCE(SUM(amount), 0), 2) AS total_amount
            FROM refunds
            GROUP BY reason
            ORDER BY total_amount DESC
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


@router.get("/revenue-by-payment-method")
def revenue_by_payment_method():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                p.payment_method,

                COUNT(p.payment_id)
                    AS total_transactions,

                ROUND(SUM(p.amount), 2)
                    AS total_payments,

                ROUND(
                    COALESCE(SUM(r.refund_amount), 0),
                    2
                ) AS total_refunds

            FROM payments p

            LEFT JOIN (
                SELECT
                    payment_id,
                    SUM(amount) AS refund_amount
                FROM refunds
                GROUP BY payment_id
            ) r
                ON p.payment_id = r.payment_id

            GROUP BY p.payment_method

            ORDER BY total_payments DESC
            """
        ).fetchall()

        return [
            {
                **dict(row),
                "net_amount": round(
                    row["total_payments"] - row["total_refunds"],
                    2
                )
            }
            for row in rows
        ]

    finally:
        conn.close()


@router.get("/top-customers")
def top_customers(
    limit: int = Query(default=10, ge=1, le=100)
):

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                c.customer_id,
                c.full_name,
                c.phone,

                COUNT(b.booking_id)
                    AS total_bookings,

                ROUND(
                    COALESCE(SUM(bl.total_amount), 0),
                    2
                ) AS total_billed

            FROM customers c

            LEFT JOIN bookings b
                ON c.customer_id = b.customer_id

            LEFT JOIN bills bl
                ON b.booking_id = bl.booking_id

            GROUP BY
                c.customer_id,
                c.full_name,
                c.phone

            ORDER BY
                total_billed DESC,
                total_bookings DESC

            LIMIT ?
            """,
            (limit,)
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()

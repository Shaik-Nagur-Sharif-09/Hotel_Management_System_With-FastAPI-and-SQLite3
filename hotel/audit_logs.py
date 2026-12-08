
from fastapi import APIRouter, HTTPException, Query

from database import get_connection


router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit Logs"]
)


@router.get("/")
def get_all_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(
        default=None,
        min_length=1,
        max_length=100
    ),
    table_name: str | None = Query(
        default=None,
        min_length=1,
        max_length=100
    )
):
    conn = get_connection()

    try:
        conditions = []
        parameters = []

        # Action filter
        if action is not None:
            action = action.strip()

            if not action:
                raise HTTPException(
                    status_code=400,
                    detail="Action filter cannot be empty"
                )

            conditions.append("action = ?")
            parameters.append(action)

        # Table name filter
        if table_name is not None:
            table_name = table_name.strip()

            if not table_name:
                raise HTTPException(
                    status_code=400,
                    detail="Table name filter cannot be empty"
                )

            conditions.append("table_name = ?")
            parameters.append(table_name)

        where_clause = ""

        if conditions:
            where_clause = (
                "WHERE " + " AND ".join(conditions)
            )

        rows = conn.execute(
            f"""
            SELECT
                log_id,
                action,
                table_name,
                record_id,
                details,
                created_at
            FROM audit_logs
            {where_clause}
            ORDER BY log_id DESC
            LIMIT ? OFFSET ?
            """,
            parameters + [limit, offset]
        ).fetchall()

        total = conn.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM audit_logs
            {where_clause}
            """,
            parameters
        ).fetchone()["total"]

        logs = [
            dict(row) for row in rows
        ]

        return {
            "total_logs": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(logs) < total,
            "logs": logs
        }

    finally:
        conn.close()


@router.get("/{log_id}")
def get_audit_log(log_id: int):

    if log_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Audit log ID must be positive"
        )

    conn = get_connection()

    try:
        row = conn.execute(
            """
            SELECT
                log_id,
                action,
                table_name,
                record_id,
                details,
                created_at
            FROM audit_logs
            WHERE log_id = ?
            """,
            (log_id,)
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Audit log not found"
            )

        return dict(row)

    finally:
        conn.close()

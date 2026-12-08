
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/maintenance",
    tags=["Maintenance"]
)


class MaintenanceInput(BaseModel):

    room_id: int = Field(gt=0)

    issue_description: str = Field(
        min_length=3,
        max_length=500
    )

    @field_validator("issue_description")
    @classmethod
    def validate_description(cls, value):

        value = value.strip()

        if not value:
            raise ValueError(
                "Issue description cannot be empty"
            )

        return value


@router.post("/")
def report_issue(data: MaintenanceInput):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # Check room
        room = conn.execute(
            """
            SELECT id, status
            FROM rooms
            WHERE id = ?
            """,
            (data.room_id,)
        ).fetchone()

        if room is None:
            raise HTTPException(
                status_code=404,
                detail="Room not found"
            )

        if room["status"] == "Occupied":
            raise HTTPException(
                status_code=400,
                detail="Cannot report maintenance for an occupied room"
            )

        # Check active booking
        active_booking = conn.execute(
            """
            SELECT id
            FROM bookings
            WHERE room_id = ?
              AND status = 'Checked-in'
            LIMIT 1
            """,
            (data.room_id,)
        ).fetchone()

        if active_booking is not None:
            raise HTTPException(
                status_code=400,
                detail="Cannot report maintenance while a guest is checked in"
            )

        # Check existing open issue
        existing_issue = conn.execute(
            """
            SELECT id
            FROM maintenance
            WHERE room_id = ?
              AND status = 'Open'
            LIMIT 1
            """,
            (data.room_id,)
        ).fetchone()

        if existing_issue:
            raise HTTPException(
                status_code=409,
                detail="Room already has an open maintenance issue"
            )

        # Create maintenance record
        cursor = conn.execute(
            """
            INSERT INTO maintenance (
                room_id,
                issue_description,
                status
            )
            VALUES (?, ?, 'Open')
            """,
            (
                data.room_id,
                data.issue_description
            )
        )

        maintenance_id = cursor.lastrowid

        # Mark room under maintenance
        conn.execute(
            """
            UPDATE rooms
            SET status = 'Maintenance'
            WHERE id = ?
            """,
            (data.room_id,)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to report maintenance issue"
        )

    finally:
        conn.close()

    log_action(
        "REPORT_MAINTENANCE",
        "maintenance",
        maintenance_id,
        (
            f"Room ID: {data.room_id}, "
            f"Issue: {data.issue_description}"
        )
    )

    return {
        "message": "Maintenance issue reported successfully",
        "maintenance_id": maintenance_id,
        "room_id": data.room_id,
        "status": "Open"
    }


@router.get("/")
def get_maintenance_records():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                m.*,
                r.room_number
            FROM maintenance m
            JOIN rooms r
                ON m.room_id = r.id
            ORDER BY m.id DESC
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


@router.get("/{maintenance_id}")
def get_maintenance_issue(maintenance_id: int):

    if maintenance_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Maintenance ID must be greater than zero"
        )

    conn = get_connection()

    try:
        issue = conn.execute(
            """
            SELECT
                m.*,
                r.room_number
            FROM maintenance m
            JOIN rooms r
                ON m.room_id = r.id
            WHERE m.id = ?
            """,
            (maintenance_id,)
        ).fetchone()

        if issue is None:
            raise HTTPException(
                status_code=404,
                detail="Maintenance issue not found"
            )

        return dict(issue)

    finally:
        conn.close()


@router.patch("/{maintenance_id}/resolve")
def resolve_issue(maintenance_id: int):

    if maintenance_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Maintenance ID must be greater than zero"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # Check maintenance issue
        issue = conn.execute(
            """
            SELECT id, room_id, status
            FROM maintenance
            WHERE id = ?
            """,
            (maintenance_id,)
        ).fetchone()

        if issue is None:
            raise HTTPException(
                status_code=404,
                detail="Maintenance issue not found"
            )

        if issue["status"] != "Open":
            raise HTTPException(
                status_code=400,
                detail="Maintenance issue is not open"
            )

        # Resolve issue
        conn.execute(
            """
            UPDATE maintenance
            SET status = 'Resolved'
            WHERE id = ?
            """,
            (maintenance_id,)
        )

        # Check remaining open maintenance issues
        another_issue = conn.execute(
            """
            SELECT id
            FROM maintenance
            WHERE room_id = ?
              AND status = 'Open'
            LIMIT 1
            """,
            (issue["room_id"],)
        ).fetchone()

        if another_issue is not None:

            room_status = "Maintenance"

        else:

            # Check checked-in booking
            active_booking = conn.execute(
                """
                SELECT id
                FROM bookings
                WHERE room_id = ?
                  AND status = 'Checked-in'
                LIMIT 1
                """,
                (issue["room_id"],)
            ).fetchone()

            if active_booking is not None:

                room_status = "Occupied"

            else:

                # Check existing pending housekeeping task
                pending_task = conn.execute(
                    """
                    SELECT id
                    FROM housekeeping
                    WHERE room_id = ?
                      AND status = 'Pending'
                    LIMIT 1
                    """,
                    (issue["room_id"],)
                ).fetchone()

                if pending_task is None:

                    # Create housekeeping task
                    conn.execute(
                        """
                        INSERT INTO housekeeping (
                            room_id,
                            task_description,
                            status
                        )
                        VALUES (?, ?, 'Pending')
                        """,
                        (
                            issue["room_id"],
                            "Cleaning after maintenance"
                        )
                    )

                # Room needs cleaning before becoming available
                room_status = "Cleaning"

        # Update room status
        conn.execute(
            """
            UPDATE rooms
            SET status = ?
            WHERE id = ?
            """,
            (
                room_status,
                issue["room_id"]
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
            detail="Unable to resolve maintenance issue"
        )

    finally:
        conn.close()

    log_action(
        "RESOLVE_MAINTENANCE",
        "maintenance",
        maintenance_id,
        (
            f"Room ID: {issue['room_id']}, "
            f"Room status: {room_status}"
        )
    )

    return {
        "message": "Maintenance issue resolved successfully",
        "maintenance_id": maintenance_id,
        "room_id": issue["room_id"],
        "room_status": room_status
    }
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/maintenance",
    tags=["Maintenance"]
)


class MaintenanceInput(BaseModel):

    room_id: int = Field(gt=0)

    issue_description: str = Field(
        min_length=3,
        max_length=500
    )

    @field_validator("issue_description")
    @classmethod
    def validate_description(cls, value):

        value = value.strip()

        if len(value) < 3:
            raise ValueError(
                "Issue description must contain at least 3 characters"
            )

        return value


# -------------------------------------------------
# 1. REPORT MAINTENANCE ISSUE
# -------------------------------------------------

@router.post("/")
def report_issue(data: MaintenanceInput):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        room = conn.execute(
            """
            SELECT room_id, status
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

        if room["status"] == "Occupied":
            raise HTTPException(
                status_code=400,
                detail="Cannot report maintenance for an occupied room"
            )

        active_booking = conn.execute(
            """
            SELECT booking_id
            FROM bookings
            WHERE room_id = ?
              AND status = 'Checked-in'
            LIMIT 1
            """,
            (data.room_id,)
        ).fetchone()

        if active_booking is not None:
            raise HTTPException(
                status_code=400,
                detail="Cannot report maintenance while a guest is checked in"
            )

        existing_issue = conn.execute(
            """
            SELECT maintenance_id
            FROM maintenance
            WHERE room_id = ?
              AND status = 'Open'
            LIMIT 1
            """,
            (data.room_id,)
        ).fetchone()

        if existing_issue:
            raise HTTPException(
                status_code=409,
                detail="Room already has an open maintenance issue"
            )

        cursor = conn.execute(
            """
            INSERT INTO maintenance (
                room_id,
                issue_description,
                status
            )
            VALUES (?, ?, 'Open')
            """,
            (
                data.room_id,
                data.issue_description
            )
        )

        maintenance_id = cursor.lastrowid

        conn.execute(
            """
            UPDATE rooms
            SET status = 'Maintenance'
            WHERE room_id = ?
            """,
            (data.room_id,)
        )

        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to report maintenance issue"
        )

    finally:
        conn.close()

    log_action(
        "REPORT_MAINTENANCE",
        "maintenance",
        maintenance_id,
        (
            f"Room ID: {data.room_id}, "
            f"Issue: {data.issue_description}"
        )
    )

    return {
        "message": "Maintenance issue reported successfully",
        "maintenance_id": maintenance_id,
        "room_id": data.room_id,
        "status": "Open"
    }


# -------------------------------------------------
# 2. GET ALL MAINTENANCE RECORDS
# -------------------------------------------------

@router.get("/")
def get_maintenance_records():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                m.*,
                r.room_number
            FROM maintenance m
            JOIN rooms r
                ON m.room_id = r.room_id
            ORDER BY m.maintenance_id DESC
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


# -------------------------------------------------
# 3. GET MAINTENANCE ISSUE BY ID
# -------------------------------------------------

@router.get("/{maintenance_id}")
def get_maintenance_issue(maintenance_id: int):

    if maintenance_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Maintenance ID must be greater than zero"
        )

    conn = get_connection()

    try:
        issue = conn.execute(
            """
            SELECT
                m.*,
                r.room_number
            FROM maintenance m
            JOIN rooms r
                ON m.room_id = r.room_id
            WHERE m.maintenance_id = ?
            """,
            (maintenance_id,)
        ).fetchone()

        if issue is None:
            raise HTTPException(
                status_code=404,
                detail="Maintenance issue not found"
            )

        return dict(issue)

    finally:
        conn.close()


# -------------------------------------------------
# 4. RESOLVE MAINTENANCE ISSUE
# -------------------------------------------------

@router.patch("/{maintenance_id}/resolve")
def resolve_issue(maintenance_id: int):

    if maintenance_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Maintenance ID must be greater than zero"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        issue = conn.execute(
            """
            SELECT
                maintenance_id,
                room_id,
                status
            FROM maintenance
            WHERE maintenance_id = ?
            """,
            (maintenance_id,)
        ).fetchone()

        if issue is None:
            raise HTTPException(
                status_code=404,
                detail="Maintenance issue not found"
            )

        if issue["status"] != "Open":
            raise HTTPException(
                status_code=400,
                detail="Maintenance issue is not open"
            )

        conn.execute(
            """
            UPDATE maintenance
            SET
                status = 'Resolved',
                resolved_at = CURRENT_TIMESTAMP
            WHERE maintenance_id = ?
            """,
            (maintenance_id,)
        )

        # Check other open maintenance issues
        another_issue = conn.execute(
            """
            SELECT maintenance_id
            FROM maintenance
            WHERE room_id = ?
              AND status = 'Open'
            LIMIT 1
            """,
            (issue["room_id"],)
        ).fetchone()

        if another_issue is not None:

            room_status = "Maintenance"

        else:

            # Check whether guest is currently checked in
            active_booking = conn.execute(
                """
                SELECT booking_id
                FROM bookings
                WHERE room_id = ?
                  AND status = 'Checked-in'
                LIMIT 1
                """,
                (issue["room_id"],)
            ).fetchone()

            if active_booking is not None:

                room_status = "Occupied"

            else:

                # Check pending housekeeping task
                pending_task = conn.execute(
                    """
                    SELECT task_id
                    FROM housekeeping
                    WHERE room_id = ?
                      AND status = 'Pending'
                    LIMIT 1
                    """,
                    (issue["room_id"],)
                ).fetchone()

                if pending_task is None:

                    conn.execute(
                        """
                        INSERT INTO housekeeping (
                            room_id,
                            task_description,
                            status
                        )
                        VALUES (?, ?, 'Pending')
                        """,
                        (
                            issue["room_id"],
                            "Cleaning after maintenance"
                        )
                    )

                room_status = "Cleaning"

        conn.execute(
            """
            UPDATE rooms
            SET status = ?
            WHERE room_id = ?
            """,
            (
                room_status,
                issue["room_id"]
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
            detail="Unable to resolve maintenance issue"
        )

    finally:
        conn.close()

    log_action(
        "RESOLVE_MAINTENANCE",
        "maintenance",
        maintenance_id,
        (
            f"Room ID: {issue['room_id']}, "
            f"Room status: {room_status}"
        )
    )

    return {
        "message": "Maintenance issue resolved successfully",
        "maintenance_id": maintenance_id,
        "room_id": issue["room_id"],
        "room_status": room_status
    }


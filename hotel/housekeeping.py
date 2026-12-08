
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/housekeeping",
    tags=["Housekeeping"]
)


class HousekeepingInput(BaseModel):

    room_id: int = Field(gt=0)

    task_description: str = Field(
        default="Room cleaning",
        min_length=3,
        max_length=300
    )

    @field_validator("task_description")
    @classmethod
    def validate_description(cls, value):

        value = value.strip()

        if len(value) < 3:
            raise ValueError(
                "Task description must contain at least 3 characters"
            )

        return value


# -------------------------------------------------
# HELPER: CHECK OPEN MAINTENANCE
# -------------------------------------------------

def has_open_maintenance(conn, room_id):

    maintenance = conn.execute(
        """
        SELECT maintenance_id
        FROM maintenance
        WHERE room_id = ?
          AND status = 'Open'
        LIMIT 1
        """,
        (room_id,)
    ).fetchone()

    return maintenance is not None


# -------------------------------------------------
# HELPER: CHECK CHECKED-IN BOOKING
# -------------------------------------------------

def has_checked_in_booking(conn, room_id):

    booking = conn.execute(
        """
        SELECT booking_id
        FROM bookings
        WHERE room_id = ?
          AND status = 'Checked-in'
        LIMIT 1
        """,
        (room_id,)
    ).fetchone()

    return booking is not None


# -------------------------------------------------
# 1. CREATE HOUSEKEEPING TASK
# -------------------------------------------------

@router.post("/")
def create_task(data: HousekeepingInput):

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
                detail="Cannot create housekeeping task for an occupied room"
            )

        if has_checked_in_booking(conn, data.room_id):
            raise HTTPException(
                status_code=400,
                detail="Cannot create housekeeping task while a guest is checked in"
            )

        if room["status"] == "Maintenance":
            raise HTTPException(
                status_code=400,
                detail="Room is under maintenance"
            )

        if has_open_maintenance(conn, data.room_id):
            raise HTTPException(
                status_code=400,
                detail="Resolve maintenance before housekeeping"
            )

        existing_task = conn.execute(
            """
            SELECT task_id
            FROM housekeeping
            WHERE room_id = ?
              AND status = 'Pending'
            LIMIT 1
            """,
            (data.room_id,)
        ).fetchone()

        if existing_task:
            raise HTTPException(
                status_code=409,
                detail="A pending housekeeping task already exists"
            )

        cursor = conn.execute(
            """
            INSERT INTO housekeeping (
                room_id,
                task_description,
                status
            )
            VALUES (?, ?, 'Pending')
            """,
            (
                data.room_id,
                data.task_description
            )
        )

        task_id = cursor.lastrowid

        if room["status"] == "Available":
            conn.execute(
                """
                UPDATE rooms
                SET status = 'Cleaning'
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
            detail="Unable to create housekeeping task"
        )

    finally:
        conn.close()

    log_action(
        "CREATE_HOUSEKEEPING_TASK",
        "housekeeping",
        task_id,
        (
            f"Room ID: {data.room_id}, "
            f"Task: {data.task_description}"
        )
    )

    return {
        "message": "Housekeeping task created successfully",
        "task_id": task_id,
        "room_id": data.room_id,
        "status": "Pending"
    }


# -------------------------------------------------
# 2. GET ALL HOUSEKEEPING TASKS
# -------------------------------------------------

@router.get("/")
def get_all_tasks():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                h.*,
                r.room_number
            FROM housekeeping h
            JOIN rooms r
                ON h.room_id = r.room_id
            ORDER BY h.task_id DESC
            """
        ).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:
        conn.close()


# -------------------------------------------------
# 3. GET HOUSEKEEPING TASK BY ID
# -------------------------------------------------

@router.get("/{task_id}")
def get_task(task_id: int):

    if task_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Task ID must be greater than zero"
        )

    conn = get_connection()

    try:
        task = conn.execute(
            """
            SELECT
                h.*,
                r.room_number
            FROM housekeeping h
            JOIN rooms r
                ON h.room_id = r.room_id
            WHERE h.task_id = ?
            """,
            (task_id,)
        ).fetchone()

        if task is None:
            raise HTTPException(
                status_code=404,
                detail="Housekeeping task not found"
            )

        return dict(task)

    finally:
        conn.close()


# -------------------------------------------------
# 4. COMPLETE HOUSEKEEPING TASK
# -------------------------------------------------

@router.patch("/{task_id}/complete")
def complete_task(task_id: int):

    if task_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Task ID must be greater than zero"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        task = conn.execute(
            """
            SELECT
                task_id,
                room_id,
                status
            FROM housekeeping
            WHERE task_id = ?
            """,
            (task_id,)
        ).fetchone()

        if task is None:
            raise HTTPException(
                status_code=404,
                detail="Housekeeping task not found"
            )

        if task["status"] == "Completed":
            raise HTTPException(
                status_code=400,
                detail="Task is already completed"
            )

        room = conn.execute(
            """
            SELECT room_id, status
            FROM rooms
            WHERE room_id = ?
            """,
            (task["room_id"],)
        ).fetchone()

        if room is None:
            raise HTTPException(
                status_code=404,
                detail="Related room not found"
            )

        if room["status"] == "Occupied":
            raise HTTPException(
                status_code=400,
                detail="Cannot complete housekeeping while room is occupied"
            )

        if has_checked_in_booking(conn, task["room_id"]):
            raise HTTPException(
                status_code=400,
                detail="Cannot complete housekeeping while a guest is checked in"
            )

        maintenance_exists = has_open_maintenance(
            conn,
            task["room_id"]
        )

        other_pending_task = conn.execute(
            """
            SELECT task_id
            FROM housekeeping
            WHERE room_id = ?
              AND status = 'Pending'
              AND task_id != ?
            LIMIT 1
            """,
            (
                task["room_id"],
                task_id
            )
        ).fetchone()

        conn.execute(
            """
            UPDATE housekeeping
            SET
                status = 'Completed',
                completed_at = CURRENT_TIMESTAMP
            WHERE task_id = ?
            """,
            (task_id,)
        )

        if maintenance_exists:

            new_room_status = "Maintenance"

        elif other_pending_task is not None:

            new_room_status = "Cleaning"

        else:

            new_room_status = "Available"

        conn.execute(
            """
            UPDATE rooms
            SET status = ?
            WHERE room_id = ?
              AND status != 'Occupied'
            """,
            (
                new_room_status,
                task["room_id"]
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
            detail="Unable to complete housekeeping task"
        )

    finally:
        conn.close()

    log_action(
        "COMPLETE_HOUSEKEEPING",
        "housekeeping",
        task_id,
        (
            f"Room ID: {task['room_id']}, "
            f"Room status: {new_room_status}"
        )
    )

    return {
        "message": "Housekeeping task completed successfully",
        "task_id": task_id,
        "room_id": task["room_id"],
        "status": "Completed",
        "room_status": new_room_status
    }


from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from database import initialize_database, get_connection

from hotel import (
    customers,
    rooms,
    bookings,
    services,
    billing,
    payments,
    membership,
    loyalty,
    housekeeping,
    maintenance,
    waitlist,
    recommendations,
    reports,
    audit_logs
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database before application startup."""
    initialize_database()

    yield


app = FastAPI(
    title="Hotel Management System With FastAPI",
    description=(
        "Hotel Management System Backend Built by using "
        "Python, FastAPI and SQLite3."
    ),
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/", tags=["Home"])
def home():
    return {
        "message": "Welcome to Advanced Hotel Reservation System",
        "status": "Running",
        "documentation": "/docs"
    }


@app.get("/health", tags=["Health"])
def health_check():
    conn = None

    try:
        conn = get_connection()

        conn.execute("SELECT 1").fetchone()

        tables = conn.execute(
            """
            SELECT COUNT(*)
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            """
        ).fetchone()[0]

        if tables != 14:
            raise HTTPException(
                status_code=503,
                detail="Database tables are not fully initialized"
            )

        return {
            "status": "Healthy",
            "database": "Connected",
            "tables": tables
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed"
        )

    finally:
        if conn is not None:
            conn.close()


# Register API routers

app.include_router(customers.router)
app.include_router(rooms.router)
app.include_router(bookings.router)
app.include_router(services.router)
app.include_router(billing.router)
app.include_router(payments.router)
app.include_router(membership.router)
app.include_router(loyalty.router)
app.include_router(housekeeping.router)
app.include_router(maintenance.router)
app.include_router(waitlist.router)
app.include_router(recommendations.router)
app.include_router(reports.router)
app.include_router(audit_logs.router)

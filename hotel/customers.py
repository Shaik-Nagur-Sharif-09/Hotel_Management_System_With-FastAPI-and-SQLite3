from datetime import date
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from database import get_connection, log_action


router = APIRouter(
    prefix="/customers",
    tags=["Customers"]
)


class CustomerInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=7, max_length=16)
    email: str | None = Field(default=None, max_length=150)
    address: str | None = Field(default=None, max_length=300)
    date_of_birth: str | None = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 characters")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone_number(cls, value):
        value = value.strip()

        if not value.replace("+", "").isdigit():
            raise ValueError("Phone number must contain digits and optional +")

        if value.count("+") > 1 or ("+" in value and not value.startswith("+")):
            raise ValueError("Invalid phone number format")

        digits = value.replace("+", "")
        if not 7 <= len(digits) <= 15:
            raise ValueError("Phone number must contain 7 to 15 digits")

        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        if value is None:
            return None

        value = value.strip()
        if not value:
            return None

        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("Invalid email address")

        return value

    @field_validator("address")
    @classmethod
    def validate_address(cls, value):
        if value is None:
            return None

        value = value.strip()
        return value or None

    @field_validator("date_of_birth")
    @classmethod
    def validate_date_of_birth(cls, value):
        if value is None or not value.strip():
            return None

        try:
            birth_date = date.fromisoformat(value)
        except ValueError:
            raise ValueError("Date of birth must be YYYY-MM-DD")

        if birth_date > date.today():
            raise ValueError("Date of birth cannot be in the future")

        return birth_date.isoformat()


def check_duplicate_customer(
    connection,
    phone,
    email,
    exclude_id=None
):
    query = """
        SELECT customer_id
        FROM customers
        WHERE phone = ?
    """
    params = [phone]

    if exclude_id is not None:
        query += " AND customer_id != ?"
        params.append(exclude_id)

    if connection.execute(query, params).fetchone():
        raise HTTPException(
            status_code=409,
            detail="Phone number already registered"
        )

    if email:
        query = """
            SELECT customer_id
            FROM customers
            WHERE LOWER(email) = LOWER(?)
        """
        params = [email]

        if exclude_id is not None:
            query += " AND customer_id != ?"
            params.append(exclude_id)

        if connection.execute(query, params).fetchone():
            raise HTTPException(
                status_code=409,
                detail="Email already registered"
            )


def write_customer_audit(action, customer_id, details):
    """
    Audit failure should not turn a successful customer operation
    into a failed API response.
    """
    try:
        log_action(action, "customers", customer_id, details)
    except Exception:
        # Audit failure can be logged by the application's logger.
        pass


@router.post("/")
def create_customer(data: CustomerInput):
    connection = get_connection()

    try:
        check_duplicate_customer(
            connection,
            data.phone,
            data.email
        )

        cursor = connection.execute(
            """
            INSERT INTO customers (
                full_name,
                phone,
                email,
                address,
                date_of_birth
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                data.full_name,
                data.phone,
                data.email,
                data.address,
                data.date_of_birth
            )
        )

        customer_id = cursor.lastrowid
        connection.commit()

        write_customer_audit(
            "CREATE",
            customer_id,
            data.full_name
        )

        return {
            "message": "Customer registered successfully",
            "customer_id": customer_id
        }

    except HTTPException:
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        message = str(error).lower()

        if "unique constraint failed" in message:
            raise HTTPException(
                status_code=409,
                detail="Phone number or email already registered"
            )

        raise HTTPException(
            status_code=409,
            detail="Customer data conflicts with existing records"
        )

    except sqlite3.Error as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while registering customer: {error}"
        )

    except Exception as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to register customer: {error}"
        )

    finally:
        connection.close()


@router.get("/")
def get_customers():
    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT *
            FROM customers
            ORDER BY customer_id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve customers: {error}"
        )

    finally:
        connection.close()


@router.get("/{customer_id}")
def get_customer(customer_id: int):
    connection = get_connection()

    try:
        row = connection.execute(
            """
            SELECT *
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        return dict(row)

    except HTTPException:
        raise

    except sqlite3.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve customer: {error}"
        )

    finally:
        connection.close()


@router.put("/{customer_id}")
def update_customer(customer_id: int, data: CustomerInput):
    connection = get_connection()

    try:
        existing = connection.execute(
            """
            SELECT customer_id
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        check_duplicate_customer(
            connection,
            data.phone,
            data.email,
            exclude_id=customer_id
        )

        connection.execute(
            """
            UPDATE customers
            SET full_name = ?,
                phone = ?,
                email = ?,
                address = ?,
                date_of_birth = ?
            WHERE customer_id = ?
            """,
            (
                data.full_name,
                data.phone,
                data.email,
                data.address,
                data.date_of_birth,
                customer_id
            )
        )

        connection.commit()

        write_customer_audit(
            "UPDATE",
            customer_id,
            data.full_name
        )

        return {
            "message": "Customer updated successfully",
            "customer_id": customer_id
        }

    except HTTPException:
        connection.rollback()
        raise

    except sqlite3.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="Phone number or email already registered"
        )

    except sqlite3.Error as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while updating customer: {error}"
        )

    except Exception as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to update customer: {error}"
        )

    finally:
        connection.close()


@router.delete("/{customer_id}")
def delete_customer(customer_id: int):
    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            DELETE FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Customer not found"
            )

        connection.commit()

        write_customer_audit(
            "DELETE",
            customer_id,
            "Customer deleted"
        )

        return {
            "message": "Customer deleted successfully",
            "customer_id": customer_id
        }

    except HTTPException:
        connection.rollback()
        raise

    except sqlite3.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="Customer cannot be deleted because related records exist"
        )

    except sqlite3.Error as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Database error while deleting customer: {error}"
        )

    except Exception as error:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to delete customer: {error}"
        )

    finally:
        connection.close()
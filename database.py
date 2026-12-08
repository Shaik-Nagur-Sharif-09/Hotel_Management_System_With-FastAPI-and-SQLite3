import sqlite3
from pathlib import Path

# Database file location
BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "hotel.db"


def get_connection():
    """Create and return a SQLite database connection."""

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def seed_default_rooms(connection):
    """Insert default rooms if the rooms table is empty."""

    count = connection.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    if count > 0:
        return

    default_rooms = [
        (
            "101",
            "Single",
            1500.0,
            1,
            "Available",
            "Cozy single room with free Wi-Fi, AC, and workspace"
        ),
        (
            "102",
            "Single",
            1500.0,
            1,
            "Available",
            "Comfortable single room with garden view and attached bath"
        ),
        (
            "103",
            "Double",
            2500.0,
            2,
            "Available",
            "Spacious double room with queen bed, smart TV, and balcony"
        ),
        (
            "104",
            "Double",
            2500.0,
            2,
            "Available",
            "Twin-bed double room ideal for friends or business travelers"
        ),
        (
            "201",
            "Deluxe",
            4000.0,
            2,
            "Available",
            "Deluxe room with king bed, mini-fridge, and city view"
        ),
        (
            "202",
            "Deluxe",
            4500.0,
            3,
            "Available",
            "Premium deluxe room with extra sofa bed and complimentary breakfast"
        ),
        (
            "301",
            "Suite",
            7000.0,
            4,
            "Available",
            "Executive suite with separate living area, bathtub, and panoramic view"
        ),
        (
            "302",
            "Suite",
            7500.0,
            4,
            "Available",
            "Luxury family suite with two bedrooms, dining space, and lounge access"
        ),
    ]

    connection.executemany(
        """
        INSERT INTO rooms (
            room_number,
            room_type,
            price_per_night,
            capacity,
            status,
            description
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        default_rooms
    )


def seed_default_services(connection):
    """Insert default hotel services if the service_catalog table is empty."""

    count = connection.execute("SELECT COUNT(*) FROM service_catalog").fetchone()[0]
    if count > 0:
        return

    default_services = [
        (
            "Buffet Breakfast",
            350.0,
            "Morning buffet breakfast with South Indian, North Indian, and continental dishes"
        ),
        (
            "Airport Pickup & Drop",
            1200.0,
            "Private AC cab transfer between airport and hotel"
        ),
        (
            "Express Laundry",
            400.0,
            "Same-day washing, drying, and steam ironing service"
        ),
        (
            "Spa & Wellness Session",
            2000.0,
            "60-minute relaxing full-body massage and steam session"
        ),
        (
            "Extra Bed",
            800.0,
            "Additional rollaway bed with fresh pillows and linen"
        ),
        (
            "In-Room Dining Dinner",
            650.0,
            "Chef special three-course dinner delivered to your room"
        ),
        (
            "Late Check-Out",
            1000.0,
            "Extended check-out up to 4:00 PM subject to availability"
        ),
        (
            "High-Speed Business Wi-Fi",
            250.0,
            "Dedicated high-bandwidth internet access for video calls and streaming"
        ),
    ]

    connection.executemany(
        """
        INSERT INTO service_catalog (
            service_name,
            price,
            description
        )
        VALUES (?, ?, ?)
        """,
        default_services
    )


def initialize_database():
    """Create all required hotel management tables."""

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # 1. Customers
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL UNIQUE,
                email TEXT UNIQUE,
                address TEXT,
                date_of_birth TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. Rooms
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rooms (
                room_id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_number TEXT NOT NULL UNIQUE,
                room_type TEXT NOT NULL,
                price_per_night REAL NOT NULL CHECK (price_per_night >= 0),
                capacity INTEGER NOT NULL CHECK (capacity > 0),
                status TEXT NOT NULL DEFAULT 'Available',
                description TEXT
            )
        """)

        # 3. Bookings
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                room_id INTEGER NOT NULL,
                check_in_date TEXT NOT NULL,
                check_out_date TEXT NOT NULL,
                room_price_per_night REAL NOT NULL
                    CHECK (room_price_per_night >= 0),
                status TEXT NOT NULL DEFAULT 'Booked'
                    CHECK (status IN (
                        'Booked',
                        'Checked-in',
                        'Checked-out',
                        'Cancelled'
                    )),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id),

                FOREIGN KEY (room_id)
                    REFERENCES rooms(room_id),

                CHECK (check_out_date > check_in_date)
            )
        """)

        # 4. Service catalog
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS service_catalog (
                service_id INTEGER PRIMARY KEY AUTOINCREMENT,
                service_name TEXT NOT NULL UNIQUE,
                price REAL NOT NULL CHECK (price >= 0),
                description TEXT
            )
        """)

        # 5. Services attached to bookings
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS booking_services (
                booking_service_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER NOT NULL,
                service_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1
                    CHECK (quantity > 0),
                total_price REAL NOT NULL CHECK (total_price >= 0),

                FOREIGN KEY (booking_id)
                    REFERENCES bookings(booking_id),

                FOREIGN KEY (service_id)
                    REFERENCES service_catalog(service_id)
            )
        """)

        # 6. Bills
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bills (
                bill_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER NOT NULL UNIQUE,
                room_amount REAL NOT NULL CHECK (room_amount >= 0),
                service_amount REAL NOT NULL DEFAULT 0
                    CHECK (service_amount >= 0),
                tax_amount REAL NOT NULL DEFAULT 0
                    CHECK (tax_amount >= 0),
                discount_amount REAL NOT NULL DEFAULT 0
                    CHECK (discount_amount >= 0),
                total_amount REAL NOT NULL CHECK (total_amount >= 0),
                payment_status TEXT NOT NULL DEFAULT 'Unpaid',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (booking_id)
                    REFERENCES bookings(booking_id)
            )
        """)

        # 7. Payments
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id INTEGER NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                payment_method TEXT NOT NULL,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (bill_id)
                    REFERENCES bills(bill_id)
            )
        """)

        # 8. Refunds
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS refunds (
                refund_id INTEGER PRIMARY KEY AUTOINCREMENT,
                payment_id INTEGER NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                reason TEXT,
                refund_date TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (payment_id)
                    REFERENCES payments(payment_id)
            )
        """)

        # 9. Membership
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS membership (
                membership_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL UNIQUE,
                membership_level TEXT NOT NULL DEFAULT 'Bronze',
                joined_date TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
            )
        """)

        # 10. Loyalty transactions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS loyalty_transactions (
                transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                points INTEGER NOT NULL,
                transaction_type TEXT NOT NULL,
                description TEXT,
                transaction_date TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
            )
        """)

        # 11. Housekeeping
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS housekeeping (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                task_description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,

                FOREIGN KEY (room_id)
                    REFERENCES rooms(room_id)
            )
        """)

        # 12. Maintenance
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS maintenance (
                maintenance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                issue_description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                reported_at TEXT DEFAULT CURRENT_TIMESTAMP,
                resolved_at TEXT,

                FOREIGN KEY (room_id)
                    REFERENCES rooms(room_id)
            )
        """)

        # 13. Waitlist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS waitlist (
                waitlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                room_type TEXT NOT NULL,
                check_in_date TEXT NOT NULL,
                check_out_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Waiting',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id),

                CHECK (check_out_date > check_in_date)
            )
        """)

        # 14. Audit logs
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                table_name TEXT,
                record_id INTEGER,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Indexes for frequently used queries
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_booking_room_dates
            ON bookings(room_id, check_in_date, check_out_date)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_booking_customer
            ON bookings(customer_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_booking_status
            ON bookings(status)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_payment_bill
            ON payments(bill_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_refund_payment
            ON refunds(payment_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_audit_created
            ON audit_logs(created_at)
        """)

        # Populate default rooms and services if tables are empty
        seed_default_rooms(connection)
        seed_default_services(connection)

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def log_action(
    action,
    table_name=None,
    record_id=None,
    details=""
):
    """Record an action in the audit log."""

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO audit_logs (
                action,
                table_name,
                record_id,
                details
            )
            VALUES (?, ?, ?, ?)
        """, (
            action,
            table_name,
            record_id,
            details
        ))

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
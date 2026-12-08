
PRAGMA foreign_keys = ON;

-- 1. CUSTOMERS
CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    email TEXT UNIQUE,
    address TEXT,
    date_of_birth TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- 2. ROOMS
CREATE TABLE IF NOT EXISTS rooms (
    room_id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_number TEXT NOT NULL UNIQUE,
    room_type TEXT NOT NULL,
    price_per_night REAL NOT NULL CHECK (price_per_night >= 0),
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    status TEXT NOT NULL DEFAULT 'Available',
    description TEXT
);

-- 3. BOOKINGS
CREATE TABLE IF NOT EXISTS bookings (
    booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    room_id INTEGER NOT NULL,
    check_in_date TEXT NOT NULL,
    check_out_date TEXT NOT NULL,
    room_price_per_night REAL NOT NULL CHECK (room_price_per_night >= 0),
    status TEXT NOT NULL DEFAULT 'Booked'
        CHECK (status IN (
            'Booked', 'Checked-in', 'Checked-out', 'Cancelled'
        )),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (room_id) REFERENCES rooms(room_id),
    CHECK (check_out_date > check_in_date)
);

-- 4. SERVICE CATALOG
CREATE TABLE IF NOT EXISTS service_catalog (
    service_id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_name TEXT NOT NULL UNIQUE,
    price REAL NOT NULL CHECK (price >= 0),
    description TEXT
);

-- 5. BOOKING SERVICES
CREATE TABLE IF NOT EXISTS booking_services (
    booking_service_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL,
    service_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    total_price REAL NOT NULL CHECK (total_price >= 0),
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id),
    FOREIGN KEY (service_id) REFERENCES service_catalog(service_id)
);

-- 6. BILLS
CREATE TABLE IF NOT EXISTS bills (
    bill_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL UNIQUE,
    room_amount REAL NOT NULL CHECK (room_amount >= 0),
    service_amount REAL NOT NULL DEFAULT 0 CHECK (service_amount >= 0),
    tax_amount REAL NOT NULL DEFAULT 0 CHECK (tax_amount >= 0),
    discount_amount REAL NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    total_amount REAL NOT NULL CHECK (total_amount >= 0),
    payment_status TEXT NOT NULL DEFAULT 'Unpaid',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);

-- 7. PAYMENTS
CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    payment_method TEXT NOT NULL,
    payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bill_id) REFERENCES bills(bill_id)
);

-- 8. REFUNDS
CREATE TABLE IF NOT EXISTS refunds (
    refund_id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    reason TEXT,
    refund_date TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (payment_id) REFERENCES payments(payment_id)
);

-- 9. MEMBERSHIP
CREATE TABLE IF NOT EXISTS membership (
    membership_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL UNIQUE,
    membership_level TEXT NOT NULL DEFAULT 'Bronze',
    joined_date TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

-- 10. LOYALTY TRANSACTIONS
CREATE TABLE IF NOT EXISTS loyalty_transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    points INTEGER NOT NULL,
    transaction_type TEXT NOT NULL,
    description TEXT,
    transaction_date TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

-- 11. HOUSEKEEPING
CREATE TABLE IF NOT EXISTS housekeeping (
    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    task_description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    FOREIGN KEY (room_id) REFERENCES rooms(room_id)
);

-- 12. MAINTENANCE
CREATE TABLE IF NOT EXISTS maintenance (
    maintenance_id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    issue_description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    reported_at TEXT DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    FOREIGN KEY (room_id) REFERENCES rooms(room_id)
);

-- 13. WAITLIST
CREATE TABLE IF NOT EXISTS waitlist (
    waitlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    room_type TEXT NOT NULL,
    check_in_date TEXT NOT NULL,
    check_out_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Waiting',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    CHECK (check_out_date > check_in_date)
);

-- 14. AUDIT LOGS
CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    table_name TEXT,
    record_id INTEGER,
    details TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- INDEXES
CREATE INDEX IF NOT EXISTS idx_booking_room_dates
ON bookings(room_id, check_in_date, check_out_date);

CREATE INDEX IF NOT EXISTS idx_booking_customer
ON bookings(customer_id);

CREATE INDEX IF NOT EXISTS idx_booking_status
ON bookings(status);

CREATE INDEX IF NOT EXISTS idx_booking_services_booking
ON booking_services(booking_id);

CREATE INDEX IF NOT EXISTS idx_payment_bill
ON payments(bill_id);

CREATE INDEX IF NOT EXISTS idx_refund_payment
ON refunds(payment_id);

CREATE INDEX IF NOT EXISTS idx_housekeeping_room
ON housekeeping(room_id);

CREATE INDEX IF NOT EXISTS idx_maintenance_room
ON maintenance(room_id);

CREATE INDEX IF NOT EXISTS idx_waitlist_customer
ON waitlist(customer_id);

CREATE INDEX IF NOT EXISTS idx_waitlist_dates
ON waitlist(check_in_date, check_out_date);

CREATE INDEX IF NOT EXISTS idx_audit_created
ON audit_logs(created_at);

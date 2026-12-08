
import database


class TestDatabase:

    def test_initialize_database(self):

        database.initialize_database()

        connection = database.get_connection()

        try:
            tables = connection.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
            """).fetchall()

            table_names = {
                row["name"] for row in tables
            }

            expected_tables = {
                "customers",
                "rooms",
                "bookings",
                "service_catalog",
                "booking_services",
                "bills",
                "payments",
                "refunds",
                "membership",
                "loyalty_transactions",
                "housekeeping",
                "maintenance",
                "waitlist",
                "audit_logs",
            }

            assert expected_tables.issubset(table_names)

        finally:
            connection.close()

    def test_foreign_keys_enabled(self):

        connection = database.get_connection()

        try:
            result = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()

            assert result[0] == 1

        finally:
            connection.close()

    def test_customers_table_columns(self):

        connection = database.get_connection()

        try:
            columns = connection.execute(
                "PRAGMA table_info(customers)"
            ).fetchall()

            column_names = {
                row["name"] for row in columns
            }

            assert "customer_id" in column_names
            assert "full_name" in column_names
            assert "phone" in column_names
            assert "email" in column_names
            assert "address" in column_names
            assert "created_at" in column_names

        finally:
            connection.close()

    def test_audit_log_creation(self):

        database.log_action(
            "TEST_ACTION",
            "test_table",
            1,
            "Testing audit log"
        )

        connection = database.get_connection()

        try:
            result = connection.execute("""
                SELECT
                    action,
                    table_name,
                    record_id,
                    details
                FROM audit_logs
                WHERE action = ?
            """, ("TEST_ACTION",)).fetchone()

            assert result is not None
            assert result["action"] == "TEST_ACTION"
            assert result["table_name"] == "test_table"
            assert result["record_id"] == 1
            assert result["details"] == "Testing audit log"

        finally:
            connection.close()

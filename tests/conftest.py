
import pytest
from fastapi.testclient import TestClient

import database
from main import app


@pytest.fixture(autouse=True)
def setup_test_database(tmp_path, monkeypatch):

    # Create a separate temporary database for each test
    test_database = tmp_path / "test_hotel.db"

    # Redirect database connections to the temporary database
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        test_database
    )

    # Initialize test database
    database.initialize_database()

    yield

    # Close any remaining connections in individual tests.
    # Temporary database is isolated in tmp_path and cleaned by pytest.


@pytest.fixture
def client():

    # TestClient context triggers application lifespan
    with TestClient(app) as test_client:
        yield test_client

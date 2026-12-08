
class TestCustomers:

    def test_create_customer(self, client):

        response = client.post(
            "/customers/",
            json={
                "full_name": "Test Customer",
                "phone": "9876543210",
                "email": "test_customer_101@example.com",
                "address": "Hyderabad",
                "date_of_birth": "2000-01-01"
            }
        )

        assert response.status_code in [200, 201]


    def test_get_customers(self, client):

        response = client.get("/customers/")

        assert response.status_code == 200
        assert isinstance(response.json(), list)


if __name__ == "__main__":
    import pytest
    pytest.main([__file__])

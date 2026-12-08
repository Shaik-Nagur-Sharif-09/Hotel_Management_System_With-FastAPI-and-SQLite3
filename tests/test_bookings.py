
class TestBookings:

    def test_create_booking(self, client):

        customer_response = client.post(
            "/customers/",
            json={
                "full_name": "Booking Test Customer",
                "phone": "9876500001",
                "email": "booking_test@example.com",
                "address": "Hyderabad",
                "date_of_birth": "2000-01-01"
            }
        )

        assert customer_response.status_code in [200, 201]

        customer_data = customer_response.json()
        customer_id = customer_data.get("customer_id", customer_data.get("id"))

        room_response = client.post(
            "/rooms/",
            json={
                "room_number": "BOOK-101",
                "room_type": "Deluxe",
                "price_per_night": 2000,
                "capacity": 2,
                "status": "Available",
                "description": "Booking test room"
            }
        )

        assert room_response.status_code in [200, 201]

        room_data = room_response.json()
        room_id = room_data.get("room_id", room_data.get("id"))

        assert customer_id is not None
        assert room_id is not None

        booking_response = client.post(
            "/bookings/",
            json={
                "customer_id": customer_id,
                "room_id": room_id,
                "check_in_date": "2099-01-10",
                "check_out_date": "2099-01-12"
            }
        )

        assert booking_response.status_code in [200, 201]

    def test_get_bookings(self, client):

        response = client.get("/bookings/")

        assert response.status_code == 200
        assert isinstance(response.json(), list)

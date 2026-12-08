
class TestRooms:

    def test_create_room(self, client):
        response = client.post(
            "/rooms/",
            json={
                "room_number": "TEST-101",
                "room_type": "Deluxe",
                "price_per_night": 2500,
                "capacity": 2,
                "status": "Available",
                "description": "Test room"
            }
        )

        assert response.status_code in [200, 201]

    def test_get_rooms(self, client):
        response = client.get("/rooms/")

        assert response.status_code == 200
        assert isinstance(response.json(), list)

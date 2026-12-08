
class TestServices:

    def test_get_services(self, client):

        response = client.get("/services/")

        assert response.status_code == 200
        assert isinstance(response.json(), list)

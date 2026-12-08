
class TestPayments:

    def test_get_invalid_payment(self, client):

        response = client.get("/payments/999999")

        assert response.status_code == 404

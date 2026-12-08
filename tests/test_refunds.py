
class TestRefunds:

    def test_refund_invalid_payment(self, client):

        response = client.post(
            "/payments/999999/refund",
            json={
                "amount": 100,
                "reason": "Test refund"
            }
        )

        assert response.status_code == 404

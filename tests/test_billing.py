
class TestBilling:

    def test_get_bill_invalid_id(self, client):

        response = client.get("/billing/999999")

        assert response.status_code == 404

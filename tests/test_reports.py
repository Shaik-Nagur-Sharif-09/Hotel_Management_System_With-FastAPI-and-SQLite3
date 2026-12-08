
class TestReports:

    def test_dashboard_report(self, client):

        response = client.get("/reports/dashboard")

        assert response.status_code == 200

    def test_monthly_revenue(self, client):

        response = client.get("/reports/monthly-revenue")

        assert response.status_code == 200

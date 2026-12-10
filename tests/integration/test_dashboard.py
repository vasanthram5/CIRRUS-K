from fastapi.testclient import TestClient

from app.main import app


def test_local_dashboard_and_benchmark_api():
    with TestClient(app) as client:
        dashboard = client.get("/")
        assert dashboard.status_code == 200
        assert "CIRRUS-K" in dashboard.text
        css = client.get("/styles.css")
        assert css.status_code == 200
        result = client.post("/api/v1/benchmarks/run?candidates=5&seed=2026")
        assert result.status_code == 200
        report = result.json()
        assert report["benchmark_type"] == "simulated_discrete_event"
        assert {row["strategy"] for row in report["results"]} == {
            "fifo",
            "round_robin",
            "cars",
            "kubernetes",
        }

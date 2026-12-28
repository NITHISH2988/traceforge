from locust import HttpUser, between, task


class CollectorUser(HttpUser):
    wait_time = between(0.01, 0.05)

    @task(3)
    def ingest(self) -> None:
        self.client.post(
            "/v1/traces",
            json={
                "trace_id": "a" * 32,
                "name": "load",
                "service_name": "locust",
                "started_at": 1.0,
                "ended_at": 1.1,
                "duration_ms": 100.0,
                "status": "ok",
                "attributes": {},
                "spans": [],
            },
        )

    @task(1)
    def list_traces(self) -> None:
        self.client.get("/v1/traces?limit=20")

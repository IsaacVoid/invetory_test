import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app import create_app

COMPUTER = {
    "hostname": "MX-LT-001", "service_tag": "abc1234", "site": "Monterrey", "device_type": "LT",
    "model": "Latitude 5440", "model_number": "P137G",
    "location": "production", "production_line": "Línea 3", "assigned_user": "",
    "status": "deployed", "warranty_end": "2027-05-31",
}
MAINTENANCE = {
    "hostname": "mx-lt-001", "date": "2026-02-03", "agent": "Ana Ruiz",
    "activity": "Limpieza física", "tags": "Limpieza,  Preventivo, limpieza,",
}


class InventoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = create_app(Path(folder.name) / "test.db").test_client()

    def post(self, path, data=None, **changes):
        return self.client.post(path, data={**(data or {}), **changes}, follow_redirects=True)

    def page(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        return response.text

    def test_duplicate_hostname_and_service_tag_are_rejected(self):
        self.post("/computers/new", COMPUTER)
        for changes in ({"service_tag": "OTHER"}, {"hostname": "OTHER"}):
            field = "hostname" if "service_tag" in changes else "service_tag"
            lowered = {field: COMPUTER[field].lower()}
            response = self.post("/computers/new", COMPUTER, **changes, **lowered)
            self.assertEqual(response.status_code, 400)
            self.assertIn(f'id="{field}-error"', response.text)

    def test_model_is_required_and_searchable(self):
        for field in ("model", "model_number"):
            response = self.post("/computers/new", COMPUTER, **{field: " "})
            self.assertEqual(response.status_code, 400)
            self.assertIn(f'id="{field}-error"', response.text)

        self.post("/computers/new", COMPUTER)
        self.post("/computers/new", COMPUTER, hostname="MX-DT-002", service_tag="XYZ",
                  model="OptiPlex 7010", model_number="D16S")
        for query in ("latitude", "p137g"):
            with self.subTest(query):
                text = self.page(f"/?q={query}")
                self.assertIn("Latitude 5440", text)
                self.assertIn("P137G", text)
                self.assertNotIn("MX-DT-002", text)

    def test_location_keeps_only_its_own_detail(self):
        self.post("/computers/new", COMPUTER)
        self.assertIn("Línea 3", self.page("/computers/1"))

        missing_user = self.post("/computers/1/edit", COMPUTER, location="user")
        self.assertEqual(missing_user.status_code, 400)

        self.post("/computers/1/edit", COMPUTER, location="user", assigned_user="Luis Vega")
        detail = self.page("/computers/1")
        self.assertIn("Luis Vega", detail)
        self.assertNotIn("Línea 3", detail)

    def test_history_survives_rename_and_blocks_deletion(self):
        self.post("/computers/new", COMPUTER)
        self.post("/maintenance/new", MAINTENANCE)
        self.post("/computers/1/edit", COMPUTER, hostname="MX-LT-999")
        response = self.post("/computers/1/delete")
        self.assertIn("No se puede eliminar", response.text)
        self.assertIn("MX-LT-999", response.text)
        self.assertIn("Limpieza física", response.text)

        self.post("/maintenance/1/delete")
        self.post("/computers/1/delete")
        self.assertEqual(self.client.get("/computers/1").status_code, 404)

    def test_maintenance_filters(self):
        self.post("/computers/new", COMPUTER)
        self.post("/maintenance/new", MAINTENANCE)
        self.post("/maintenance/new", MAINTENANCE, date="2026-02-04", agent="Leo",
                  activity="Cambio de SSD al 100%", tags="hardware")
        for query, finds_first, finds_second in (
            ("q=FISICA", True, False),
            ("q=%25", False, True),
            ("tag=limpieza", True, False),
            ("tag=limp", False, False),
            ("agent=Leo", False, True),
            ("date_to=2026-02-03", True, False),
            ("date_from=2026-02-04", False, True),
        ):
            with self.subTest(query):
                text = self.page(f"/maintenance?{query}")
                self.assertEqual("Limpieza física" in text, finds_first)
                self.assertEqual("Cambio de SSD" in text, finds_second)

    def test_editing_maintenance_replaces_tags(self):
        self.post("/computers/new", COMPUTER)
        self.post("/maintenance/new", MAINTENANCE)
        self.assertIn('value="limpieza, preventivo"', self.page("/maintenance/1/edit"))
        self.post("/maintenance/1/edit", MAINTENANCE, tags="correctivo")
        self.assertNotIn("Limpieza física", self.page("/maintenance?tag=limpieza"))
        self.assertIn("Limpieza física", self.page("/maintenance?tag=correctivo"))

    def test_maintenance_needs_known_hostname_and_past_date(self):
        self.post("/computers/new", COMPUTER)
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        for field, value in (("hostname", "NOPE"), ("date", tomorrow), ("date", "abc")):
            with self.subTest(field=field, value=value):
                response = self.post("/maintenance/new", MAINTENANCE, **{field: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(f'id="{field}-error"', response.text)

    def test_cross_site_post_is_blocked(self):
        response = self.client.post(
            "/computers/new", data=COMPUTER, headers={"Sec-Fetch-Site": "cross-site"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("MX-LT-001", self.page("/"))


if __name__ == "__main__":
    unittest.main()

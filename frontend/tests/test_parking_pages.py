from django.test import SimpleTestCase


class ParkingPagesTests(SimpleTestCase):
    def test_dashboard_exposes_image_scan_and_human_review_flow(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        for element_id in (
            "camera-frame",
            "image-upload",
            "capture-frame",
            "capture-result",
            "plate-text",
            "check-captured-registry",
            "confirm-entry",
        ):
            self.assertContains(response, f'id="{element_id}"')

    def test_movements_page_exposes_active_visits_and_exit_flow(self):
        response = self.client.get("/movimientos/")
        self.assertEqual(response.status_code, 200)
        for element_id in ("active-list", "plate-filter", "refresh-active", "exit-dialog"):
            self.assertContains(response, f'id="{element_id}"')

    def test_lookup_page_exposes_period_registry_and_simit_actions(self):
        response = self.client.get("/consulta/")
        self.assertEqual(response.status_code, 200)
        for element_id in ("lookup-form", "period-start", "period-end", "registry-lookup"):
            self.assertContains(response, f'id="{element_id}"')
        self.assertContains(response, 'href="https://www.fcm.org.co/simit/#/home-public"')

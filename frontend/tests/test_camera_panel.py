from django.template.loader import render_to_string
from django.test import SimpleTestCase


class CameraPanelTests(SimpleTestCase):
    def test_panel_includes_controls_and_api_base(self):
        html = render_to_string(
            "camera_panel.html", {"api_base_url": "http://127.0.0.1:8000"}
        )
        for element_id in ("av-video", "av-capture", "av-plate", "av-confirm"):
            self.assertIn(f'id="{element_id}"', html)
        self.assertIn('data-api-base="http://127.0.0.1:8000"', html)

    def test_panel_uses_local_api_by_default(self):
        html = render_to_string("camera_panel.html", {})
        self.assertIn('data-api-base="http://127.0.0.1:8000"', html)
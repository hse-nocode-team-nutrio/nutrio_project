import io
from unittest.mock import patch
from urllib.error import HTTPError

from django.test import SimpleTestCase

from studio.services.common import Problem
from studio.services.providers import send


class ProviderTests(SimpleTestCase):
    def assert_provider_error(self, status, expected):
        error = HTTPError("https://provider.test", status, "error", None, io.BytesIO(b"{}"))
        with (
            patch.dict("os.environ", {"AI_API_URL": "https://provider.test"}),
            patch("studio.services.providers.urlopen", side_effect=error),
            self.assertRaises(Problem) as caught,
        ):
            send("AI_API", b"{}", "application/json")
        self.assertEqual(caught.exception.status, 503)
        self.assertIn(expected, caught.exception.message)

    def test_unauthorized_mentions_api_key(self):
        self.assert_provider_error(401, "API-ключ")

    def test_forbidden_mentions_access_not_only_api_key(self):
        self.assert_provider_error(403, "настройки доступа")

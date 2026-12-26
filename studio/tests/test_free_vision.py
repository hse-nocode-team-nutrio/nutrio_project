"""Проверки автоматического выбора бесплатных моделей. В сеть не обращаются."""
import io
import json
import threading
import time
from unittest import mock

from django.test import SimpleTestCase
from studio.services import vision, photo
from studio.services.common import Problem
from studio.tests.test_vision import DISH, http_error, jpeg, reply


ENV = {
    "PHOTO_API_URL": "https://openrouter.ai/api/v1/chat/completions",
    "PHOTO_API_KEY": "test-key",
    "PHOTO_MODEL": "one/x:free",
    "PHOTO_FALLBACK_MODELS": "two/y:free,three/z:free,four/a:free,five/b:free",
}


def response(data):
    return io.BytesIO(json.dumps(reply(json.dumps(data))).encode())


@mock.patch.dict("os.environ", ENV)
class FreeRoutingTest(SimpleTestCase):
    def test_free_models_only(self):
        with mock.patch.dict("os.environ", PHOTO_FALLBACK_MODELS="test/paid"), mock.patch.object(vision, "urlopen") as opener:
            with self.assertRaises(Problem):
                photo.recognize(jpeg())
            opener.assert_not_called()

    def test_success_uses_one_request(self):
        with mock.patch.object(vision, "urlopen", return_value=response(DISH)) as opener:
            self.assertEqual(photo.recognize(jpeg())["calories"], 330)
            opener.assert_called_once()

    def test_two_disjoint_groups_on_provider_errors(self):
        for status in (429, 503, 504):
            with mock.patch.object(vision, "urlopen", side_effect=[http_error(status), response(DISH)]) as opener:
                self.assertEqual(photo.recognize(jpeg())["calories"], 330)
                requests = [json.loads(c.args[0].data) for c in opener.call_args_list]
                self.assertEqual([r["models"] for r in requests], [
                    ["one/x:free", "two/y:free", "three/z:free"], ["four/a:free", "five/b:free"],
                ])
                self.assertEqual(requests[0]["messages"], requests[1]["messages"])

    def test_bad_shape_and_ill_formed_json(self):
        for bad in (response({"isFood": True}), io.BytesIO(b"bad")):
            with mock.patch.object(vision, "urlopen", side_effect=[bad, response(DISH)]):
                self.assertEqual(photo.recognize(jpeg())["calories"], 330)

    def test_label_retains_prompt(self):
        with mock.patch.object(vision, "urlopen", side_effect=[TimeoutError(), response({"kcal": 65})]) as opener:
            self.assertEqual(vision.recognize_image(jpeg(), system_prompt="label")["kcal"], 65)
            self.assertEqual(json.loads(opener.call_args.args[0].data)["messages"][0]["content"], "label")

    def test_stop_for_account_errors(self):
        for error in (http_error(401), http_error(403), http_error(429, '{"error":{"message":"limit per day"}}')):
            with mock.patch.object(vision, "urlopen", side_effect=error) as opener:
                with self.assertRaises(Problem):
                    photo.recognize(jpeg())
                opener.assert_called_once()

    def test_exhaustion(self):
        with mock.patch.object(vision, "urlopen", side_effect=[http_error(429), http_error(429)]) as opener:
            with self.assertRaises(Problem) as e:
                photo.recognize(jpeg())
            self.assertEqual(e.exception.status, 429)
            self.assertEqual(opener.call_count, 2)

    def test_hung_first_route_does_not_block_second(self):
        gate = threading.Event()
        def send(models, timeout):
            if models[0] == "one":
                gate.wait(2)
                return "late"
            return "ok"
        try:
            with mock.patch.object(vision, "_ROUTE_DELAY", 0.02):
                self.assertEqual(vision._routed_image(["one", "two"], 0.5, send), "ok")
        finally:
            gate.set()

    def test_global_wall_clock_limit(self):
        gate = threading.Event()
        try:
            started = time.monotonic()
            with self.assertRaises(Problem) as exc:
                vision._routed_image(["one", "two"], 0.06, lambda *_: gate.wait(2))
            self.assertEqual(exc.exception.status, 503)
            self.assertLess(time.monotonic() - started, 1)
        finally:
            gate.set()


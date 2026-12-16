"""Тесты распознавания еды по фото.

Интернет не нужен: внешний сервис подменяется через unittest.mock,
поэтому тесты проходят без ключа и без выбранного провайдера.
Запуск: python manage.py test studio
"""

import base64
import io
import json
from unittest import mock
from urllib.error import HTTPError, URLError

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from PIL import Image

from studio.services import photo, vision
from studio.services.common import Problem, profile

ENV = {
    "PHOTO_API_URL": "https://vision.example/v1/chat/completions",
    "PHOTO_API_KEY": "test-key",
    "PHOTO_MODEL": "test/vision-model",
}

DISH = {
    "isFood": True,
    "dishName": "Овсяная каша с бананом",
    "estimated": True,
    "warnings": ["Вес оценён приблизительно"],
    "totalWeightG": 300,
    "calories": 330,
    "proteinG": 10,
    "fatG": 6,
    "carbsG": 58,
    "ingredients": [
        {"name": "Овсяная каша", "foodId": None, "weightG": 200,
         "calories": 220, "proteinG": 8, "fatG": 5, "carbsG": 35},
        {"name": "Банан", "foodId": None, "weightG": 100,
         "calories": 110, "proteinG": 2, "fatG": 1, "carbsG": 23},
    ],
}


def reply(content):
    """Ответ сервиса в OpenAI-совместимом формате."""
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def fake_urlopen(body):
    response = mock.MagicMock()
    response.read.return_value = json.dumps(body).encode() if not isinstance(body, bytes) else body
    response.__enter__.return_value = response
    return mock.patch("studio.services.vision.urlopen", return_value=response)


def http_error(code, text=""):
    return HTTPError(ENV["PHOTO_API_URL"], code, "error", {}, io.BytesIO(text.encode()))


def jpeg():
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 150, 90)).save(out, format="JPEG")
    return out.getvalue()


@mock.patch.dict("os.environ", ENV)
class RecognizeImageTest(SimpleTestCase):
    def test_request_format(self):
        image = jpeg()
        with fake_urlopen(reply(json.dumps(DISH))) as opener:
            vision.recognize_image(image)
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, ENV["PHOTO_API_URL"])
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "test/vision-model")
        parts = payload["messages"][1]["content"]
        self.assertEqual(
            parts[1]["image_url"]["url"],
            "data:image/jpeg;base64," + base64.b64encode(image).decode(),
        )

    def test_full_pipeline_through_validate_result(self):
        with fake_urlopen(reply(json.dumps(DISH, ensure_ascii=False))):
            result = photo.recognize(jpeg())
        self.assertEqual(result["dishName"], "Овсяная каша с бананом")
        self.assertEqual(result["calories"], 330)
        self.assertEqual(len(result["ingredients"]), 2)

    def test_answer_in_markdown_block(self):
        text = "Вот результат:\n```json\n" + json.dumps(DISH) + "\n```"
        with fake_urlopen(reply(text)):
            self.assertEqual(vision.recognize_image(jpeg())["totalWeightG"], 300)

    def test_not_food(self):
        empty = {"isFood": False, "dishName": "", "estimated": True, "warnings": [],
                 "totalWeightG": None, "calories": None, "proteinG": None,
                 "fatG": None, "carbsG": None, "ingredients": []}
        with fake_urlopen(reply(json.dumps(empty))):
            self.assertFalse(photo.recognize(jpeg())["isFood"])

    def assertProblem(self, status, patcher):
        with patcher, self.assertRaises(Problem) as ctx:
            photo.recognize(jpeg())
        self.assertEqual(ctx.exception.status, status)
        self.assertNotIn("test-key", ctx.exception.message)
        return ctx.exception

    def test_broken_json(self):
        self.assertProblem(502, fake_urlopen(reply("не JSON")))

    def test_wrong_envelope(self):
        self.assertProblem(502, fake_urlopen({"result": "?"}))

    def test_incomplete_dish(self):
        self.assertProblem(502, fake_urlopen(reply(json.dumps({"isFood": True}))))

    def test_rate_limit(self):
        self.assertProblem(429, mock.patch("studio.services.vision.urlopen", side_effect=http_error(429)))

    def test_bad_key(self):
        err = self.assertProblem(502, mock.patch("studio.services.vision.urlopen", side_effect=http_error(401)))
        self.assertIn("PHOTO_API_KEY", err.message)

    def test_region_blocked(self):
        patcher = mock.patch(
            "studio.services.vision.urlopen",
            side_effect=http_error(403, '{"error": "User location is not supported"}'),
        )
        self.assertIn("региона", self.assertProblem(502, patcher).message)

    def test_network_down(self):
        self.assertProblem(502, mock.patch("studio.services.vision.urlopen", side_effect=URLError("down")))


@mock.patch.dict("os.environ", {
    **ENV,
    "MENU_MODEL": "test/fast-text-model",
    "MENU_TIMEOUT": "12",
    "MENU_MAX_TOKENS": "1234",
})
class MenuCompleteJsonTest(SimpleTestCase):
    def test_menu_model_timeout_and_token_limit(self):
        with fake_urlopen(reply('{"meals": []}')) as opener:
            result = vision.complete_json("system", "user")

        self.assertEqual(result, {"meals": []})
        request = opener.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "test/fast-text-model")
        self.assertEqual(payload["max_tokens"], 1234)
        self.assertEqual(opener.call_args.kwargs["timeout"], 12)

    def test_menu_uses_json_without_reasoning_for_nemotron(self):
        with mock.patch.dict("os.environ", {"MENU_MODEL": "nvidia/nemotron-3.5-super-vl:free"}):
            with fake_urlopen(reply('{"meals": []}')) as opener:
                vision.complete_json("system", "user")
        payload = json.loads(opener.call_args.args[0].data)
        self.assertEqual(payload["reasoning"], {"enabled": False})
        self.assertEqual(payload["response_format"], {"type": "json_object"})

    def test_menu_provider_quota_errors(self):
        for response in (mock.patch("studio.services.vision.urlopen", side_effect=http_error(429)),
                         mock.patch("studio.services.vision.urlopen", side_effect=http_error(402)),
                         fake_urlopen({"error": {"code": "insufficient_quota"}})):
            with response, self.assertRaises(Problem) as ctx:
                vision.complete_json("system", "user")
            self.assertEqual(ctx.exception.status, 429)

    def test_menu_timeout_returns_controlled_503(self):
        with mock.patch("studio.services.vision.urlopen", side_effect=URLError("down")):
            with self.assertRaises(Problem) as ctx:
                vision.complete_json("system", "user")
        self.assertEqual(ctx.exception.status, 503)


class NotConfiguredTest(SimpleTestCase):
    @mock.patch.dict("os.environ", {"PHOTO_API_URL": "", "PHOTO_MODEL": ""})
    def test_friendly_message(self):
        with self.assertRaises(Problem) as ctx:
            vision.recognize_image(jpeg())
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(ctx.exception.message, vision.NOT_CONFIGURED)

    @mock.patch.dict("os.environ", {**ENV, "PHOTO_API_KEY": ""})
    def test_missing_key(self):
        with self.assertRaises(Problem) as ctx:
            vision.recognize_image(jpeg())
        self.assertEqual(ctx.exception.message, vision.NOT_CONFIGURED)

    @mock.patch.dict("os.environ", {**ENV, "PHOTO_API_URL": "http://insecure.example"})
    def test_https_required(self):
        with self.assertRaises(Problem) as ctx:
            vision.recognize_image(jpeg())
        self.assertEqual(ctx.exception.status, 503)


@mock.patch.dict("os.environ", ENV)
class AnalyzeEndpointTest(TestCase):
    """Проверка целиком: POST /api/photo/analyze с настоящей картинкой."""

    def setUp(self):
        user = get_user_model().objects.create_user("photo@example.com", "photo@example.com", "pass-12345")
        p = profile(user)
        p.complete = True
        p.save()
        self.client.force_login(user)

    def upload(self):
        return SimpleUploadedFile("dish.jpg", jpeg(), content_type="image/jpeg")

    def test_success(self):
        with fake_urlopen(reply(json.dumps(DISH))):
            res = self.client.post("/api/photo/analyze", {"image": self.upload()})
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["dishName"], "Овсяная каша с бананом")

    def test_provider_error_is_json(self):
        with mock.patch("studio.services.vision.urlopen", side_effect=URLError("down")):
            res = self.client.post("/api/photo/analyze", {"image": self.upload()})
        self.assertEqual(res.status_code, 502)
        self.assertIn("error", res.json())

    def test_rejects_non_image(self):
        bad = SimpleUploadedFile("dish.jpg", b"not an image", content_type="image/jpeg")
        res = self.client.post("/api/photo/analyze", {"image": bad})
        self.assertEqual(res.status_code, 400)

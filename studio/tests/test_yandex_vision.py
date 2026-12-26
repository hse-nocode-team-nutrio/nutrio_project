import json
from unittest import mock
from django.test import SimpleTestCase
from studio import assistant
from studio.services import photo, vision
from studio.services.common import Problem
from studio.tests.test_vision import jpeg

ENV = dict(
    PHOTO_PROVIDER="yandex",
    YANDEX_VISION_API_KEY="test-key",
    YANDEX_VISION_FOLDER_ID="test-folder",
    PHOTO_API_KEY="menu-key",
    PHOTO_API_URL="https://example.org/chat",
    PHOTO_MODEL="menu-model",
)
DISH = {
    "dish": "Рис с овощами",
    "items": [["Рис", 150, 120, 2, 1, 25], ["Овощи", 50, 40, 2, 0, 8]],
}


@mock.patch.dict("os.environ", ENV, clear=True)
class YandexVisionTest(SimpleTestCase):
    def setUp(self):
        super().setUp()
        conn = self.enterContext(
            mock.patch("studio.services.yandex_vision.http.client.HTTPSConnection")
        )
        self.conn = conn.return_value
        self.res = self.conn.getresponse.return_value
        self.res.status = 200

    def reply(self, data, status="completed"):
        self.res.read.return_value = json.dumps(
            {
                "status": status,
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": json.dumps(data)}],
                    }
                ],
            }
        ).encode()

    def test_one_call_and_portion(self):
        self.reply(DISH)
        result = photo.recognize(jpeg())
        self.assertEqual(result["totalWeightG"], 200)
        self.assertEqual(result["calories"], 200)
        self.assertEqual(result["ingredients"][0]["carbsG"], 37.5)
        self.conn.request.assert_called_once()
        request = self.conn.request.call_args.kwargs
        self.assertEqual(request["headers"]["Authorization"], "Api-Key test-key")
        body = json.loads(request["body"])
        self.assertFalse(body["store"])
        self.assertEqual(body["reasoning"]["effort"], "none")
        self.assertEqual(
            vision._menu_settings()[:3],
            ("https://example.org/chat", "menu-key", "menu-model"),
        )

    def test_label(self):
        label = {"kcal": 370, "micros": {"fiber": 10}}
        self.reply(label)
        self.assertEqual(
            vision.recognize_image(
                jpeg(), system_prompt="Этикетка", user_prompt="на 100 г"
            ),
            label,
        )
        body = json.loads(self.conn.request.call_args.kwargs["body"])
        self.assertIn("на 100 г", body["input"][0]["content"][0]["text"])

    def test_not_food_and_collage(self):
        self.reply({"error": "no_food"})
        self.assertFalse(photo.recognize(jpeg())["isFood"])
        self.reply({"error": "collage"})
        with self.assertRaises(Problem) as ex:
            photo.recognize(jpeg())
        self.assertEqual(ex.exception.status, 422)

    def test_incomplete_and_bad_values(self):
        for data, status in [
            (DISH, "incomplete"),
            ({"dish": "Рис", "items": [["Рис", 0, 10, 1, 1, 1]]}, "completed"),
            ({"dish": "Рис", "items": []}, "completed"),
        ]:
            self.reply(data, status)
            with self.assertRaises(Problem):
                photo.recognize(jpeg())

    def test_no_retry(self):
        self.res.status = 503
        self.res.read.return_value = b"unavailable"
        with self.assertRaises(Problem):
            photo.recognize(jpeg())
        self.conn.request.assert_called_once()

    def test_no_credentials_no_request(self):
        with mock.patch.dict("os.environ", YANDEX_VISION_API_KEY=""), self.assertRaises(
            Problem
        ):
            photo.recognize(jpeg())
        self.conn.request.assert_not_called()

    def test_photo_limit_opt_out(self):
        with mock.patch.object(assistant, "throttle") as throttle:
            with mock.patch.dict("os.environ", PHOTO_UNLIMITED="1"):
                assistant._photo_throttle(2)
            throttle.assert_not_called()
            assistant._photo_throttle(2)
            throttle.assert_called_once_with("photo:2", 10, 3600)

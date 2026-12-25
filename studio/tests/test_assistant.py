import json
from datetime import date
from unittest.mock import patch

from django.test import SimpleTestCase
from studio.services.agent import answer
from studio.services.common import Problem


class AssistantTests(SimpleTestCase):
    @patch.dict("os.environ", {"AI_API_URL": "https://provider.test", "AI_MODEL": "test"})
    @patch("studio.services.agent.day_data", side_effect=AssertionError("Theory requested user data"))
    @patch("studio.services.agent.send")
    def test_theory_uses_sources_without_profile_or_previous_private_turn(self, send, day_data):
        send.return_value = {"choices": [{"message": {"content": json.dumps({"answer":"Клетчатка — пищевые волокна.", "used":["fiber"]})}}]}
        history = [{"role": "assistant", "content": "Private diary content"}]
        text, sources = answer(object(), "Что такое клетчатка?", history)
        payload = json.loads(send.call_args.args[1])
        self.assertNotIn("Private diary content", str(payload))
        self.assertIn("Клетчатка", text)
        self.assertIn("https://medlineplus.gov/dietaryfiber.html", [s["url"] for s in sources])

    @patch.dict("os.environ", {"AI_API_URL": "", "AI_MODEL": ""})
    @patch("studio.services.agent.agent_context.build_personal_context", return_value={})
    @patch("studio.services.agent.send", side_effect=AssertionError("Diary sent externally"))
    @patch("studio.services.agent.day_data")
    def test_empty_selected_day_and_untracked_micronutrients(self, day_data, send, personal_context):
        day = date(2026, 12, 1)
        day_data.return_value = {"logs": [], "week": []}
        user = object()
        text, sources = answer(user, "Сколько клетчатки я съела?", [], day=day)
        day_data.assert_called_once_with(user, day)
        self.assertIn("01.12.2026", text)
        self.assertIn("нет записей", text)
        self.assertIn("не рассчитывается", text)
        self.assertEqual(sources, [])

    @patch.dict("os.environ", {"AI_API_URL": "https://provider.test", "AI_MODEL": "test"})
    @patch("studio.services.agent.agent_context.build_personal_context", return_value={})
    @patch("studio.services.agent.day_data")
    @patch("studio.services.agent.send", side_effect=Problem("Провайдер занят", 429))
    def test_mixed_question_still_produces_grounded_answer_during_outage(self, send, day_data, personal_context):
        day_data.return_value = {"logs": [{"name": "Private meal"}], "totals": {"kcal": 300, "protein": 15, "fat": 6, "carbs": 45}, "targets": {"kcal": 1900}, "week": []}
        text, refs = answer(object(), "В каких продуктах белок и сколько я съела?", [])
        self.assertIn("15 г", text)
        self.assertIn("Из локального справочника", text)
        self.assertNotIn("Private meal", str(send.call_args))
        self.assertTrue(refs)

    @patch.dict("os.environ", {"AI_API_URL": "https://provider.test", "AI_MODEL": "test"})
    @patch("studio.services.agent.medline.search")
    @patch("studio.services.agent.grounded_reply")
    def test_partial_local_results_can_trigger_search_and_only_used_links_are_returned(self, reply, search):
        found = {"id": "medline-caffeine", "title": "Caffeine", "text": "Caffeine can affect sleep.",
                 "url": "https://medlineplus.gov/caffeine.html", "version": "test"}
        search.return_value = [found]
        reply.side_effect = [{"search": "caffeine"}, {"answer": "Кофеин может мешать сну.",
                                                     "used": ["medline-caffeine", "made-up"]}]
        text, sources = answer(object(), "Что такое клетчатка и как кофеин влияет на сон?", [])
        self.assertIn("Кофеин", text)
        self.assertEqual([s["url"] for s in sources], [found["url"]])
        search.assert_called_once_with("caffeine")
        self.assertTrue(reply.call_args_list[0].args[2])
        self.assertTrue(reply.call_args_list[1].kwargs["search_allowed"])

    @patch.dict("os.environ", {"AI_API_URL": "https://provider.test", "AI_MODEL": "test"})
    @patch("studio.services.agent.factsheets.search", return_value=([], []))
    @patch("studio.services.agent.medline.search", return_value=[])
    @patch("studio.services.agent.grounded_reply", return_value={"search": "quercetin"})
    def test_no_evidence_has_no_generated_citation(self, reply, search, extra):
        text, sources = answer(object(), "Кверцетин?", [])
        self.assertIn("не нашлось", text)
        self.assertFalse(sources)
        extra.assert_called_once_with("quercetin")
        reply.assert_called_once()

    @patch.dict("os.environ", {"AI_API_URL": "https://provider.test", "AI_MODEL": "test"})
    @patch("studio.services.agent.factsheets.search")
    @patch("studio.services.agent.medline.search")
    @patch("studio.services.agent.grounded_reply")
    def test_second_catalogs_after_insufficient_medline_article(self, reply, medline, secondary):
        medline.return_value = [{"id": "medline-fat"}]
        who = {"id": "who-fat", "text": "Food policy", "title": "ВОЗ · Trans fat",
               "url": "https://www.who.int/news-room/fact-sheets/detail/trans-fat", "version": "test"}
        secondary.return_value = ([who], ["NIH"])
        reply.side_effect = [{"search": "trans fat"}, {"insufficient": True},
                             {"answer": "По данным ВОЗ…", "used": ["who-fat"]}]
        _, sources = answer(object(), "Что такое трансжиры?", [])
        self.assertEqual([row["url"] for row in sources], [who["url"]])
        secondary.assert_called_once_with("trans fat")
        self.assertFalse(reply.call_args.kwargs["search_allowed"])

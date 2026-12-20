import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from app import main as main_module
from app.main import app
from app.providers.gemini import GeminiProvider


def requirement(key, label, confirmed, unresolved, evidence, status):
    return {
        "key": key,
        "label": label,
        "icon": "*",
        "question": "This model-generated question is ignored.",
        "confirmed": confirmed,
        "unresolved": unresolved,
        "evidence": evidence,
        "status": status,
        "detail": "Model-generated detail is ignored by this integration test.",
    }


def response_payload(details, confirmed_count):
    return {
        "details": details,
        "brief": "Deliberately incomplete model-generated brief.",
        "questions": ["malformed", {"text": "", "source": "incorrect"}],
        "confirmedCount": confirmed_count,
        "provider": "rule_based",
    }


TEST_CASES = [
    (
        "e-commerce",
        "Online store for handmade jewellery with product listings, images, shopping cart and contact options. "
        "Payment method and delivery partner are undecided. Budget is not decided. Launch before the festival season.",
        response_payload([
            requirement("overview", "Project overview", ["Online store for handmade jewellery"], [], ["Online store for handmade jewellery"], "Confirmed"),
            requirement("audience", "Audience", [], [], [], "Missing"),
            requirement("scope", "Scope & deliverables", ["product listings", "images", "shopping cart", "contact options"], ["Payment method", "delivery partner"], ["product listings", "images", "shopping cart", "contact options", "Payment method", "delivery partner"], "Unclear"),
            requirement("timeline", "Timeline", ["before the festival season"], ["festival season"], ["before the festival season"], "Unclear"),
            requirement("budget", "Budget", [], ["Budget is not decided"], ["Budget is not decided"], "Unclear"),
        ], 1),
        {
            "Which payment methods should be supported?",
            "Which delivery partner should be used?",
            "What date does the festival-season deadline refer to?",
            "What budget range or spending limit should we plan around?",
            "Who are the primary users, and what roles do they have?",
        },
    ),
    (
        "student management",
        "A college needs a system for student records, attendance and examination results. Teachers update attendance, "
        "administrators manage accounts and students view results. Delivery is required in two months. "
        "Database and parent login access are undecided.",
        response_payload([
            requirement("overview", "Project overview", ["a system for student records"], [], ["a system for student records"], "Confirmed"),
            requirement("audience", "Audience", ["Teachers", "administrators", "students"], [], ["Teachers", "administrators", "students"], "Confirmed"),
            requirement("scope", "Scope & deliverables", ["student records", "attendance", "examination results", "manage accounts", "view results"], ["Database", "parent login access"], ["student records", "attendance", "examination results", "manage accounts", "view results", "Database", "parent login access"], "Unclear"),
            requirement("timeline", "Timeline", ["two months"], [], ["two months"], "Confirmed"),
            requirement("budget", "Budget", [], [], [], "Missing"),
        ], 3),
        {
            "Which database should the project use?",
            "Should parents have login access?",
            "What budget range or spending limit should we plan around?",
        },
    ),
    (
        "vague request",
        "I need a modern website for my business as soon as possible. It should be attractive and easy to use. "
        "Budget and exact features are not decided.",
        response_payload([
            requirement("overview", "Project overview", ["modern website for my business"], [], ["modern website for my business"], "Confirmed"),
            requirement("audience", "Audience", [], [], [], "Missing"),
            requirement("scope", "Scope & deliverables", ["attractive", "easy to use"], ["exact features"], ["attractive", "easy to use", "exact features"], "Unclear"),
            requirement("timeline", "Timeline", [], ["as soon as possible"], ["as soon as possible"], "Unclear"),
            requirement("budget", "Budget", [], ["Budget"], ["Budget"], "Unclear"),
        ], 1),
        {
            "Could you clarify the unresolved decision about “exact features”?",
            "What exact date or milestone should we plan for regarding “as soon as possible”?",
            "What budget range or spending limit should we plan around?",
            "Who are the primary users, and what roles do they have?",
        },
    ),
]


class MockedGeminiApiIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        transport = httpx.ASGITransport(app=app)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()

    async def test_three_requests_through_fastapi_with_mocked_gemini(self) -> None:
        for name, request, payload, expected_questions in TEST_CASES:
            with self.subTest(request=name):
                sdk_client = Mock()
                sdk_client.interactions.create.return_value = SimpleNamespace(output_text=json.dumps(payload))
                mocked_gemini = GeminiProvider(api_key="test-only-key", model="gemini-3.8-flash", client=sdk_client)
                with patch.object(main_module, "analysis_provider", mocked_gemini):
                    response = await self.client.post("/api/analyze", json={"request": request})

                self.assertEqual(response.status_code, 200)
                body = response.json()
                self.assertEqual(set(body), {"details", "brief", "questions", "confirmedCount", "provider"})
                self.assertEqual(body["provider"], "gemini")
                self.assertEqual([detail["key"] for detail in body["details"]], ["overview", "audience", "scope", "timeline", "budget"])
                self.assertEqual({question["text"] for question in body["questions"]}, expected_questions)
                self.assertEqual(len(body["questions"]), len({question["text"].casefold() for question in body["questions"]}))

                for detail in body["details"]:
                    section = body["brief"].split(f"{detail['label']}\n", maxsplit=1)[1]
                    next_labels = [candidate["label"] for candidate in body["details"] if body["brief"].find(candidate["label"] + "\n", body["brief"].find(f"{detail['label']}\n") + 1) >= 0]
                    if next_labels:
                        next_label = min(next_labels, key=lambda label: body["brief"].find(label + "\n", body["brief"].find(f"{detail['label']}\n") + 1))
                        section = section.split(f"{next_label}\n", maxsplit=1)[0]
                    confirmed_section = section.split("Unresolved decisions:", maxsplit=1)[0]
                    for item in detail["confirmed"]:
                        self.assertIn(f"- {item}", confirmed_section)
                        self.assertIn(item, request)
                    for item in detail["unresolved"]:
                        self.assertIn(item, request)
                        self.assertNotIn(f"- {item}", confirmed_section)
                    for evidence in detail["evidence"]:
                        self.assertIn(evidence, request)

                source_by_key = {detail["key"]: detail["label"] for detail in body["details"]}
                self.assertTrue(all(question["source"] in source_by_key.values() for question in body["questions"]))
                self.assertTrue(all(question["text"].strip() for question in body["questions"]))
                self.assertIn(request, sdk_client.interactions.create.call_args.kwargs["input"])


if __name__ == "__main__":
    unittest.main()

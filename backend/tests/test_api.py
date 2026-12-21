import unittest
import os

import httpx
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

os.environ["BRIEFREADY_ANALYSIS_PROVIDER"] = "rule_based"

from app import main as main_module
from app.main import app
from app.providers.gemini import GeminiProvider, GeminiProviderError
from app.providers.rule_based import RuleBasedProvider
from app.security import InMemoryRateLimiter


class BriefReadyApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        transport = httpx.ASGITransport(app=app)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()

    async def test_health_endpoint(self) -> None:
        response = await self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "briefready-api", "provider": "rule_based"})

    async def test_configured_cors_origins_are_explicit_and_wildcard_is_rejected(self) -> None:
        from app.main import configured_cors_origins

        with patch.dict(os.environ, {"BRIEFREADY_CORS_ORIGINS": "https://briefready.example, https://www.briefready.example/"}):
            self.assertEqual(configured_cors_origins(), ["https://briefready.example", "https://www.briefready.example"])
        with patch.dict(os.environ, {"BRIEFREADY_CORS_ORIGINS": "*"}):
            with self.assertRaises(RuntimeError):
                configured_cors_origins()

    async def test_initialized_cors_middleware_uses_the_parsed_allowlist(self) -> None:
        cors_middleware = next(item for item in app.user_middleware if item.cls is CORSMiddleware)
        self.assertIs(cors_middleware.kwargs["allow_origins"], main_module.cors_origins)

    async def test_production_vercel_origin_is_allowed_by_parsed_cors_allowlist(self) -> None:
        from app.main import configured_cors_origins

        with patch.dict(os.environ, {"BRIEFREADY_CORS_ORIGINS": "https://brief-ready-ten-wine.vercel.app"}):
            origins = configured_cors_origins()
        test_app = FastAPI()
        test_app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=test_app), base_url="http://testserver")
        try:
            response = await client.options(
                "/api/analyze",
                headers={
                    "Origin": "https://brief-ready-ten-wine.vercel.app",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
        finally:
            await client.aclose()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "https://brief-ready-ten-wine.vercel.app")

    async def test_unrelated_origin_is_rejected_by_cors(self) -> None:
        from app.main import configured_cors_origins

        with patch.dict(os.environ, {"BRIEFREADY_CORS_ORIGINS": "https://brief-ready-ten-wine.vercel.app"}):
            origins = configured_cors_origins()
        test_app = FastAPI()
        test_app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=test_app), base_url="http://testserver")
        try:
            response = await client.options(
                "/api/analyze",
                headers={
                    "Origin": "https://unrelated.example",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
        finally:
            await client.aclose()
        self.assertEqual(response.status_code, 400)
        self.assertIn("Disallowed CORS origin", response.text)

    async def test_vite_origin_is_allowed_by_cors(self) -> None:
        response = await self.client.options(
            "/api/analyze",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:5173")

    async def test_analysis_endpoint_returns_valid_five_checkpoint_contract(self) -> None:
        response = await self.client.post("/api/analyze", json={
            "request": (
                "Our school needs a student management system. Teachers, administrators and students will use it. "
                "It must handle student records, attendance and examination results. The timeline is two months. "
                "Unresolved decisions: database choice and whether parents should have login access."
            )
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {"details", "brief", "questions", "confirmedCount", "provider"})
        self.assertEqual(body["provider"], "rule_based")
        self.assertEqual([item["key"] for item in body["details"]], ["overview", "audience", "scope", "timeline", "budget"])

        by_key = {item["key"]: item for item in body["details"]}
        self.assertEqual(by_key["overview"]["status"], "Confirmed")
        self.assertEqual(by_key["audience"]["confirmed"], ["Teachers", "administrators", "students"])
        self.assertEqual(by_key["scope"]["confirmed"], ["student records", "attendance", "examination results"])
        self.assertEqual(by_key["scope"]["unresolved"], ["database choice", "whether parents should have login access"])
        self.assertEqual(by_key["timeline"]["confirmed"], ["two months"])
        self.assertEqual(by_key["budget"]["status"], "Missing")
        self.assertTrue(any("database" in question["text"].lower() for question in body["questions"]))
        self.assertTrue(any("parents" in question["text"].lower() for question in body["questions"]))

    async def test_rule_based_api_does_not_call_gemini_and_reports_its_provider(self) -> None:
        self.assertIsInstance(main_module.analysis_provider, RuleBasedProvider)
        with patch.object(GeminiProvider, "analyze", side_effect=AssertionError("Gemini must not be called")):
            response = await self.client.post("/api/analyze", json={"request": "A student management system for teachers."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "rule_based")

    async def test_gemini_error_response_identifies_selected_provider(self) -> None:
        class FailingGeminiProvider(GeminiProvider):
            def __init__(self) -> None:
                pass

            def analyze(self, request: str):
                raise GeminiProviderError("Gemini is temporarily unavailable. Please try again.", status_code=503)

        with patch("app.main.analysis_provider", FailingGeminiProvider()):
            response = await self.client.post("/api/analyze", json={"request": "A project request."})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], {
            "provider": "gemini",
            "message": "Gemini is temporarily unavailable. Please try again.",
        })

    async def test_gemini_timeout_error_response_preserves_504(self) -> None:
        class TimedOutGeminiProvider(GeminiProvider):
            def __init__(self) -> None:
                pass

            def analyze(self, request: str):
                raise GeminiProviderError("Gemini analysis timed out. Please try again.", status_code=504, kind="timeout")

        with patch("app.main.analysis_provider", TimedOutGeminiProvider()):
            response = await self.client.post("/api/analyze", json={"request": "A project request."})
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["detail"], {
            "provider": "gemini",
            "message": "Gemini analysis timed out. Please try again.",
        })

    async def test_gemini_error_from_non_gemini_provider_is_not_reported_as_gemini(self) -> None:
        class MisconfiguredRuleProvider(RuleBasedProvider):
            def analyze(self, request: str):
                raise GeminiProviderError("Gemini is temporarily unavailable.", status_code=503)

        with patch("app.main.analysis_provider", MisconfiguredRuleProvider()):
            response = await self.client.post("/api/analyze", json={"request": "A project request."})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["detail"], "The selected analysis provider could not complete this request.")

    async def test_analysis_rejects_blank_request(self) -> None:
        response = await self.client.post("/api/analyze", json={"request": "  "})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("input", response.text.lower())

    async def test_analysis_rejects_text_over_character_limit_safely(self) -> None:
        response = await self.client.post("/api/analyze", json={"request": "x" * 30_001})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json(), {"detail": "Request text must not exceed 30000 characters."})

    async def test_analysis_rejects_oversized_http_body(self) -> None:
        response = await self.client.post("/api/analyze", json={"request": "x" * (256 * 1024)})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json(), {"detail": "Request body is too large."})

    async def test_analysis_rate_limit_returns_429_and_retry_after(self) -> None:
        with patch.object(app.state, "rate_limiter", InMemoryRateLimiter(limit=2, window_seconds=60)):
            first = await self.client.post("/api/analyze", json={"request": "A student management system."})
            second = await self.client.post("/api/analyze", json={"request": "A website."})
            limited = await self.client.post("/api/analyze", json={"request": "Another request."})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(limited.status_code, 429)
        self.assertGreaterEqual(int(limited.headers["retry-after"]), 1)
        self.assertEqual(limited.json(), {"detail": "Too many analysis requests. Try again later."})

    async def test_unexpected_provider_error_does_not_expose_details(self) -> None:
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://testserver",
        )
        try:
            with patch.object(
                main_module.analysis_provider,
                "analyze",
                side_effect=RuntimeError("private failure API key=AIzaSyA-0123456789abcdefghijklmnopqrstuvwxyz"),
            ):
                response = await client.post("/api/analyze", json={"request": "A valid request."})
        finally:
            await client.aclose()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal server error."})
        self.assertNotIn("AIza", response.text)
        self.assertNotIn("private failure", response.text)

    async def test_not_finalised_choices_are_unresolved_with_source_evidence_and_questions(self) -> None:
        original_sentence = "I have not finalised the payment method or delivery partner."
        response = await self.client.post("/api/analyze", json={"request": original_sentence})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        scope = next(item for item in body["details"] if item["key"] == "scope")

        self.assertEqual(scope["confirmed"], [])
        self.assertEqual(scope["unresolved"], ["payment method", "delivery partner"])
        self.assertIn(original_sentence, scope["evidence"])
        self.assertTrue(any("payment method" in item["text"].lower() for item in body["questions"]))
        self.assertTrue(any("delivery partner" in item["text"].lower() for item in body["questions"]))
        self.assertIn("Unresolved decisions:", body["brief"])
        self.assertIn("payment method; delivery partner", body["brief"])
        self.assertNotIn("Confirmed requirements:\npayment method", body["brief"])

    async def test_ecommerce_analysis_keeps_open_choices_out_of_confirmed_deliverables(self) -> None:
        response = await self.client.post("/api/analyze", json={
            "request": (
                "We are launching an online store for a handmade jewellery business. Customers are the target audience. "
                "Deliverables include product listings, product images, shopping cart and customer contact options. "
                "Target: before the festival season. Unresolved decisions: payment method and delivery partner. Budget: not decided."
            )
        })
        self.assertEqual(response.status_code, 200)
        by_key = {item["key"]: item for item in response.json()["details"]}
        self.assertTrue(any("online store" in phrase.lower() for phrase in by_key["overview"]["confirmed"]))
        self.assertEqual([role.lower() for role in by_key["audience"]["confirmed"]], ["customers"])
        for phrase in ("product listings", "product images", "shopping cart", "customer contact options"):
            self.assertTrue(any(phrase in item.lower() for item in by_key["scope"]["confirmed"]))
        for decision in ("payment method", "delivery partner"):
            self.assertTrue(any(decision in item.lower() for item in by_key["scope"]["unresolved"]))
            self.assertTrue(any(decision in question["text"].lower() for question in response.json()["questions"]))
        self.assertTrue(any("before the festival season" in item.lower() for item in by_key["timeline"]["confirmed"]))
        self.assertTrue(by_key["timeline"]["unresolved"])
        self.assertEqual(by_key["budget"]["status"], "Unclear")

    async def test_exact_handmade_store_request_classifies_details_and_questions(self) -> None:
        request = (
            "I want to build an online store for my handmade jewellery business. It should include product listings, "
            "product images, a shopping cart and customer contact options. Customers should be able to browse products "
            "on mobile and desktop. I want to launch before the festival season. My budget is not decided yet. "
            "I already have product photographs, but I haven't finalised the payment method or delivery partner."
        )
        response = await self.client.post("/api/analyze", json={"request": request})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["provider"], "rule_based")
        by_key = {item["key"]: item for item in body["details"]}

        self.assertEqual(by_key["overview"]["confirmed"], ["online store for my handmade jewellery business"])
        self.assertEqual([item.casefold() for item in by_key["audience"]["confirmed"]], ["customers"])
        self.assertEqual(
            [item.casefold() for item in by_key["scope"]["confirmed"]],
            ["product listings", "product images", "shopping cart", "customer contact options"],
        )
        self.assertEqual([item.casefold() for item in by_key["scope"]["unresolved"]], ["payment method", "delivery partner"])
        self.assertEqual(by_key["timeline"]["confirmed"], ["before the festival season"])
        self.assertTrue(by_key["timeline"]["unresolved"])
        self.assertEqual(by_key["budget"]["confirmed"], [])
        self.assertEqual(by_key["budget"]["unresolved"], ["budget is not decided yet"])
        for item in by_key.values():
            for phrase in [*item["confirmed"], *item["evidence"]]:
                self.assertIn(phrase, request)
            self.assertNotIn("Confirmed: .", item["detail"])
            self.assertNotIn("Unresolved: .", item["detail"])
        self.assertIn(
            "I already have product photographs, but I haven't finalised the payment method or delivery partner.",
            by_key["scope"]["evidence"],
        )
        self.assertIn("before the festival season", by_key["timeline"]["evidence"])
        self.assertIn("budget is not decided yet", by_key["budget"]["evidence"])
        for expected in ("payment", "delivery", "date", "budget"):
            self.assertTrue(any(expected in item["text"].lower() for item in body["questions"]), expected)
        self.assertIn("Unresolved decisions:\nbudget is not decided yet", body["brief"])
        self.assertNotIn("Confirmed requirements:\nbudget is not decided yet", body["brief"])

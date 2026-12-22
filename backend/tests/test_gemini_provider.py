import json
import logging
import os
from io import StringIO
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.providers.factory import create_analysis_provider
from app.providers.gemini import GeminiProvider, GeminiProviderError, _configure_provider_logger
from app.providers.rule_based import RuleBasedProvider


class QuotaFailure(Exception):
    code = 429


def valid_gemini_payload() -> dict:
    return {
        "details": [
            {"key": "overview", "label": "Project overview", "icon": "↗", "question": "What is the project's primary purpose and desired outcome?", "confirmed": ["Student management system"], "unresolved": [], "evidence": ["Student management system"], "status": "Confirmed", "detail": "Student management system"},
            {"key": "audience", "label": "Audience", "icon": "◎", "question": "Who are the primary users, and what roles do they have?", "confirmed": ["Teachers"], "unresolved": [], "evidence": ["Teachers"], "status": "Confirmed", "detail": "Teachers"},
            {"key": "scope", "label": "Scope & deliverables", "icon": "◫", "question": "Which features and deliverables are in scope for the first release?", "confirmed": ["Student records"], "unresolved": ["database selection"], "evidence": ["Student records", "database selection"], "status": "Unclear", "detail": "Confirmed: Student records. Unresolved: database selection"},
            {"key": "timeline", "label": "Timeline", "icon": "◷", "question": "What exact target date and milestones should the team plan for?", "confirmed": ["two months"], "unresolved": [], "evidence": ["two months"], "status": "Confirmed", "detail": "two months"},
            {"key": "budget", "label": "Budget", "icon": "$", "question": "What budget range or spending limit should the team plan around?", "confirmed": [], "unresolved": [], "evidence": [], "status": "Missing", "detail": "No budget mentioned"},
        ],
        "brief": (
            "PROJECT OVERVIEW\nConfirmed requirements:\nStudent management system\n\n"
            "AUDIENCE\nConfirmed requirements:\nTeachers\n\n"
            "SCOPE & DELIVERABLES\nConfirmed requirements:\nStudent records\n\n"
            "SCOPE & DELIVERABLES\nUnresolved decisions:\ndatabase selection\n\n"
            "TIMELINE\nConfirmed requirements:\ntwo months"
        ),
        "questions": [
            {"text": "Which database should the project use?", "source": "Scope & deliverables"},
            {"text": "What budget range or spending limit should the team plan around?", "source": "Budget"},
        ],
        "confirmedCount": 3,
        "provider": "gemini",
    }


class GeminiProviderTests(unittest.TestCase):
    def make_provider(self, output_text: str | None = None) -> tuple[GeminiProvider, Mock]:
        client = Mock()
        client.interactions.create.return_value = SimpleNamespace(output_text=output_text)
        return GeminiProvider(api_key="test-only-key", model="gemini-3.8-flash", client=client), client

    def test_gemini_is_selected_when_key_is_configured_and_provider_is_auto(self) -> None:
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-only-key",
            "GEMINI_MODEL": "gemini-test-model",
            "BRIEFREADY_ANALYSIS_PROVIDER": "auto",
        }):
            provider = create_analysis_provider()
        self.assertIsInstance(provider, GeminiProvider)
        self.assertEqual(provider.model, "gemini-test-model")

    def test_rule_based_provider_remains_selectable(self) -> None:
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-only-key",
            "BRIEFREADY_ANALYSIS_PROVIDER": "rule_based",
        }):
            provider = create_analysis_provider()
        self.assertIsInstance(provider, RuleBasedProvider)

    def test_rule_based_provider_needs_no_gemini_credentials(self) -> None:
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "",
            "BRIEFREADY_ANALYSIS_PROVIDER": "rule_based",
        }):
            provider = create_analysis_provider()
        self.assertIsInstance(provider, RuleBasedProvider)

    def test_provider_logger_emits_info_and_warnings_without_duplicate_handlers(self) -> None:
        logger = logging.getLogger("app.providers.gemini")
        handlers = [handler for handler in logger.handlers if getattr(handler, "_briefready_gemini_handler", False)]
        self.assertEqual(logger.level, logging.INFO)
        self.assertFalse(logger.propagate)
        self.assertEqual(len(handlers), 1)
        handler = handlers[0]
        output = StringIO()

        with patch.object(handler, "stream", output):
            logger.info("analysis_stage=logger_test outcome=success")
            logger.warning("analysis_stage=logger_test outcome=error")
            _configure_provider_logger()
            _configure_provider_logger()

        self.assertIn("analysis_stage=logger_test outcome=success", output.getvalue())
        self.assertIn("analysis_stage=logger_test outcome=error", output.getvalue())
        self.assertEqual(
            len([item for item in logger.handlers if getattr(item, "_briefready_gemini_handler", False)]),
            1,
        )

    def test_interactions_structured_response_validates_confirmed_and_unresolved_items(self) -> None:
        provider, client = self.make_provider(json.dumps(valid_gemini_payload()))
        result = provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        self.assertEqual(result.provider, "gemini")
        self.assertEqual(result.details[2].confirmed, ["Student records"])
        self.assertEqual(result.details[2].unresolved, ["database selection"])
        self.assertIn("database selection", result.brief)
        self.assertIn("Unresolved decisions:", result.brief)
        self.assertIn(
            ("Which database should the project use?", "Scope & deliverables"),
            [(question.text, question.source) for question in result.questions],
        )
        call = client.interactions.create.call_args.kwargs
        self.assertEqual(call["model"], "gemini-3.8-flash")
        self.assertEqual(call["input"], "Source request (preserve evidence exactly):\n<request>\nStudent management system. Teachers. Student records. database selection. two months.\n</request>")
        self.assertAlmostEqual(call["timeout"], 120.0, places=3)
        self.assertEqual(call["generation_config"], {"thinking_level": "low", "max_output_tokens": 4096})
        self.assertEqual(call["response_format"]["mime_type"], "application/json")
        self.assertIn("properties", call["response_format"]["schema"])
        self.assertGreater(call["timeout"], 0)

    def test_generation_schema_contains_only_model_owned_top_level_fields(self) -> None:
        provider, client = self.make_provider(json.dumps(valid_gemini_payload()))
        provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        schema = client.interactions.create.call_args.kwargs["response_format"]["schema"]
        self.assertEqual(set(schema["properties"]), {"details", "confirmedCount"})
        self.assertEqual(set(schema["required"]), {"details", "confirmedCount"})
        detail_schema = schema["$defs"]["GeminiGenerationDetail"]
        self.assertEqual(
            set(detail_schema["properties"]),
            {"key", "confirmed", "unresolved", "evidence", "status", "detail"},
        )

    def test_omitted_fields_are_populated_server_side(self) -> None:
        payload = valid_gemini_payload()
        for field in ("brief", "questions", "provider"):
            payload.pop(field)
        for detail in payload["details"]:
            for field in ("label", "icon", "question"):
                detail.pop(field)
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        self.assertEqual(len(result.details), 5)
        self.assertEqual(result.confirmedCount, 3)
        self.assertEqual(
            [(detail.key, detail.label, detail.icon, detail.question) for detail in result.details],
            [
                ("overview", "Project overview", "↗", "What is the project's primary purpose and desired outcome?"),
                ("audience", "Audience", "◎", "Who are the primary users, and what roles do they have?"),
                ("scope", "Scope & deliverables", "◫", "Which features and deliverables are in scope for the first release?"),
                ("timeline", "Timeline", "◷", "What exact target date and milestones should the team plan for?"),
                ("budget", "Budget", "$", "What budget range or spending limit should we plan around?"),
            ],
        )
        self.assertTrue(result.brief)
        self.assertIn("Student management system", result.brief)
        self.assertEqual(result.provider, "gemini")
        self.assertGreater(len(result.questions), 0)

    def test_successful_analysis_logs_each_timing_stage(self) -> None:
        provider, _ = self.make_provider(json.dumps(valid_gemini_payload()))
        request = "Student management system. Teachers. Student records. database selection. two months."

        with self.assertLogs("app.providers.gemini", level="INFO") as captured:
            provider.analyze(request)

        logged = "\n".join(captured.output)
        self.assertIn("analysis_stage=prompt_schema_preparation attempt=1 duration_ms=", logged)
        self.assertIn("analysis_stage=gemini_api_attempt outcome=success attempt=1 duration_ms=", logged)
        self.assertIn("analysis_stage=response_json_validation outcome=success duration_ms=", logged)
        self.assertIn("analysis_stage=evidence_checkpoint_validation outcome=success duration_ms=", logged)
        self.assertIn("analysis_stage=total_backend_analysis outcome=success duration_ms=", logged)
        self.assertNotIn(request, logged)

    def test_successful_attempt_logs_numeric_usage_metadata(self) -> None:
        provider, client = self.make_provider(json.dumps(valid_gemini_payload()))
        client.interactions.create.return_value = SimpleNamespace(
            output_text=json.dumps(valid_gemini_payload()),
            usage=SimpleNamespace(
                total_input_tokens=1234,
                total_output_tokens=456,
                total_thought_tokens=78,
            ),
        )

        with self.assertLogs("app.providers.gemini", level="INFO") as captured:
            provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        logged = "\n".join(captured.output)
        self.assertIn("analysis_stage=gemini_api_attempt outcome=success attempt=1", logged)
        self.assertIn("total_input_tokens=1234", logged)
        self.assertIn("total_output_tokens=456", logged)
        self.assertIn("total_thought_tokens=78", logged)
        self.assertNotIn("Private source request", logged)
        self.assertNotIn(json.dumps(valid_gemini_payload()), logged)

    def test_successful_attempt_handles_missing_usage_metadata(self) -> None:
        provider, client = self.make_provider(json.dumps(valid_gemini_payload()))
        client.interactions.create.return_value = SimpleNamespace(
            output_text=json.dumps(valid_gemini_payload()),
            usage=None,
        )

        with self.assertLogs("app.providers.gemini", level="INFO") as captured:
            result = provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        logged = "\n".join(captured.output)
        self.assertEqual(result.provider, "gemini")
        self.assertIn("analysis_stage=gemini_api_attempt outcome=success attempt=1", logged)
        self.assertNotIn("total_input_tokens=", logged)
        self.assertNotIn("total_output_tokens=", logged)
        self.assertNotIn("total_thought_tokens=", logged)

    def test_retry_timing_logs_include_all_attempts_and_backoff_in_total(self) -> None:
        provider, client = self.make_provider()
        clock = [0.0]
        call_durations = iter((2.0, 3.0, 5.0))
        attempts = [0]

        class TransientFailure(Exception):
            code = 503

        def create_interaction(**_kwargs):
            attempts[0] += 1
            clock[0] += next(call_durations)
            if attempts[0] < 3:
                raise TransientFailure("temporary upstream failure")
            return SimpleNamespace(output_text=json.dumps(valid_gemini_payload()))

        def advance_sleep(delay: float) -> None:
            clock[0] += delay

        client.interactions.create.side_effect = create_interaction
        request = "Student management system. Teachers. Student records. database selection. two months."
        with (
            patch("app.providers.gemini.time.perf_counter", side_effect=lambda: clock[0]),
            patch("app.providers.gemini.time.sleep", side_effect=advance_sleep),
            patch("app.providers.gemini.random.uniform", side_effect=(0.25, 0.5)),
        ):
            with self.assertLogs("app.providers.gemini", level="INFO") as captured:
                result = provider.analyze(request)

        self.assertEqual(result.provider, "gemini")
        self.assertEqual(client.interactions.create.call_count, 3)
        logged = "\n".join(captured.output)
        self.assertIn("analysis_stage=gemini_api_attempt outcome=error attempt=1 duration_ms=2000.0", logged)
        self.assertIn("analysis_stage=gemini_api_attempt outcome=error attempt=2 duration_ms=3000.0", logged)
        self.assertIn("analysis_stage=gemini_api_attempt outcome=success attempt=3 duration_ms=5000.0", logged)
        self.assertIn("analysis_stage=total_backend_analysis outcome=success duration_ms=10750.0", logged)
        self.assertNotIn(request, logged)

    def test_invalid_json_or_schema_response_is_rejected(self) -> None:
        provider, _ = self.make_provider("not json")
        with self.assertRaises(GeminiProviderError) as raised:
            provider.analyze("Short request")
        self.assertEqual(raised.exception.kind, "invalid_response")

    def test_response_with_non_source_evidence_is_rejected(self) -> None:
        payload = valid_gemini_payload()
        payload["details"][0]["confirmed"] = ["Invented project"]
        payload["details"][0]["evidence"] = ["Invented project"]
        payload["details"][0]["detail"] = "Invented project"
        payload["brief"] = payload["brief"].replace("Student management system", "Invented project")
        provider, _ = self.make_provider(json.dumps(payload))
        with self.assertRaises(GeminiProviderError) as raised:
            provider.analyze("Student management system. Teachers. Student records. database selection. two months.")
        self.assertEqual(raised.exception.kind, "invalid_response")

    def test_quota_failure_is_returned_without_rule_based_fallback(self) -> None:
        provider, client = self.make_provider()
        client.interactions.create.side_effect = QuotaFailure("rate limited")
        with self.assertRaises(GeminiProviderError) as raised:
            provider.analyze("Request text")
        self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(raised.exception.kind, "quota")

    def test_timeout_failure_is_returned_without_rule_based_fallback(self) -> None:
        provider, client = self.make_provider()
        client.interactions.create.side_effect = TimeoutError("request timed out")
        with self.assertRaises(GeminiProviderError) as raised:
            provider.analyze("Request text")
        self.assertEqual(raised.exception.status_code, 504)
        self.assertEqual(raised.exception.kind, "timeout")
        client.interactions.create.assert_called_once()

    def test_transient_server_error_retries_with_retry_after(self) -> None:
        provider, client = self.make_provider(json.dumps(valid_gemini_payload()))
        class UpstreamFailure(Exception):
            code = 503
            response = SimpleNamespace(headers={"Retry-After": "2"})
        client.interactions.create.side_effect = [UpstreamFailure("busy"), SimpleNamespace(output_text=json.dumps(valid_gemini_payload()))]
        with patch("app.providers.gemini.time.sleep") as sleep:
            result = provider.analyze("Student management system. Teachers. Student records. database selection. two months.")
        self.assertEqual(result.provider, "gemini")
        self.assertEqual(client.interactions.create.call_count, 2)
        sleep.assert_called_once_with(2.0)

    def test_retry_after_30_seconds_skips_retry_and_preserves_503_mapping(self) -> None:
        provider, client = self.make_provider()
        class UpstreamFailure(Exception):
            code = 503
            response = SimpleNamespace(headers={"Retry-After": "30"})
        client.interactions.create.side_effect = UpstreamFailure("temporary failure")

        with patch("app.providers.gemini.time.sleep") as sleep:
            with self.assertRaises(GeminiProviderError) as raised:
                provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.kind, "unavailable")
        client.interactions.create.assert_called_once()
        sleep.assert_not_called()

    def test_transient_server_statuses_are_retryable_but_429_and_auth_are_not(self) -> None:
        success = SimpleNamespace(output_text=json.dumps(valid_gemini_payload()))
        for status in (500, 502, 503, 504, 529):
            provider, client = self.make_provider()
            class StatusFailure(Exception):
                response = None
            failure = StatusFailure("temporary provider failure")
            failure.code = status
            client.interactions.create.side_effect = [failure, success]
            with patch("app.providers.gemini.time.sleep"):
                result = provider.analyze("Student management system. Teachers. Student records. database selection. two months.")
            self.assertEqual(result.provider, "gemini")
            self.assertEqual(client.interactions.create.call_count, 2)
        for status in (429, 401, 403):
            provider, client = self.make_provider()
            class StatusFailure(Exception):
                response = None
            failure = StatusFailure("provider status")
            failure.code = status
            client.interactions.create.side_effect = failure
            with patch("app.providers.gemini.time.sleep") as sleep:
                with self.assertRaises(GeminiProviderError):
                    provider.analyze("Request text")
            client.interactions.create.assert_called_once()
            sleep.assert_not_called()

    def test_transient_retry_is_bounded(self) -> None:
        provider, client = self.make_provider()
        failure = Exception("upstream unavailable")
        failure.code = 503
        client.interactions.create.side_effect = failure
        with patch("app.providers.gemini.time.sleep") as sleep:
            with self.assertRaises(GeminiProviderError) as raised:
                provider.analyze("Request text")
        self.assertEqual(client.interactions.create.call_count, 3)
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(sleep.call_count, 2)

    def test_retry_after_over_cap_logs_safe_skip_diagnostics(self) -> None:
        provider, client = self.make_provider()
        class UpstreamFailure(Exception):
            code = 503
            response = SimpleNamespace(headers={"Retry-After": "31"})
        client.interactions.create.side_effect = UpstreamFailure("temporary failure")

        with patch("app.providers.gemini.time.sleep") as sleep:
            with self.assertLogs("app.providers.gemini", level="WARNING") as captured:
                with self.assertRaises(GeminiProviderError):
                    provider.analyze("Private client request")

        logged = "\n".join(captured.output)
        self.assertIn("reason=retry_after_exceeds_cap", logged)
        self.assertIn("http_status=503", logged)
        self.assertIn("attempt=1", logged)
        self.assertIn("retry_delay_seconds=31.00", logged)
        self.assertIn("remaining_budget_seconds=", logged)
        self.assertNotIn("Private client request", logged)
        client.interactions.create.assert_called_once()
        sleep.assert_not_called()

    def test_retry_delay_exceeding_remaining_budget_logs_safe_skip_diagnostics(self) -> None:
        provider, client = self.make_provider()
        class UpstreamFailure(Exception):
            code = 503
            response = SimpleNamespace(headers={"Retry-After": "2"})
        client.interactions.create.side_effect = UpstreamFailure("temporary failure")

        with (
            patch("app.providers.gemini.time.perf_counter", side_effect=[0.0, 0.0, 119.0, 119.0, 119.0, 119.0, 119.0, 119.0, 119.0]),
            patch("app.providers.gemini.time.sleep") as sleep,
        ):
            with self.assertLogs("app.providers.gemini", level="WARNING") as captured:
                with self.assertRaises(GeminiProviderError):
                    provider.analyze("Private client request")

        logged = "\n".join(captured.output)
        self.assertIn("reason=insufficient_time_budget", logged)
        self.assertIn("http_status=503", logged)
        self.assertIn("attempt=1", logged)
        self.assertIn("retry_delay_seconds=2.00", logged)
        self.assertIn("remaining_budget_seconds=1.00", logged)
        self.assertNotIn("Private client request", logged)
        client.interactions.create.assert_called_once()
        sleep.assert_not_called()

    def test_upstream_504_and_deadline_exceeded_map_to_timeout(self) -> None:
        for error in (SimpleNamespace(code=504, status="GATEWAY_TIMEOUT"), SimpleNamespace(code=500, status="DEADLINE_EXCEEDED")):
            translated = GeminiProvider._translate_api_error(error)
            self.assertEqual(translated.status_code, 504)
            self.assertEqual(translated.kind, "timeout")

    def test_json_schema_and_content_failures_log_safe_diagnostics(self) -> None:
        request = "Private source phrase"
        cases = ["not json", json.dumps({"private": "client response"})]
        for output, expected in ((cases[0], "JSON parsing"), (cases[1], "schema validation")):
            provider, _ = self.make_provider(output)
            with self.assertLogs("app.providers.gemini", level="INFO") as captured:
                with self.assertRaises(GeminiProviderError):
                    provider.analyze(request)
            logs = "\n".join(captured.output)
            self.assertIn(expected, logs)
            self.assertIn("analysis_stage=response_json_validation outcome=error", logs)
            self.assertIn("duration_ms=", logs)
            self.assertIn("analysis_stage=total_backend_analysis outcome=error duration_ms=", logs)
            self.assertNotIn(request, logs)
            self.assertNotIn("client response", logs)

        payload = valid_gemini_payload()
        payload["details"][0]["confirmed"] = [request]
        payload["details"][0]["evidence"] = [request]
        provider, _ = self.make_provider(json.dumps(payload))
        with self.assertLogs("app.providers.gemini", level="INFO") as captured:
            with self.assertRaises(GeminiProviderError):
                provider.analyze(request)
        logs = "\n".join(captured.output)
        self.assertIn("content validation", logs)
        self.assertIn("analysis_stage=evidence_checkpoint_validation outcome=error", logs)
        self.assertIn("analysis_stage=total_backend_analysis outcome=error duration_ms=", logs)
        self.assertNotIn(request, logs)

    def test_invalid_structured_response_is_rejected_without_fallback(self) -> None:
        provider, client = self.make_provider('{"details": []}')
        with self.assertRaises(GeminiProviderError) as raised:
            provider.analyze("Student management system.")
        self.assertEqual(raised.exception.kind, "invalid_response")
        client.interactions.create.assert_called_once()

    def test_invalid_checkpoint_keys_and_missing_checkpoint_are_rejected(self) -> None:
        cases = (
            ("unknown key", lambda payload: payload["details"][2].update(key="unknown")),
            ("missing checkpoint", lambda payload: payload["details"].pop()),
            ("duplicate checkpoint key", lambda payload: payload["details"][2].update(key="audience")),
        )
        request = "Student management system. Teachers. Student records. database selection. two months."

        for name, mutate in cases:
            with self.subTest(case=name):
                payload = valid_gemini_payload()
                mutate(payload)
                provider, _ = self.make_provider(json.dumps(payload))

                with self.assertRaises(GeminiProviderError) as raised:
                    provider.analyze(request)

                self.assertEqual(raised.exception.kind, "invalid_response")

    def test_brief_is_rebuilt_with_every_confirmed_item_even_if_gemini_omits_one(self) -> None:
        payload = valid_gemini_payload()
        scope = payload["details"][2]
        scope["confirmed"] = ["Student records", "Attendance", "Examination results", "Attendance"]
        scope["unresolved"] = ["database selection"]
        scope["evidence"] = ["Student records", "Attendance", "Examination results", "database selection"]
        scope["status"] = "Unclear"
        scope["detail"] = "Confirmed: Student records. Unresolved: database selection"
        payload["brief"] = (
            "SCOPE & DELIVERABLES\nConfirmed requirements:\n- Student records\n"
            "Unresolved decisions:\n- database selection"
        )
        request = (
            "Student management system. Teachers. Student records. Attendance. "
            "Examination results. database selection. two months."
        )
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze(request)

        scope_section = result.brief.split("Scope & deliverables", maxsplit=1)[1].split("Timeline", maxsplit=1)[0]
        confirmed_section = scope_section.split("Unresolved decisions:", maxsplit=1)[0]
        unresolved_section = scope_section.split("Unresolved decisions:", maxsplit=1)[1]
        for requirement in ("Student records", "Attendance", "Examination results"):
            self.assertIn(f"- {requirement}", confirmed_section)
            self.assertIn(requirement, scope_section)
        self.assertEqual(confirmed_section.count("- Attendance"), 1)
        self.assertNotIn("database selection", confirmed_section)
        self.assertIn("- database selection", unresolved_section)
        self.assertEqual(
            [section.splitlines()[0] for section in result.brief.split("\n\n")],
            ["Project overview", "Audience", "Scope & deliverables", "Timeline", "Budget"],
        )
        self.assertEqual(result.provider, "gemini")

    def test_questions_are_rebuilt_for_each_unresolved_decision_and_vague_deadline(self) -> None:
        payload = valid_gemini_payload()
        payload["details"][0]["confirmed"] = ["online store for handmade jewellery"]
        payload["details"][0]["evidence"] = ["online store for handmade jewellery"]
        payload["details"][1]["confirmed"] = ["Customers"]
        payload["details"][1]["evidence"] = ["Customers"]
        scope = payload["details"][2]
        scope["confirmed"] = ["product listings", "product images", "shopping cart", "customer contact options"]
        scope["unresolved"] = ["payment method", "payment method", "delivery partner"]
        scope["evidence"] = [*scope["confirmed"], "payment method", "delivery partner"]
        scope["status"] = "Unclear"
        scope["detail"] = "Scope details"
        timeline = payload["details"][3]
        timeline["confirmed"] = ["before the festival season"]
        timeline["unresolved"] = ["exact launch date"]
        timeline["evidence"] = ["before the festival season", "exact launch date"]
        timeline["status"] = "Unclear"
        timeline["detail"] = "Timeline details"
        budget = payload["details"][4]
        budget["confirmed"] = []
        budget["unresolved"] = ["budget is not decided yet"]
        budget["evidence"] = ["budget is not decided yet"]
        budget["status"] = "Unclear"
        budget["detail"] = "Budget details"
        payload["confirmedCount"] = 2
        payload["questions"] = [
            {"text": "", "source": "Wrong checkpoint"},
            {"text": "Irrelevant duplicate?", "source": "Audience"},
            {"text": "Irrelevant duplicate?", "source": "Audience"},
        ]
        request = (
            "online store for handmade jewellery. Customers. product listings, product images, shopping cart, "
            "customer contact options. before the festival season. exact launch date. budget is not decided yet. "
            "payment method. delivery partner."
        )
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze(request)

        questions = [(question.text, question.source) for question in result.questions]
        self.assertEqual(questions, [
            ("Which payment methods should be supported?", "Scope & deliverables"),
            ("Which delivery partner should be used?", "Scope & deliverables"),
            ("What date does the festival-season deadline refer to?", "Timeline"),
            ("What budget range or spending limit should we plan around?", "Budget"),
        ])
        self.assertEqual(len({text.casefold() for text, _ in questions}), len(questions))

    def test_missing_checkpoint_gets_one_correct_question_and_model_questions_are_ignored(self) -> None:
        payload = valid_gemini_payload()
        payload["questions"] = ["not a question object", {"text": None}]
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze("Student management system. Teachers. Student records. database selection. two months.")

        budget = [question for question in result.questions if question.source == "Budget"]
        self.assertEqual(len(budget), 1)
        self.assertEqual(budget[0].text, "What budget range or spending limit should we plan around?")
        self.assertTrue(all(question.text.strip() and question.source in {
            detail.label for detail in result.details
        } for question in result.questions))

    def test_combined_payment_and_delivery_arrangements_generate_two_questions(self) -> None:
        unresolved_text = "I haven't decided on online payment or delivery arrangements."
        payload = valid_gemini_payload()
        scope = payload["details"][2]
        scope["confirmed"] = ["product listings"]
        scope["unresolved"] = [unresolved_text]
        scope["evidence"] = ["product listings", unresolved_text]
        scope["status"] = "Unclear"
        scope["detail"] = f"Confirmed: product listings. Unresolved: {unresolved_text}"
        payload["confirmedCount"] = 3
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze(f"Student management system. Teachers. product listings. {unresolved_text} two months.")

        scope_result = next(detail for detail in result.details if detail.key == "scope")
        relevant_questions = [question for question in result.questions if question.source == "Scope & deliverables"]
        self.assertEqual(
            [question.text for question in relevant_questions],
            [
                "Which payment methods should be supported?",
                "Should customers have pickup, local delivery, or both?",
            ],
        )
        self.assertEqual(scope_result.unresolved, [unresolved_text])
        self.assertIn(unresolved_text, scope_result.evidence)
        self.assertEqual(
            len({question.text.casefold() for question in result.questions}),
            len(result.questions),
        )

    def test_separate_online_payment_and_delivery_arrangements_generate_two_questions(self) -> None:
        payload = valid_gemini_payload()
        scope = payload["details"][2]
        scope["confirmed"] = ["product listings"]
        scope["unresolved"] = ["online payment", "delivery arrangements"]
        scope["evidence"] = ["product listings", "online payment", "delivery arrangements"]
        scope["status"] = "Unclear"
        scope["detail"] = "Confirmed: product listings. Unresolved: online payment; delivery arrangements"
        payload["confirmedCount"] = 3
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze(
            "Student management system. Teachers. product listings. online payment. delivery arrangements. two months."
        )

        scope_result = next(detail for detail in result.details if detail.key == "scope")
        relevant_questions = [question for question in result.questions if question.source == "Scope & deliverables"]
        self.assertEqual(
            [(question.text, question.source) for question in relevant_questions],
            [
                ("Which payment methods should be supported?", "Scope & deliverables"),
                ("Should customers have pickup, local delivery, or both?", "Scope & deliverables"),
            ],
        )
        self.assertEqual(scope_result.unresolved, ["online payment", "delivery arrangements"])
        self.assertIn("online payment", scope_result.evidence)
        self.assertIn("delivery arrangements", scope_result.evidence)
        self.assertEqual(
            len({question.text.casefold() for question in result.questions}),
            len(result.questions),
        )

    def test_confirmed_checkpoints_do_not_generate_questions(self) -> None:
        payload = valid_gemini_payload()
        scope = payload["details"][2]
        scope["unresolved"] = []
        scope["evidence"] = ["Student records"]
        scope["status"] = "Confirmed"
        scope["detail"] = "Student records"
        budget = payload["details"][4]
        budget["confirmed"] = ["budget $5000"]
        budget["evidence"] = ["budget $5000"]
        budget["status"] = "Confirmed"
        budget["detail"] = "budget $5000"
        payload["confirmedCount"] = 5
        payload["questions"] = [{"text": "What is the budget?", "source": "Budget"}]
        provider, _ = self.make_provider(json.dumps(payload))

        result = provider.analyze(
            "Student management system. Teachers. Student records. database selection. two months. budget $5000"
        )

        self.assertEqual(result.questions, [])

    def test_failure_diagnostic_logs_duration_status_type_and_redacted_message(self) -> None:
        request_text = "Private client request with confidential scope."
        api_key = "AIzaSyA-0123456789abcdefghijklmnopqrstuvwxyz"

        class DiagnosticFailure(Exception):
            code = 503

            def __init__(self) -> None:
                self.message = (
                    f"Provider failed for {request_text}; api_key={api_key}; "
                    "Authorization: Bearer test-auth-token; response_secret=private-response-value"
                )
                super().__init__(self.message)

        provider, client = self.make_provider()
        client.interactions.create.side_effect = DiagnosticFailure()
        with self.assertLogs("app.providers.gemini", level="INFO") as captured:
            with self.assertRaises(GeminiProviderError):
                provider.analyze(request_text)

        logged = "\n".join(captured.output)
        self.assertIn("duration_ms=", logged)
        self.assertIn("http_status=503", logged)
        self.assertIn("exception_type=DiagnosticFailure", logged)
        self.assertIn("analysis_stage=gemini_api_attempt outcome=error attempt=1 duration_ms=", logged)
        self.assertIn("analysis_stage=total_backend_analysis outcome=error duration_ms=", logged)
        self.assertNotIn(request_text, logged)
        self.assertNotIn(api_key, logged)
        self.assertNotIn("test-auth-token", logged)
        self.assertNotIn("private-response-value", logged)
        self.assertIn("[REDACTED]", logged)

    def test_diagnostic_error_message_is_truncated(self) -> None:
        provider, client = self.make_provider()

        class LongFailure(Exception):
            message = "diagnostic " + ("z" * 500)

        client.interactions.create.side_effect = LongFailure()
        with self.assertLogs("app.providers.gemini", level="WARNING") as captured:
            with self.assertRaises(GeminiProviderError):
                provider.analyze("request")

        logged = "\n".join(captured.output)
        self.assertIn("…", logged)
        self.assertLess(len(logged), 600)


if __name__ == "__main__":
    unittest.main()

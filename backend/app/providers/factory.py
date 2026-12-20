import os

from app.providers.base import AnalysisProvider
from app.providers.gemini import GeminiProvider
from app.providers.rule_based import RuleBasedProvider


def create_analysis_provider() -> AnalysisProvider:
    mode = os.getenv("BRIEFREADY_ANALYSIS_PROVIDER", "auto").strip().casefold()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"

    if mode == "rule_based":
        return RuleBasedProvider()
    if mode not in {"auto", "gemini"}:
        raise RuntimeError("BRIEFREADY_ANALYSIS_PROVIDER must be 'auto', 'gemini', or 'rule_based'.")
    if not api_key:
        if mode == "gemini":
            raise RuntimeError("GEMINI_API_KEY is required when BRIEFREADY_ANALYSIS_PROVIDER=gemini.")
        return RuleBasedProvider()
    return GeminiProvider(api_key=api_key, model=model)

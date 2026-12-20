from typing import Protocol

from app.schemas import AnalyzeResponse


class AnalysisProvider(Protocol):
    """Interface for replaceable analysis providers."""

    def analyze(self, request: str) -> AnalyzeResponse:
        """Analyze one request and return the shared response contract."""

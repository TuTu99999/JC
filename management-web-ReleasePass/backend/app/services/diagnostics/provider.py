"""Bounded OpenAI-compatible Responses adapter, routed through configured 9Router."""

from typing import Any, Protocol

import httpx

from app.config import Settings
from app.schemas.diagnostics import AnalysisResult


class DiagnosticFailure(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Provider(Protocol):
    def respond(
        self, role: str, inputs: list[dict[str, Any]], tools: list[dict[str, Any]], timeout: float
    ) -> dict[str, Any]: ...


class OpenAIProvider:
    def __init__(self, settings: Settings):
        self.settings = settings

    def respond(
        self, role: str, inputs: list[dict[str, Any]], tools: list[dict[str, Any]], timeout: float
    ) -> dict[str, Any]:
        key = self.settings.diagnostic_key()
        if not key:
            raise DiagnosticFailure("AI_NOT_CONFIGURED")
        try:
            with httpx.Client(
                timeout=min(40, timeout), follow_redirects=False, trust_env=False
            ) as client:
                response = client.post(
                    self.settings.diagnostics_base_url + "/responses",
                    headers={"Authorization": "Bearer " + key},
                    json={
                        "model": self.settings.diagnostics_model,
                        "input": inputs,
                        "tools": tools,
                        "store": False,
                        "max_output_tokens": 3000,
                        "text": {
                            "format": {
                                "type": "json_schema",
                                "name": "diagnostic_result",
                                "schema": AnalysisResult.model_json_schema(),
                                "strict": True,
                            }
                        },
                    },
                )
            if response.status_code == 429:
                raise DiagnosticFailure("PROVIDER_RATE_LIMITED")
            if not response.is_success:
                marker = response.text[:4000].lower()
                if response.status_code in (401, 403) or any(
                    value in marker
                    for value in ("token_expired", "token is expired", "signing in again")
                ):
                    raise DiagnosticFailure("PROVIDER_AUTH_EXPIRED")
                raise DiagnosticFailure("PROVIDER_ERROR")
            result: dict[str, Any] = response.json()
            if result.get("status") != "completed":
                raise DiagnosticFailure("PROVIDER_INCOMPLETE")
            return result
        except httpx.TimeoutException:
            raise DiagnosticFailure("PROVIDER_TIMEOUT") from None
        except (httpx.HTTPError, ValueError):
            raise DiagnosticFailure("PROVIDER_UNAVAILABLE") from None

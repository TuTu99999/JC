import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings
from app.services.diagnostics.provider import DiagnosticFailure, OpenAIProvider


def settings():
    return Settings(
        _env_file=None,
        openai_api_key=SecretStr("test-gateway-key"),
        diagnostics_api_key_file=None,
        diagnostics_model="cx/gpt-6.1-sol",
    )


def transport(monkeypatch, handler):
    client = httpx.Client
    monkeypatch.setattr(
        "app.services.diagnostics.provider.httpx.Client",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )


def test_gateway_receives_responses_tools_and_structured_format(monkeypatch):
    def handle(request):
        assert str(request.url) == "http://127.0.0.1:20128/v1/responses"
        assert request.headers["Authorization"] == "Bearer test-gateway-key"
        body = json.loads(request.content)
        assert body["model"] == "cx/gpt-6.1-sol" and body["store"] is False
        assert body["tools"][0]["name"] == "read_evidence"
        assert body["text"]["format"]["strict"] is True
        return httpx.Response(200, json={"status": "completed", "output": []})

    transport(monkeypatch, handle)
    response = OpenAIProvider(settings()).respond("REVIEWER", [], [{"name": "read_evidence"}], 10)
    assert response["status"] == "completed"


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (429, {}, "PROVIDER_RATE_LIMITED"),
        (
            503,
            {"error": {"message": "upstream token_expired; secret value"}},
            "PROVIDER_AUTH_EXPIRED",
        ),
        (401, {}, "PROVIDER_AUTH_EXPIRED"),
        (500, {}, "PROVIDER_ERROR"),
        (200, {"status": "incomplete"}, "PROVIDER_INCOMPLETE"),
    ],
)
def test_gateway_errors_are_safe(monkeypatch, status, body, code):
    transport(monkeypatch, lambda request: httpx.Response(status, json=body))
    with pytest.raises(DiagnosticFailure, match="^" + code + "$"):
        OpenAIProvider(settings()).respond("REVIEWER", [], [], 10)


def test_gateway_timeout_and_invalid_configuration(monkeypatch):
    def timeout(request):
        raise httpx.ReadTimeout("private upstream data")

    transport(monkeypatch, timeout)
    with pytest.raises(DiagnosticFailure, match="^PROVIDER_TIMEOUT$"):
        OpenAIProvider(settings()).respond("REVIEWER", [], [], 1)
    for url in (
        "http://external.test/v1",
        "https://secret:password@host/v1",
        "https://host/v1?key=secret",
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, diagnostics_base_url=url)

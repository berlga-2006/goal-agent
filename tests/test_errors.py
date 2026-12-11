from __future__ import annotations

from goal_agent.errors import external_error_reference, friendly_external_error


def test_quota_error_is_actionable() -> None:
    message = friendly_external_error(RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded"))
    assert "quota or rate limit" in message
    assert "GEMINI_MODEL" in message


def test_auth_error_does_not_echo_secret_guidance() -> None:
    message = friendly_external_error(RuntimeError("401 API key not valid"))
    assert message == "Gemini authentication failed. Check GEMINI_API_KEY and restart."


def test_unavailable_error_advises_retry_and_preserves_data() -> None:
    error = RuntimeError("503 SERVICE_UNAVAILABLE")
    assert "Retry the same message" in friendly_external_error(error)
    assert external_error_reference(error) == "RuntimeError HTTP 503 SERVICE_UNAVAILABLE"


def test_tls_error_is_not_mislabeled_as_generic_unavailable() -> None:
    message = friendly_external_error(RuntimeError("SSL: CERTIFICATE_VERIFY_FAILED"))
    assert "TLS certificate" in message



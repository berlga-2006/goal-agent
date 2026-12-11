from __future__ import annotations

import re


def friendly_external_error(exc: Exception) -> str:
    """Translate common provider failures without exposing credentials or request bodies."""

    text = str(exc).lower()
    if any(marker in text for marker in ("resource_exhausted", "rate limit", "429", "quota")):
        return (
            "The configured Gemini project has reached a quota or rate limit. "
            "Wait for the limit to reset or select another available GEMINI_MODEL."
        )
    if any(marker in text for marker in ("api key not valid", "invalid api key", "unauthenticated", "401")):
        return "Gemini authentication failed. Check GEMINI_API_KEY and restart."
    if any(marker in text for marker in ("permission_denied", "403", "access denied")):
        return "The external service denied access. Check the account, API enablement, and scopes."
    if any(marker in text for marker in ("service_unavailable", "unavailable", "503")):
        return (
            "Gemini temporarily reported that its service was unavailable. "
            "Retry the same message; your local data is unchanged."
        )
    if any(
        marker in text
        for marker in ("certificate verify failed", "certificate_verify_failed", "sslerror", "tls")
    ):
        return (
            "A TLS certificate check failed while contacting an external service. "
            "Check the network, proxy, or system certificate configuration."
        )
    if any(marker in text for marker in ("timeout", "connection")):
        return "The network request failed or timed out. Your local data is unchanged."
    return f"{type(exc).__name__}: {exc}"


def external_error_reference(exc: Exception) -> str:
    """Return non-sensitive provider diagnostics suitable for the terminal."""

    text = str(exc)
    status_match = re.search(r"\b(400|401|403|404|408|409|429|500|502|503|504)\b", text)
    status = f" HTTP {status_match.group(1)}" if status_match else ""
    symbolic = next(
        (
            marker
            for marker in (
                "RESOURCE_EXHAUSTED",
                "UNAUTHENTICATED",
                "PERMISSION_DENIED",
                "NOT_FOUND",
                "SERVICE_UNAVAILABLE",
                "UNAVAILABLE",
                "DEADLINE_EXCEEDED",
            )
            if marker.lower() in text.lower()
        ),
        "",
    )
    suffix = f" {symbolic}" if symbolic else ""
    return f"{type(exc).__name__}{status}{suffix}".strip()


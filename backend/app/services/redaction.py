"""Multi-stage Secret Redaction Engine for TraceLens AI Investigations.

Processes all evidence items (logs, spans, attributes, metrics, runbooks, events)
before external AI provider transmission.

Note: Regex-based detection significantly reduces accidental secret exposure, but
cannot guarantee 100% detection of arbitrary custom secrets. Additional patterns can
be registered via RedactionPatternRegistry.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Pattern, Tuple


@dataclass(frozen=True)
class RedactionRule:
    """Single deterministic secret redaction rule."""

    category: str
    pattern: Pattern[str]
    replacement: str


DEFAULT_REDACTION_RULES: List[RedactionRule] = [
    # 1. PEM Private Keys (multiline)
    RedactionRule(
        category="private_key",
        pattern=re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.MULTILINE,
        ),
        replacement="[REDACTED_PRIVATE_KEY]",
    ),
    # 2. TraceLens Ingestion Keys
    RedactionRule(
        category="tracelens_ingestion_key",
        pattern=re.compile(r"\btl_live_[A-Za-z0-9_\-]{8,}\b"),
        replacement="[REDACTED_INGESTION_KEY]",
    ),
    # 3. Bearer / Authorization Tokens
    RedactionRule(
        category="bearer_token",
        pattern=re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"),
        replacement=r"\1[REDACTED_BEARER_TOKEN]",
    ),
    # 4. Database & Cache Connection Strings with Credentials
    RedactionRule(
        category="connection_string",
        pattern=re.compile(
            r"(?i)\b((?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s/]+:)([^@\s]+)(@[^\s\"']+)"
        ),
        replacement=r"\1[REDACTED_PASSWORD]\3",
    ),
    # 5. Cloud & SaaS Provider API Keys (OpenAI, Anthropic, Google, AWS, GitHub, Slack)
    RedactionRule(
        category="provider_api_key",
        pattern=re.compile(
            r"\b(?:sk-[A-Za-z0-9\-_]{16,}|AIza[0-9A-Za-z\-_]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,})\b"
        ),
        replacement="[REDACTED_API_KEY]",
    ),
    # 6. Cookie / Session Headers
    RedactionRule(
        category="session_cookie",
        pattern=re.compile(r"(?i)((?:cookie|set-cookie|tracelens_session)\s*[:=]\s*)([^\s;\"',]+)"),
        replacement=r"\1[REDACTED_SESSION_COOKIE]",
    ),
    # 7. Key-Value Secrets (password, secret, api_key, token, auth) in text/JSON/env
    RedactionRule(
        category="credential_kv",
        pattern=re.compile(
            r"(?i)(['\"]?(?:password|passwd|pwd|secret|secret_key|api_key|apikey|access_token|refresh_token|auth_token|private_key)['\"]?\s*[:=]\s*['\"]?)([^\s'\",}\]]{4,})"
        ),
        replacement=r"\1[REDACTED_SECRET]",
    ),
]


@dataclass
class RedactionReport:
    """Audit summary of redactions performed without recording secret values."""

    total_redactions: int = 0
    counts_by_category: Dict[str, int] = field(default_factory=dict)

    def record(self, category: str, count: int) -> None:
        if count <= 0:
            return
        self.total_redactions += count
        self.counts_by_category[category] = self.counts_by_category.get(category, 0) + count

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_redactions": self.total_redactions,
            "counts_by_category": dict(self.counts_by_category),
        }


class SecretRedactor:
    """Applies deterministic multi-stage redaction across nested structures and strings."""

    def __init__(self, extra_rules: List[RedactionRule] | None = None) -> None:
        self.rules: List[RedactionRule] = list(DEFAULT_REDACTION_RULES)
        if extra_rules:
            self.rules.extend(extra_rules)

    def redact_text(self, text: str, report: RedactionReport) -> str:
        """Redact all matching secret patterns from a string."""
        if not text:
            return text
        result = text
        for rule in self.rules:
            result, count = rule.pattern.subn(rule.replacement, result)
            if count > 0:
                report.record(rule.category, count)
        return result

    def redact_value(self, value: Any, report: RedactionReport) -> Any:
        """Recursively redact strings inside dicts, lists, and tuples."""
        if isinstance(value, str):
            return self.redact_text(value, report)
        if isinstance(value, dict):
            redacted_dict: Dict[str, Any] = {}
            for k, v in value.items():
                # Never mutate evidence_id keys or values
                if k == "evidence_id":
                    redacted_dict[k] = v
                else:
                    redacted_dict[k] = self.redact_value(v, report)
            return redacted_dict
        if isinstance(value, list):
            return [self.redact_value(item, report) for item in value]
        if isinstance(value, tuple):
            return tuple(self.redact_value(item, report) for item in value)
        return value

    def redact_bundle(self, bundle_dict: Dict[str, Any]) -> Tuple[Dict[str, Any], RedactionReport]:
        """Deep-copy and redact an entire evidence bundle dictionary."""
        report = RedactionReport()
        cloned = copy.deepcopy(bundle_dict)
        redacted = self.redact_value(cloned, report)
        return redacted, report

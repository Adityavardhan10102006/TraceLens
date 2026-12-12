# TraceLens — Production Security Audit

**Audit Date:** 2026-12-12  
**Scope:** Authentication, session management, RBAC, tenant isolation, OTLP ingestion, AI secret redaction, API request guards, and dependency posture.

---

## 1. Security Controls Verified (Automated)

| Control | Implementation | Verification |
|---|---|---|
| **Password Hashing** | Argon2id via `argon2-cffi` (`backend/app/core/security.py`) | `test_auth_api.py` (PASS) |
| **Session Tokens & Cookies** | 256-bit random tokens, SHA-256 hash stored in `sessions`, `HttpOnly`, `SameSite=Lax`, `Secure=true` in production | `test_auth_api.py`, `test_otlp_ingest.py` (PASS) |
| **CSRF Origin Validation** | `RequestTrackingMiddleware` rejects cross-origin cookie-authenticated state-changing requests (`403 FORBIDDEN`) | `test_phase09_hardening.py` (PASS) |
| **Rate Limiting** | Sliding-window rate limiters on `/auth/register`, `/auth/login`, `/ingest/otlp`, `/ingest/v1/*` (`429`) | `test_phase09_hardening.py` (PASS) |
| **Payload Size Limits** | `TRACELENS_INGESTION_MAX_BODY_BYTES` enforced on raw & gzip-decompressed ingestion payloads (`413`) | `test_phase09_hardening.py`, `ingest.py` (PASS) |
| **Ingestion Key Security** | `tl_live_*` shown once; SHA-256 `key_hash` stored in `ingestion_keys`; revoked keys return `401` | `test_ingestion_api.py` (PASS) |
| **Workspace RBAC & Isolation** | `owner`, `admin`, `engineer`, `viewer` matrix enforced server-side; cross-tenant queries return `403` | `test_workspace_rbac.py`, `test_otlp_ingest.py` (PASS) |
| **AI Secret Redaction** | `SecretRedactor` strips API keys, bearer tokens, DB URIs, cookies, and PEM private keys before LLM egress | `test_investigations.py` (PASS) |
| **Error & Log Masking** | `SecretMaskingFilter` + `redactSecrets` (`scripts/env.js`); error responses never expose `TRACELENS_SECRET_KEY` or tracebacks | `test_logging.py`, `test_phase12_readiness.py` (PASS) |
| **SQL Injection Prevention** | SQLAlchemy 2.0 ORM + parameterized ClickHouse `{param:Type}` bindings | `test_queries_api.py`, `test_repositories.py` (PASS) |

---

## 2. Dependency Audit & Unresolved Risks

- **Node.js (`pnpm audit --json`):** 0 advisories reported locally (offline sandbox; re-run `pnpm audit` in a connected CI runner before release).
- **Python (`pip`):** 165 packages installed; `pip-audit` is not installed in the local Python environment.
- **In-Process Rate Limiter:** `SlidingWindowRateLimiter` (`backend/app/core/rate_limit.py`) stores counters in process memory; multi-replica API deployments should also enforce rate limits at the reverse proxy.
- **Regex Redaction Boundary:** `SecretRedactor` (`backend/app/services/redaction.py`) mitigates common secret formats before LLM egress but cannot guarantee 100% detection of arbitrary custom secrets.

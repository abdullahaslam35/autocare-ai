# Security hardening (EPIC-7, Jira KAN-49)

Added on 8 December 2026 for the supervisor's cyber security review. All 201 backend tests pass
(`python -m pytest tests -q`); 18 of them are new security tests in `backend/tests/test_security.py`.

## What changed

| Control | What it does | Where | Jira |
|---|---|---|---|
| Login lockout | 5 wrong passwords for one email within 15 min → that account is locked 15 min (HTTP 429). 20 failures from one IP → that IP is locked (password spraying). | `security.py` `LoginGuard`, `api.py` `/auth/login` | KAN-50 |
| Argon2id passwords | New passwords are hashed with Argon2id (19 MiB, 2 passes). Old PBKDF2 hashes still work and are upgraded automatically at the next sign-in. | `auth.py`, `accounts.py` | KAN-29 |
| Real logout | Every token has a random `jti`. `POST /api/v1/auth/logout` stores it in table `revokedtoken`, so a copied token stops working. | `auth.py`, `api.py`, `sql/schema.*.sql` | KAN-50 |
| Access control / IDOR | Owner endpoints already checked ownership; now proven by tests: user B gets 403 on user A's vehicle health, maintenance, diagnosis and edit. Owners get 403 on admin pages. | `tests/test_security.py` | KAN-51 |
| Security headers | CSP (inline script allowed only by its SHA-256 hash), X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy, HSTS on HTTPS, `no-store` on API responses. | `security.py` `SecurityHeaders` | KAN-52 |
| Strict CORS | Browsers may call the API only from this app or `localhost` dev servers. Extra origins: `AUTOCARE_CORS_ORIGINS`. | `api.py` | KAN-52 |
| Prompt-injection screening | Retrieved passages containing instruction-like text ("ignore previous instructions", "you are now…", `<system>`, hidden characters…) are dropped before the LLM sees them and reported in `signals.evidence_blocked_injection`. 10/10 test attacks blocked, 0/5 normal manual sentences flagged. | `security.py`, `service.py` | KAN-53 |
| PII redaction | Phone numbers (03xx / +92), CNIC, emails and dashed plates (LEA-1234) are masked in answers and citation excerpts. Fault codes, oil grades and units are left alone. | `security.py`, `service.py` | KAN-54 |
| Upload checks | The real file type is read from the file's first bytes (a renamed .exe or .html is rejected). EXIF metadata, including GPS location, is removed before the photo goes to OCR or a vision model. | `security.py`, `scan.py` | KAN-55 |
| Google sign-in | `api.py` includes the server-side Google token verification from commit 4bf9e1d (the laptop copy still decoded the token without checking it). | `api.py` | KAN-14 |

## Setup on a laptop

```
cd backend
pip install argon2-cffi
```
Without it the app still runs and uses PBKDF2; with it, passwords use Argon2id.
The `revokedtoken` table is created automatically when the server starts.

## Not done yet (still open in Jira)

- KAN-56: encrypt phone / registration fields and a full security audit-log table (failed logins are logged with Python logging for now).
- KAN-57: OWASP ZAP scan, `pip-audit`, `npm audit`, gitleaks in CI.
- KAN-58: STRIDE threat model chapter.
- The web app's Sign-out button does not call `/api/v1/auth/logout` yet; the endpoint works (see tests).
- The lockout counter is in memory, so it resets when the server restarts.

# FULATO Voice Assistant Test Plan

## 1. Automated Tests
- Unit tests for multi-provider chat model filtering, ranking, and fallback (`tests/test_providers_and_offline.py`).
- Unit tests for account isolation, Member/Admin tool allowlists, and permission guards (`tests/test_isolation.py`, `tests/test_security_models.py`).
- Frontend strict TypeScript + Vite production build (`npm run build`).

## 2. Windows Acceptance Matrix
- App visible, minimized, closed to tray, login startup toggle, mic denied/revoked, offline mode, provider unavailable, emergency stop.

## 3. Android Acceptance Matrix (Physical Device Required)
- Foreground, background, screen locked, Android 13/14/15+ foreground-service compliance, mic denied, notification denied, battery optimization, Force Stop behavior, offline mode, emergency stop.

## 4. Reporting Standard
Every test item is reported strictly as `PASSED`, `FAILED`, `PARTIALLY PASSED`, `NOT RUN`, or `BLOCKED`.

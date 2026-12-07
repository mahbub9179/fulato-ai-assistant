# FULATO Universal Voice Actions & Safety Policy

## 1. Action Registry Architecture
FULATO routes natural multilingual speech through the existing LLM tool registry (`assistant/tools.py`) rather than rigid hardcoded phrase lists.

| Category | Examples | Risk Level | Confirmation |
|---|---|---|---|
| Applications | Open WhatsApp, Chrome, YouTube, Settings | Low | Direct (when authorized) |
| WhatsApp | Open chat & prefill message via deep link (`wa.me` / intent) | Low (prefill) / High (auto-send via Business API) | User reviews and taps Send |
| Phone Calls | Open native dialer (`ACTION_DIAL`) | Low (dialer) / High (direct call) | Confirm contact & number before calling |
| Email | Open default mail composer (`mailto:`) / connected Gmail API | Low (draft) / High (send) | Explicit confirmation before sending |
| Media | Play, pause, next, previous, volume | Low | Direct |
| Computer Files & Power | Delete files, shutdown, restart, security changes | High | Mandatory explicit confirmation |
| Personal Assistant | Reminders, alarms, notes, document search, web research | Low | Direct |

## 2. Honest Execution Verification
- Every tool verifies its actual execution outcome before reporting success.
- Ordinary WhatsApp deep links only open and prefill the message; FULATO never claims a deep link sent the message automatically.
- Spoken commands can never bypass account isolation or Member/Admin role restrictions.

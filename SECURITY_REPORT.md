# Security and production check, 29 December 2026

Attacked on a local copy with stand-ins for Sarvam and the alert services. The live site only got ordinary requests. "Defended" means that the attack was tried and failed.

## Found and fixed

| What | Severity | Where | Fix |
|---|---|---|---|
| The box for the emergency address could not be saved, because a new part of the page had the same name | High (safety) | `web/index.html` | Renamed. A test now checks that every name is used once |
| Three false alarms in an hour, each followed by "I'm okay", used up the limit and the next real alarm was not sent | High (safety) | `live/alert.py` | Tests, "I'm okay" and real alarms are counted separately, and real ones get 20 an hour |
| Uploads from other websites were read into memory before being refused | Medium | `live/server.py` | They are refused first. At most 12 uploads are held at once, 6 from one address, and each has 60 seconds |
| Sitting in a squat forever made every frame slower, and one socket could send frames without limit | Medium | `live/engine.py`, `live/curl.py`, `live/server.py` | Capped at 3,000 frames for a rep and 90 frames a second for a socket |
| Odd JSON (half characters, a list instead of a language) crashed 7 endpoints with a 500 | Low | `live/server.py`, `live/own.py` | One reader for all JSON, and types are checked |
| The API described itself at `/openapi.json` | Low | `live/server.py` | Turned off |
| The server named its software | Info | `render.yaml` | Header removed |
| GitHub Actions were named by a tag that can move | Low | `.github/workflows/tests.yml` | Fixed to exact commits |
| Five newer test files did not run before a deploy | Low | `.github/workflows/tests.yml` | They do now |

## Defended

- Hidden files and path tricks, CORS, posting from other sites, sockets from other sites, other HTTP methods.
- Guessing the PIN or the report key: 10 tries an hour for one visitor, and nobody else is locked out.
- An alarm without the PIN sends nothing and shows no name. 20 copies of one alarm sent at once make one message.
- Paid calls are limited, also when sent all at once, with a made-up `X-Forwarded-For`, or from many addresses of one IPv6 home.
- HTML, SVG, programs, PHP and zip files sent as photos or recordings, and files that are too big.
- Scripts in names, messages and addresses. A strict Content-Security-Policy is a second line of defence.
- Coach lines are signed, so the app can't be used as a free voice service. A spoken reply can be fetched once.
- Safety rules answer chest pain before any model, so a prompt can't talk them down.
- No secrets in the code, its whole history, public answers or logs. No known holes in the libraries (`pip-audit`).

## Doesn't apply

Accounts, passwords, OTP, sessions, cookies, JWT, roles, SQL, payments, coupons and webhooks: the app has none of them. History, plans and clips stay in the visitor's browser.

## Left as it is

- The daily limit on Sarvam credits is shared. Many people working together could use it up, and the coach would then fall back to the browser's voice until the next day.
- The PIN counts are kept in memory, so a restart clears them. Use a long PIN.
- Changing `render.yaml` makes Render deploy at once, before the tests finish. Code changes do wait for the tests.
- Clips are not encrypted. Anyone using the same browser profile can watch them.
- Not tested: a real flood of traffic, the live alert services, and Sarvam's own systems.

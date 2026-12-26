# The weekly report, by Sarvam Cowork

A Cowork agent reads the week from the app every Sunday evening and emails it.

1. In `.env`, or the host's settings, set `ALERT_PIN` (6 or more characters) and `REPORT_TOKEN` (32 or more random characters, for example from `openssl rand -hex 24`).
2. In the app, open **You and your safety contact** and enter the PIN. That device now sends its sets to the report.
3. In Cowork, add the **Gmail** connector, and save the app as a custom API: the app's address, with `REPORT_TOKEN` as the key.
4. Add the skill in `weekly-report/SKILL.md`, with your app's address in it. Create an agent with that skill, Gmail and the custom API, and run it once by hand.
5. Under **Scheduled Tasks**, run it every Sunday at 8 PM.

Without the PIN nothing is sent, and without the token nobody can read it.

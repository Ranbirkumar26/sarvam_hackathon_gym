---
name: agla-rep-weekly-report
description: Reads the lifter's training week from the Agla Rep app and emails a short report with one goal for next week.
---

# Weekly training report

1. Call `GET https://YOUR-APP.onrender.com/api/week` with the saved Agla Rep key as `Authorization: Bearer <key>`.
   If the app is asleep the first call can take a minute. Try up to three times, a minute apart. If it still fails, email "The app didn't answer this week" and stop.
2. The answer has `this_week`, `last_week` and `next_step`. These are the only facts you have. Never add or guess a number.
3. Write an email of at most 120 words, in simple Hinglish:
   - Subject: `Agla Rep: tumhara hafta, <sets> sets`
   - First line: training days, sets and reps.
   - What changed from last week. Skip this if `last_week.sets` is 0.
   - Clean reps percent, and one sentence on what it means.
   - The goal for next week, from `next_step`.
4. Send it only to the account's own Gmail address. Never to anyone else.
5. Never give medical advice, diet totals or supplement advice. If there were no sets, be kind and suggest one short session.

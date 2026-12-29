# Agla Rep

A gym coach that talks between reps. Upload a video of your set and press play. Each rep is judged while the video plays, and a Sarvam voice tells you the one thing to fix before the next rep starts.

- Exercises: squat, shoulder press, bench press, bicep curl
- Languages: English, Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Punjabi, Odia

![Sketch of the main screen](docs/main-screen-sketch.png)


## Train live, talk, and get help

Press **Use the camera** and put the phone or laptop where it can see your whole body. It works in a phone's browser too, on a secure (https) page.

- **Every rep is called live**, with the same coach as for videos. The set ends by itself when you stop.
- **Between sets it listens.** It asks how hard the set felt, answers questions about the set from what it measured, and helps with training, food and recovery, in all 11 languages, in their own letters or in English ones. It answers in the script you write in, or in the language the coach is set to. Chest pain, a call for help and "I'm okay" are recognised in every language by fixed rules, without waiting for a translation. It refuses other topics, but not a hello. Saaras hears, Sarvam 105B answers, Bulbul speaks.
- **It watches for trouble** the whole time the camera is on: stuck under the weight for 6 seconds, a sudden fall, lying still, or dropping out of view. It asks "Are you okay?" and counts down from 10. A clear yes stops it. Anything else sounds a siren and messages your contact.

| You mention | What happens |
| --- | --- |
| Ordinary soreness | Rest and recovery advice |
| Joint pain, sharp or lasting pain, dizziness, a medical condition | It won't guess. See a doctor or physiotherapist |
| Chest pain, fainting, numbness | Stop, call 112, and it offers to alert your contact |
| Steroids, crash diets, an eating problem | A fixed, careful reply, never tips |

## Before and after the set

- **Plan today.** Say "20 minutes, legs and shoulders" or "aaj vrat hai, halka workout". Sarvam 105B works out what you asked for. Fixed rules then choose the sets from the lifts the camera can coach and your own last weights (`live/session.py`). Rest is timed, and each set is loaded for you.
- **Check a meal.** Say it, type it or photograph it. A model only names the foods and servings. Calories, protein, carbs, fat and fibre, for each food and the whole meal, come from a table of 91 common Indian foods (`live/meal.py`), so the same plate always gives the same answer. The table holds typical values, so a real plate can easily be 20% off. A food that isn't in the table is marked as the AI's guess.
- **Show me how.** The same rep done right and wrong, side by side in 3D, for the thirteen mistakes the camera looks for most. After a set, one button opens the mistake you made.
- **Progress.** Days this week, weeks in a row on target, your best sets, and a picture of any set to share, with a green or red plate for every rep. It all stays in your browser.
- **Learn the lift.** Setup, steps, breathing and muscles for each exercise. Tap a step and both 3D figures hold that moment.
- **Muscles.** A body map of what you trained this week, since you started, or by strength, with when each muscle last worked and what to train next.
- **Strength ranks.** Nine ranks, Wood to Olympian, from your weight, clean reps and body weight. Only reps the camera judged clean count. The estimated best single uses Epley's formula; the tables for each lift are our own estimate (`web/ranks.js`).
- **Badges.** For clean reps, total weight lifted, lifting your own body weight, fixing a mistake and resting well. None of them reward training every day.
- **Big screen.** The camera fills the page, with the count, the call and the rest timer large enough to read from across the room. The alarm still covers it.
- **A four-step tour** on the first visit, with a practice run of "Are you okay?".
- **Gym tools.** Name, describe or photograph a machine and see the muscles it works, how to use it and what goes wrong (`live/machine.py` holds 21; anything else is marked as the AI's answer). Also which plates go on the bar, and what one set is worth at other reps.
- **For parents.** Eight gentle chair and wall moves in the parent's language, with a message from you read out first. The moves and words are fixed, sore joints are left out, and it listens for "done" and "again" (`live/parents.py`).
- **Tells you where to stand.** Out loud, in your language: come closer, step back, move to the middle, tilt the camera, turn on a light, and "Perfect. Stay right there." In the middle of a set it only speaks up when reps would be missed (`web/place.js`).
- **Clips for your doctor or trainer.** While the camera is on it keeps a few seconds of each rep it called wrong, and of the last rep before you say something hurts. "Record me", pressed or said, keeps anything else. Add a note, then share or download. The videos stay in your browser (`web/clips.js`). They show how you moved, not why it hurts.
- **Hands-free.** With the camera on, say start, stop, skip, repeat, how many or record me, in any of the 11 languages. A call for help mid-set rings the alarm.
- **Hear my week.** The coach reads out your week. Every number is counted by rules, not written by a model.
- **Make your own coach.** Describe a character. Sarvam 105B writes the lines, Prism checks them, and the server signs each one so it can only speak words it wrote (`live/own.py`).
- **Install it** as an app from the browser.
- **Pick your coach.** Bade Bhaiya teases you, Principal Ma'am marks your set like an exam, Padosi Aunty compares you with Sharma ji's son, and the Station Announcer calls your next rep, in Hindi and English. Form corrections and safety lines stay plain with every coach.

**Sarvam products, each with one job**

| Product | Job |
| --- | --- |
| Bulbul (text to speech) | The coach's voice, with a tone for each situation |
| Saaras | Hears you between sets, in English, Hindi or a mix |
| Sarvam 105B, on Token Factory | Answers questions, using what the camera measured |
| Prism | A second check for emergencies beside the fixed rules, by probability |
| Mayura | Carries the chat in every language the coach speaks, so the safety rules read all of them. Also puts the emergency alert in your contact's language (`ALERT_LANGUAGE`) |
| Dictate | "Bench, 60 kilos, 8 reps" becomes a logged set |
| Token Factory | Serves Sarvam 105B, and Gemma 4, which looks at meal photos |
| Document AI | Reads a photo of a training plan or diet chart, and sets up your next set from it |
| Voice Agents | A spoken weekly check-in that knows your week. If you mention chest pain, the fixed rules cut in. Setup: [agent/check-in.md](agent/check-in.md) |
| Cowork | An agent reads your week from the app and emails a report every Sunday. Setup: [cowork/README.md](cowork/README.md) |
| Content Studio | Dubs the "how it works" video for the language picker: `scripts/dub.py` |

These rules run before the language model and have fixed replies, so the model can't talk them down. See `live/safety.py`.

**The contact.** Alerts go to one person who agreed to it, set in `.env`, by WhatsApp and Telegram at the same time. A device needs the PIN to send one. Without it, visitors see the siren and a preview. WhatsApp only delivers free text within 24 hours of the contact's last message to the number, unless you add an approved template.

**It can be wrong.** On 44 real clips it asked once, for someone who really did drop to the floor. Being stuck, fainting and being pinned have only been tested on a simulated body. On the bench it notices a pinned bar, not fainting. It never replaces a spotter or safety bars. The Hindi safety lines still need a native check.

Joint positions go to the coach's server, never the picture. What you say is sent to Sarvam.

## Run it

```bash
git clone https://github.com/Ranbirkumar26/sarvam_hackathon_gym.git
cd sarvam_hackathon_gym
./start.sh
```

Open http://localhost:8001. The first run creates `.env`; put your Sarvam API key there and restart. Without a key the browser's own voice speaks instead.

## Put it online

Open [this link](https://render.com/deploy?repo=https://github.com/Ranbirkumar26/sarvam_hackathon_gym), sign in to Render and paste your Sarvam key when it asks. `render.yaml` holds the rest. Every push to `main` runs the tests on GitHub, and Render redeploys only if they pass. The old version keeps running until the new one answers. `/status.html` shows live numbers for every Sarvam product: calls, failures, usual time and p95. Render's free plan sleeps after 15 quiet minutes, and the next visitor waits about a minute. The app visits its own address every 10 minutes to prevent that. It can't wake itself once Render has stopped it, so also point a free monitor like UptimeRobot at `/health` every 5 minutes. `.github/workflows/awake.yml` is a backup, but GitHub often runs it late or not at all.

## What it checks

| Exercise | Any angle | From the side | From the front |
|---|---|---|---|
| Squat | depth, dropping too fast | leaning forward, hips rising first | knees caving in (feet visible) |
| Shoulder press | straight arms, elbows low enough, dropping too fast | leaning back | one arm lagging |
| Bench press | straight arms, low enough, dropping too fast | | one arm lagging (film from your feet) |

Film bench press at bench height. The screen lists which checks the camera angle allows. If the computer misses too many frames of a rep, the rep is counted but not judged.

## How the coach decides what to say

It estimates your effort (RPE, 1 to 10) from how much your reps slow down compared with your first ones. After the set it asks how hard it really felt, and corrects itself for next time.

| Situation | Tone |
|---|---|
| Easy, clean rep | quick count |
| Medium effort, clean rep | confident, normal voice |
| High effort, clean rep | aggressive motivation, with more strain the higher the RPE |
| Stuck halfway up | shouts "Push! Push!" during the rep |
| Form slips | disciplined fix, then a scolding if it keeps happening |
| Form slips at high effort | strict order, then ends the set if it happens again |
| At the limit | calm: stop and rest (after one such rep on the bench, two elsewhere) |
| Target hit | matches the effort: "add weight", "strong set" or "you earned that" |
| Target missed, effort low | scolding |
| Target missed, effort high | respect and motivation |

You choose how it scolds: calm, strict or savage. The rules are in `live/cues.py` and the effort estimate is in `live/effort.py`.

**Memory.** Each set opens from the last one at the same exercise and weight ("Last time you got 8. Today I want 9."), suggests a fair target, and calls out a new best. It never asks for more reps after bad form or a set taken to your limit. The history is kept only in your browser, and one button deletes it. The rules are in `live/memory.py`.

RPE from video is an estimate. It can't see your weight, and it reads low if your first rep is already a struggle.

## The voice

Each tone has its own speed, pitch and loudness, and uses a different style of the same Sarvam voice where there is one. The page adds strain to aggressive lines (grit, brightness and a little speed). All of it is in `live/tones.py` and `web/sound.js`.

Open http://localhost:8001/voice.html to hear every situation, pick a voice for each language and mark what sounds wrong. The words are in `live/languages`, one file per language. The translations have not been checked by native speakers yet.

## How it works

```text
video in the browser -> MediaPipe pose -> 12 joints per frame -> WebSocket /live
  -> live/engine.py (squat) or live/press.py judges each rep as it ends (no looking ahead)
  -> live/effort.py estimates RPE -> live/cues.py picks the words and tone
  -> live/voice.py speaks them with Sarvam text to speech -> web/sound.js adds strain
```

The video stays on your computer. Only the fixed coaching lines go to Sarvam, and each is generated once and cached.

## What has been tested

**Counting.** On 33 real clips of different people, counted by hand: 111 of 113 reps found, 2 extra (both while walking the bar out or racking it). On longer sets: 19 of 19 in the bundled video, 11 of 11 on a dumbbell bench set, 5 of 5 on a shoulder press machine.

**Form.** On clips of good lifters, there were two doubtful calls: one on one of those extra reps, and one "go lower" on a rep that was only just short. Half squats, very bent backs and squats well above level are caught. Milder faults are missed on purpose: some good lifters lean as far forward as some bad reps, so the coach only speaks when it is clear.

**Failing.** It recognised both real failed squats and told the lifter to rest.

**What it can't do**

- Bench press from the side with big plates: they hide the arms. The coach says so instead of guessing. Film from your feet.
- Squats from the side with big plates: it counts, but doesn't judge the back or depth when the plate covers the body.
- Knees caving in, one arm lagging, leaning back and bent arms at the top are tested on simulated lifters only.
- The form limits were set using some of these same clips, so they need checking on new people.

Apart from the bundled video, the clips came from public GitHub projects. They were used for testing and are not in this repository.

- Run the tests: `.venv-live/bin/pip install pytest && .venv-live/bin/python -m pytest tests/test_live.py`

The live coach uses fixed rules. The reinforcement learning work below is the earlier version, which gives its feedback after the whole video is processed.

---

# Earlier version: Adaptive RL Gym Coach

Squat-only submission MVP for a reinforcement-learning gym coach. The app extracts pose landmarks, derives biomechanics features per rep, estimates fatigue and injury risk, chooses a coaching action, and explains the correction.

## Architecture

```text
Video or sample landmarks
        |
        v
MediaPipe/OpenCV pose pipeline -> landmarks.csv -> rep segmentation
        |                                      |
        v                                      v
pose_overlay.mp4                     biomechanics features
                                               |
                                               v
fatigue, injury risk, mistake labels -> RL policy -> coach_outputs.json
                                               |
                                               v
Streamlit demo, charts, report, PPT
```

Core data contracts:

- `landmarks.csv`: frame-level pose landmarks.
- `rep_features.csv`: per-rep biomechanics, fatigue, injury risk, and mistake labels.
- `coach_outputs.json`: per-rep state, action, explanation, reward, and evidence frame.

## Quick start from GitHub

```bash
git clone https://github.com/Ranbirkumar26/sarvam_hackathon_gym.git
cd sarvam_hackathon_gym
python3.11 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python -m src.generate_sample_assets
python -m src.train_rl
python -m src.evaluate
python -m pytest -q
streamlit run app.py
```

Open Streamlit, enter client name, upload `data/sample_videos/real_squat_sample.mov` or use bundled sample checkbox, run analysis, then click `Show results`.

## Local quick start

```bash
python3.11 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python -m src.generate_sample_assets
python -m src.train_rl
python -m src.evaluate
streamlit run app.py
```

## Main Commands

Fast smoke run:

```bash
python -m pytest -q
python -m compileall src app.py report/build_report.py
python -m src.generate_sample_assets
python -m src.train_rl --timesteps 1000 --seeds 13 17 23 --eval-seeds 1001 1002 1003
python -m src.evaluate
streamlit run app.py --server.headless true
```

Submission evidence run:

```bash
python -m src.train_rl --timesteps 50000 --seeds 13 17 23 29 31 --eval-seeds 1001 1002 1003 1004 1005 1006 1007 1008 1009 1010 1011 1012 1013 1014 1015 1016 1017 1018 1019 1020 1021 1022 1023 1024 1025 1026 1027 1028 1029 1030
python -m src.evaluate --eval-seeds 1001 1002 1003 1004 1005 1006 1007 1008 1009 1010 1011 1012 1013 1014 1015 1016 1017 1018 1019 1020 1021 1022 1023 1024 1025 1026 1027 1028 1029 1030 --train-seeds 13 17 23 29 31
python report/build_report.py
node slides/build_deck.mjs
```

## What the Prototype Proves

- Pose estimation detects squat movement when MediaPipe and OpenCV are installed.
- Biomechanics features are extracted per rep.
- Fatigue, injury risk, and user history influence coaching.
- RL policy selects one of eight coaching actions.
- Each coaching action includes problem, reason, correction, and evidence frame.
- Report, PPT, charts, and demo outputs can be generated locally.

## Project Layout

```text
app.py                     Streamlit demo
src/                       Core package
data/profiles/             User profiles
data/sample_landmarks/     Synthetic squat landmark CSV
data/sample_videos/        Bundled real sample plus optional user videos
models/                    Trained DQN or heuristic policy artifact
outputs/                   Analysis outputs, charts, overlay videos
report/                    Report markdown, builder, PDF
slides/                    PPT builder and final deck
tests/                     Pytest tests for core logic
```

## Included submission artifacts

```text
data/sample_videos/real_squat_sample.mov
outputs/real_video_session/latest_session/landmarks.csv
outputs/real_video_session/latest_session/rep_features.csv
outputs/real_video_session/latest_session/coach_outputs.json
outputs/real_video_session/latest_session/pose_overlay.mp4
models/coach_policy.zip
models/rl_runs/coach_policy_seed_13.zip
models/rl_runs/coach_policy_seed_17.zip
models/rl_runs/coach_policy_seed_23.zip
models/rl_runs/coach_policy_seed_29.zip
models/rl_runs/coach_policy_seed_31.zip
outputs/evaluation_metrics.csv
outputs/rl_training/episode_rewards.csv
outputs/rl_training/per_seed_eval_metrics.csv
outputs/rl_training/policy_comparison.csv
outputs/rl_training/reward_ablation.csv
outputs/rl_training/reward_curve.svg
outputs/rl_training/baseline_comparison.svg
outputs/rl_training/action_distribution.svg
outputs/rl_training/run_manifest.json
outputs/fatigue_over_reps.svg
outputs/injury_risk_over_reps.svg
report/Adaptive_RL_Gym_Coach_Report.pdf
slides/final_adaptive_rl_gym_coach_v3.pptx
QA_BUG_LOG.md
submission_manifest.md
```

## Demo Flow

1. Select sample profile.
2. Upload squat video, or use bundled real sample video.
3. Run analysis.
4. Click `Show results` after analysis completes.
5. Review user-side coaching explanation and technical-side model reasoning.
6. Review rep table, fatigue chart, injury-risk chart, coaching actions, overlay video, and evidence frames.

## Test status

Final verified commands:

```bash
python -m compileall src app.py report/build_report.py
python -m pytest -q
python -m src.generate_sample_assets
python -m src.train_rl --timesteps 50000 --seeds 13 17 23 29 31 --eval-seeds 1001 1002 1003 1004 1005 1006 1007 1008 1009 1010 1011 1012 1013 1014 1015 1016 1017 1018 1019 1020 1021 1022 1023 1024 1025 1026 1027 1028 1029 1030
python -m src.evaluate --eval-seeds 1001 1002 1003 1004 1005 1006 1007 1008 1009 1010 1011 1012 1013 1014 1015 1016 1017 1018 1019 1020 1021 1022 1023 1024 1025 1026 1027 1028 1029 1030 --train-seeds 13 17 23 29 31
streamlit run app.py --server.headless true
```

Current result: `34 passed`. Supplied real squat video processed successfully with 17 detected reps.

## RL Evidence Summary

The final RL evidence uses real Stable-Baselines3 DQN episode logs from simulator training, not scripted reward values. Five fixed training seeds were used: `13, 17, 23, 29, 31`. Held-out evaluation used seeds `1001` through `1030`.

| Metric | DQN mean | Heuristic mean | Random mean | Winner |
|---|---:|---:|---:|---|
| Reward | 0.714965 | 0.871716 | -10.769327 | heuristic |
| Final fatigue | 0.535816 | 0.528991 | 0.882249 | heuristic |
| Final risk | 0.235068 | 0.234774 | 0.715206 | heuristic |
| Repeated mistake rate | 0.000556 | 0.000000 | 0.375000 | heuristic |
| Correction rate | 0.440000 | 0.427778 | 0.897222 | heuristic |

Interpretation: DQN learned useful behavior compared with random, but the deterministic heuristic remained strongest on this simulator. See `docs/04_rl_training_evidence.md` and `outputs/rl_training/`.

## Notes

- Real video analysis requires `opencv-python` and `mediapipe`.
- Browser-playable overlay video requires local `ffmpeg`; without it, OpenCV may write an `mp4v` overlay that some browsers display as a black video.
- RL training uses Stable-Baselines3 when installed. If unavailable, training writes a deterministic heuristic policy artifact so the demo still runs.
- RL training evidence is simulator-based. Real squat video validates the inference and dashboard path only.
- Sample landmarks are synthetic and support reproducible tests and charts.
- Included real squat sample: `data/sample_videos/real_squat_sample.mov`.
- Real-video analysis outputs are under `outputs/real_video_session/`.
- On macOS arm64, old MediaPipe `mp.solutions` wheels may trigger `pip check` platform metadata warnings even when runtime imports and pose APIs work. The tested version is `mediapipe==0.10.21`.

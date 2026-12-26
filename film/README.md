# Demo film

A two-minute explainer. The lifter is animated, but the coaching isn't scripted: `coach.py` sends his joint
positions through the app's own coach, and the film shows the calls, times and effort it gives back.

The voices were made with Sarvam text to speech and acted line by line for the film.

```bash
npm install --prefix film && pip install scipy playwright && cd film
node export.mjs && python coach.py            # the lifter's joints -> the real coach -> calls.json
python audio.py                               # voices, music and gym sounds -> mix.wav, times.json
(cd .. && python -m http.server 8200) &
python shoot.py sheet look.jpg 26 46 85       # check a few moments
python shoot.py seg 0 3771 film.mp4 && ffmpeg -i film.mp4 -i mix.wav -c:v copy -c:a aac agla-rep.mp4
```

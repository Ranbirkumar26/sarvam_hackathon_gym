"""Runs the 3D lifter through the app's own coach, so every call, time and effort in the film is a real one."""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else '..')
from live.cues import Cues
from live.engine import LiveCoach
from live.server import read_frame
out = {}
for name, target, level in (('set', 6, 'strict'), ('easy', 8, 'savage'), ('hard', 8, 'savage')):
    coach, cues, said = LiveCoach(), Cues('squat', target, level), []
    out[name] = {'open': cues.opening()['say']['en-IN'], 'said': said}
    for t, p in json.loads(Path('poses.json').read_text())[name]:
        s = coach.add(*read_frame(json.dumps({'t': t, 'p': p}))[:2])
        def note(kind, cue, **more): said.append({'t': round(t - 1, 2), 'kind': kind, 'say': cue['say']['en-IN'], 'why': (cue['why'] or {}).get('en-IN', ''), 'mood': cue['mood'], 'rpe': cue['rpe'], 'tone': cue['clips'][0]['tone'], **more})
        if s['rep']: r = s['rep']; note('rep', cues.choose(r), n=r.number, up=round(r.up, 2), down=round(r.down, 2), above=r.above, lean=r.lean, issue=list(r.issues), slower=round(r.slower, 2))
        elif s['grind']: note('grind', cues.grind())
    coach.end(); v = cues.verdict(); note('end', v, done=v['done'])
Path('calls.json').write_text(json.dumps(out, indent=1))
for k, v in out.items():
    print(k, v['open'])
    for q in v['said']: print('  ', *q.values())

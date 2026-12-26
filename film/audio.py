"""Puts the voices on a timeline, adds music and gym sounds. Writes mix.wav, and times.json for the picture."""
import json, subprocess, wave
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
R = 48000
rng = np.random.default_rng(4)
def rd(n):
    w = wave.open(f'voices/{n}.wav'); r = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(float) / 32768
    if n[0] == 'n':   # the narrator reads a touch faster
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', f'voices/{n}.wav', '-af', 'atempo=1.07', '-f', 's16le', '-'], capture_output=True).stdout
        x = np.frombuffer(raw, '<i2').astype(float) / 32768
    k = np.flatnonzero(abs(x) > .006); x = x[max(0, k[0] - int(.03 * r)):k[-1] + int(.08 * r)]
    return resample_poly(x, R // r, 1)
V = {n: rd(n) for n in [f'n{i}' for i in range(10)] + [f'c{i}' for i in range(10)] + ['hi', 'ta', 'bn']}
L = {k: len(v) / R for k, v in V.items()}
calls = json.load(open('calls.json'))['set']['said']
CLIP = ['c0', 'c1', 'c2', 'c3', 'c4', 'c5', 'c6']
at, S = {}, [0]
def put(n, t): at[n] = t; return t + L[n]
t = put('n0', .9); t = put('n1', t + .7)
S.append(t + .5); t = put('n2', S[1] + .8)
S.append(t + .7); t = put('c9', S[2] + .8); set0 = t + .5
for c, k in zip(calls, CLIP): t = put(k, set0 + c['t'] + .06)
S.append(t + .9); t = put('n3', S[3] + .5)
S.append(t + .4); t = put('n4', S[4] + .5)
S.append(t + .5); t = put('n5', S[5] + .5)
S.append(t + .7); t = put('n6', S[6] + .5); t = put('c7', t + .35); t = put('n7', t + .5); t = put('c8', t + .35)
S.append(t + .7); t = put('n8', S[7] + .5); t = put('hi', t + .45); t = put('ta', t + .35); t = put('bn', t + .35)
S.append(t + .6); t = put('n9', S[8] + .5)
S.append(t + .9); END = S[9] + 6
n = int(END * R); v = np.zeros(n + R)
cut = at['c6']   # like the app, a new call cuts off the last one
for k, x in V.items():
    x = x.copy(); shout = k in ('c4', 'c5', 'c7', 'hi', 'ta', 'bn')
    if k == 'c5':
        m = min(len(x), int((cut - at[k]) * R)); x = x[:m]; x[-2400:] *= np.linspace(1, 0, 2400)
    if shout: x = np.tanh(x / abs(x).max() * 1.7)
    x *= (.098 if k[0] == 'n' else .125) / np.sqrt((x[abs(x) > .01 * abs(x).max() + .005] ** 2).mean())
    a = int(at[k] * R); v[a:a + len(x)] += x
v = v[:n]; hop = R // 30
e = np.array([np.sqrt((v[i:i + 2 * hop] ** 2).mean()) for i in range(0, n, hop)])
json.dump({'S': S, 'at': at, 'len': L, 'set0': set0, 'end': END, 'env': [round(float(min(q / .18, 1)), 3) for q in e]}, open('times.json', 'w'))
# music: original. A low pulse, a kick and a pluck, thinner while someone explains.
tt = np.arange(n) / R; m = np.zeros((2, n)); f = lambda k: 440 * 2 ** ((k - 69) / 12)
def add(t, x, g=1., pan=.5):
    s = int(t * R)
    if s >= n or s < 0: return
    x = x[:n - s]; m[0, s:s + len(x)] += x * g * (1 - pan) * 2; m[1, s:s + len(x)] += x * g * pan * 2
def seg(d): return np.arange(int(d * R)) / R
def kick(): q = seg(.32); return np.sin(2 * np.pi * (48 * q + 14 * (1 - np.exp(-q * 30)))) * np.exp(-q * 12) * .34
def hat(): q = seg(.07); return sosfilt(butter(2, 7000, 'high', fs=R, output='sos'), rng.normal(0, 1, len(q))) * np.exp(-q * 70) * .035
def clank(g=1): q = seg(1.1); return sum(np.sin(2 * np.pi * h * q + i) * np.exp(-q * d) for i, (h, d) in enumerate([(523, 9), (1187, 7), (1741, 10), (2633, 13), (3979, 18)])) * .018 * g + sosfilt(butter(2, 180, fs=R, output='sos'), rng.normal(0, 1, len(q))) * np.exp(-q * 22) * .5 * g
def whoosh(d=.7): q = seg(d); return sosfilt(butter(2, [300, 2600], 'band', fs=R, output='sos'), rng.normal(0, 1, len(q))) * np.sin(np.pi * q / d) ** 2 * .05
def tick(k=79): q = seg(.25); return np.sin(2 * np.pi * f(k) * q) * np.exp(-q * 28) * .08
def pluck(k): q = seg(.6); return np.sin(2 * np.pi * f(k) * q + 1.4 * np.exp(-q * 16) * np.sin(4 * np.pi * f(k) * q)) * np.exp(-q * 8) * .05
B = 60 / 104; prog = [[45, 57, 60, 64], [41, 57, 60, 65], [48, 55, 60, 64], [43, 55, 59, 62]]
beat0 = S[1]
grind = [set0 + c['t'] for c in calls if c['kind'] == 'grind'][0]; done = at['c6']
for i in range(-60, int(END / B) + 1):
    a = beat0 + i * B; c = prog[(i // 4) % 4]
    if a < 0: continue
    quiet = a < S[1]; full = S[1] <= a < S[2] or S[2] <= a < grind - .8 or done <= a < S[3] or a >= S[7]; out = a > S[9] + 3
    if i % 4 == 0:
        q = seg(4 * B + .5); sh = np.clip(q / .5, 0, 1) * np.clip((4 * B + .5 - q) / .5, 0, 1)
        for j, k in enumerate(c): add(a, sum(np.sin(2 * np.pi * f(k + d) * q) + .3 * np.sin(4 * np.pi * f(k + d) * q) for d in (-.05, .05)) * sh, .016 if j else .03, .35 + .1 * j)
    if quiet or out or grind - .8 <= a < done: continue
    if full or i % 2 == 0: add(a, kick(), 1 if full else .5)
    if full: add(a + B / 2, hat(), 1, .6)
    q = seg(B * .45); add(a + B / 2, np.sin(2 * np.pi * f(c[0]) * q) * np.exp(-q * 6) * .16)
    if full:
        for h in range(2): add(a + h * B / 2, pluck(c[1 + (i * 2 + h * 3) % 3] + 12), .9, .3 + .4 * h)
for k in np.arange(grind - .7, done, .42): add(k, kick(), 1.15); add(k + .16, kick(), .7)   # heartbeat while stuck
for a in S[1:]: add(a - .35, whoosh())
reps = json.loads(subprocess.run(['node', '-e', "import('./motion.js').then(m=>console.log(JSON.stringify(m.SET)))"], capture_output=True, text=True).stdout)
for r in reps: add(set0 + r[0] + r[1] + r[2] - .05, clank(.55))
add(S[9] + .5, clank(1.3)); add(.15, clank(.9))
for i in range(6): add(S[5] + 1 + i * .5, tick(69 + 2 * i))
for i in range(7): add(at['n8'] + L['n8'] * .72 + i * .1, tick(72 + [0, 2, 4, 7, 9, 12, 14][i]))
for i in range(36): add(S[8] + 1 + i * .09, tick(76 + i % 5), .35)
g = np.repeat(np.convolve(e > .02, np.ones(12) / 12, 'same'), hop)[:n]; g = np.pad(g, (0, n - len(g)), 'edge')
m *= (1 - .5 * np.clip(g, 0, 1)) * np.clip(tt / .05, 0, 1) * np.clip((END - tt) / 2.5, 0, 1)
x = np.tanh((m * .9 + v) * 1.25) / 1.25
w = wave.open('mix.wav', 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(R)
w.writeframes((np.clip(x.T, -1, 1) * 32767).astype('<i2').tobytes()); w.close()
print('scenes', [round(s, 1) for s in S], 'set0', round(set0, 2), 'end', round(END, 1)); print({k: round(q, 1) for k, q in at.items()})
print(subprocess.run('ffmpeg -hide_banner -i mix.wav -af ebur128=framelog=quiet:peak=true -f null - 2>&1 | grep -E "I:|Peak:"', shell=True, capture_output=True, text=True).stdout)

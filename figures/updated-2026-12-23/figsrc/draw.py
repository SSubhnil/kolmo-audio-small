"""Draws the eleven static figures of the post "Reverse engineering with coding agents" (version of 23 December 2026).
Needs numpy and a local copy of the dataset. Run: KOLMO_DATA=/path/to/kolmo-audio-small-data python3 draw.py
Writes fig-*.svg into the folder above this one, or into KOLMO_OUT. Paths, the trial loader and its checks are in common.py."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hashlib, math
from common import *
from figlib import *
sys.path.insert(0, TASK + "environment/synth")
import numpy as np, synth
W = 640; OUT = FIGS
INKS, WH = f'style="fill:{INK}"', 'style="fill:#ffffff"'
def out(s, name):
    s.h = int(s.h); open(OUT + name + ".svg", "w").write(s.svg()); print("wrote", name, s.h)
F = json.load(open(PARAMS))["files"]
ALL = load_trials(); UN = [t for t in ALL if t["arm"] == "unaided"]
S5, S6 = "claude-sonnet-5-5", "claude-sonnet-5-6"

def wave(s, x0, w, yc, x, color, k):
    top, bot = [], []
    for px in range(int(w) + 1):
        a = min(px * len(x) // int(w), len(x) - 1); seg = x[a:max(a + 1, (px + 1) * len(x) // int(w))]
        top.append((x0 + px, yc - max(seg.max() * k, .35))); bot.append((x0 + px, yc - min(seg.min() * k, -.35)))
    s.add('<path d="M' + " L".join(f"{p:.0f},{q:.1f}" for p, q in top + bot[::-1]) + f'Z" fill="{color}"/>')

# ---- audio of three real files --------------------------------------------------------------------------------------
N = int(synth.SR * 1.5); PICK = [("solo", 0), ("duet", 22), ("full", 25)]; D = {}
def cut(f, src=None):
    g = dict(f, length=N, events=[e for e in f["events"] if e[0] < N and (src is None or e[6] == src)])
    return synth.render(g)[:, 0].astype(np.int64)
for kind, i in PICK:
    f = F[i]; pcm = synth.render(f)
    assert hashlib.sha256(synth.wav_bytes(pcm, f["channels"])).hexdigest() == HALVES[FILES[i]]["sha256"] and KIND[FILES[i]] == kind
    src = sorted({e[6] for e in f["events"]}, key=lambda p: next(e[0] for e in f["events"] if e[6] == p))
    D[kind] = dict(f=f, lanes=[cut(f)] if kind == "solo" else [cut(f, p) for p in src], mix=cut(f))

# ---- fig-task: settings, generator, file ------------------------------------------------------------------------------
s = Svg(W, 190); y0, h = 30, 100; my = y0 + h / 2
f = D["duet"]["f"]; p = max(f["presets"], key=lambda q: q[1] * (0 < q[2] < 50000)); A, De, S = p[:3]
s.text(8, 18, "hidden settings", "ghead"); s.text(256, 18, "known program", "ghead"); s.text(448, 18, "audio file", "ghead")
s.rect(8, y0, 176, h, fill=BG, stroke=TEAL, sw=2, rx=4)
s.text(96, my - 6, "presets", "ghead", "middle"); s.text(96, my + 18, "notes", "ghead", "middle")
s.arrow(190, my, 250, my, INK, 2); s.rect(256, y0, 124, h, fill=INK, rx=4); s.text(318, my + 5, "synthesiser", "ghead", "middle", WH)
s.arrow(386, my, 442, my, INK, 2); s.rect(448, y0, 184, h, fill=BG, stroke=INK, sw=1.5, rx=4); wave(s, 454, 172, my, D["full"]["mix"], INK, 40 / 32768)
s.path(f"M540,{y0+h+8} v22 H96 v-16", TEAL, 2); s.line(96, y0+h+12, 90, y0+h+19, TEAL, 2); s.line(96, y0+h+12, 102, y0+h+19, TEAL, 2)
s.text(318, y0 + h + 50, "the agent works backwards", "ghead", "middle", f'style="fill:{TEAL}"')
out(s, "fig-task")

# ---- fig-kinds: what one, two and six sources look like -------------------------------------------------------------------
s = Svg(W, 10); LX, LW, FX, LH, k = 100, 240, 392, 26, 26 / 48000; y = 34
s.text(LX, 18, "instruments (hidden)", "ghead"); s.text(FX, 18, "file (their sum)", "ghead")
for kind, name in (("solo", "Solo"), ("duet", "Duet"), ("full", "Full mix")):
    L = D[kind]["lanes"]; n = len(L); hh = max(n * LH, 44); yc = y + hh / 2
    for j, l in enumerate(L): wave(s, LX, LW, yc - n * LH / 2 + (j + .5) * LH, l, MUTED, k)
    s.text((LX + LW + FX) / 2, yc + 7, "=", "big", "middle"); wave(s, FX, 240, yc, D[kind]["mix"], INK, 40 / 65536)
    s.text(8, yc + 5, name, "ghead"); y += hh + 16
s.h = y - 6; out(s, "fig-kinds")

# ---- fig-results: share of files exact, by model and kind ------------------------------------------------------------------
KS = [("solo", "Solos"), ("duet", "Duets"), ("full", "Full mixes")]; M = {}
for t in UN: M.setdefault(NAMES[t["model"]], []).append(t)
sh = lambda m, k: (sum(KIND[f] == k for t in M[m] for f in t["exact"]), len(M[m]) * len(OF_KIND[k]))
some = sorted((m for m in M if sum(sh(m, k)[0] for k in OF_KIND)), key=lambda m: (-sum(len(t["exact"]) for t in M[m]) / len(M[m]), m))
rest = [m for m in M if m not in some]; assert (len(some), len(rest)) == (7, 4)
CX = [186, 342, 498]; CW = 88
s = Svg(W, 10)
for x, (k, n) in zip(CX, KS): s.text(x, 18, n, "ghead")
for r, m in enumerate(some + [None]):
    y = 34 + r * 30; s.text(8, y + 14, m or "Four other models", "gsub", extra=INKS)
    for x, (k, _) in zip(CX, KS):
        a, b = sh(m, k) if m else (0, 1); pc = 100 * a / b
        s.line(x, y, x, y + 18, RULE, 1.5)
        if a: s.rect(x, y + 1, CW * a / b, 16, fill=TEAL, rx=1)
        lab = "0" if not a else f"{math.floor(pc + .5)}%"
        s.text(x + CW * a / b + 7, y + 14, lab, "gnote", extra=INKS if a else "")
        if m: print(m, k, a, b, lab)
s.h = 34 + 8 * 30; out(s, "fig-results")

# ---- fig-cost: unaided charge per exact file --------------------------------------------------------------------------------
cf = json.load(open(NEW + "cost-per-file.json"))
C = {(r["model"], r["arm"], {"full mix": "full"}.get(r["kind"], r["kind"])): r for r in cf["rows"]}
for r in json.load(open(NEW + "cost.json"))["cell_kind"]:      # unrounded charges; efforts of Claude Sonnet 5.6 pooled
    k = (r["model"], r["arm"], r["kind"])
    if k in C and C[k]["cents_per_exact_file"] and not (r["model"] == "Claude Sonnet 5.6" and r["effort"] != "high+xhigh"):
        v = 100 * r["charge"] / r["exact"]; assert abs(v - C[k]["cents_per_exact_file"]) < .02, k; C[k]["cents_per_exact_file"] = v
fmt = lambda v: f"${v/100:.2f}" if v >= 9.95 else f"${v/100:.3f}"
paid = [m for m in some if m in cf["row_order"]]; assert set(paid) == set(cf["row_order"])
s = Svg(W, 10); vmax = max(C[m, "unaided", k]["cents_per_exact_file"] or 0 for m in paid for k, _ in KS)
for x, (k, n) in zip(CX, KS): s.text(x, 18, n, "ghead")
for r, m in enumerate(paid):
    y = 34 + r * 30; s.text(8, y + 14, m, "gsub", extra=INKS)
    for x, (k, _) in zip(CX, KS):
        c = C[m, "unaided", k]; v = c["cents_per_exact_file"]; s.line(x, y, x, y + 18, RULE, 1.5)
        if v is None: s.text(x + 7, y + 14, "none", "gnote"); continue
        few = c["exact"] < 10; w = max(1.5, CW * v / vmax)
        s.rect(x, y + 1, w, 16, fill=RULE if few else INK, rx=1); s.text(x + w + 7, y + 14, fmt(v), "gnote", extra="" if few else INKS)
s.h = 34 + len(paid) * 30; out(s, "fig-cost")

# ---- fig-cost-presets: Claude Sonnet 5.6, with and without the presets ----------------------------------------------------
s = Svg(W, 10); y = 8
for k, n in KS:
    for a, lab, col in (("unaided", "unaided", INK), ("presets", "with presets", TEAL)):
        v = C["Claude Sonnet 5.6", a, k]["cents_per_exact_file"]; w = 330 * v / vmax
        if a == "unaided": s.text(8, y + 13, n, "ghead")
        s.text(212, y + 13, lab, "gnote", "end", extra=INKS); s.rect(222, y + 1, w, 16, fill=col, rx=1); s.text(222 + w + 7, y + 14, fmt(v), "gsub", extra=INKS); y += 22
    y += 14
s.h = y - 6; out(s, "fig-cost-presets")

# ---- fig-trajectory: one passing trial ----------------------------------------------------------------------------------------
PR = json.load(open(NEW + "progress.json")); MAIN = "D2TaEnu"
fs = PR[MAIN]["files"]; tt = lambda v: v["interval_minutes"][1] if v.get("interval_minutes") else v["minute_step"]
tm = sorted(tt(v) for v in fs.values()); full = sorted(tt(v) for f, v in fs.items() if KIND[f] == "full"); assert len(tm) == 39
FASTER = 88.4                            # minute of call 154, at which the agent had made its solver faster
at = lambda m: sum(t <= m + 1e-6 for t in tm)
X, Y = lambda m: 40 + 5 * m, lambda n: 262 - 6 * n
s = Svg(W, 292); s.text(8, 16, "files reproduced", "gnote")
pts = [(X(0), Y(0))]
for m in tm: pts += [(X(m), pts[-1][1]), (X(m), Y(at(m)))]
s.path("M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts + [(X(tm[-1]), Y(0))]) + "Z", "none", 0, "#dcedea"); s.polyline(pts, TEAL, 3)
s.line(X(0), Y(0), X(118), Y(0), RULE, 1.5)
for n in (0, 39): s.text(X(0) - 8, Y(n) + 5, n, "gnote", "end")
for m in (0, 30, 60, 90): s.text(X(m), Y(0) + 20, m, "gnote", "middle")
s.text(X(118), Y(0) + 20, "minutes", "gnote", "end")
j = next(t for t in tm if t > 5); assert at(j) == 17
for m, dx, dy, an, lab in ((j, 10, 24, "start", "17 files"), (full[0], -8, -20, "end", "first full mix"), (FASTER, -10, -26, "end", "faster solver"), (tm[-1], -10, -4, "end", "all 39 files")):
    s.circle(X(m), Y(at(m)), 5, INK); s.text(X(m) + dx, Y(at(m)) + dy, lab, "ghead", an)
print("jump", j, "first full", full[0], "faster", FASTER, "end", tm[-1]); out(s, "fig-trajectory")

# ---- fig-level and fig-fall ----------------------------------------------------------------------------------------------------
f = F[32]; note = next(e for e in sorted(f["events"]) if f["presets"][e[6]][0] == 1024); start, length = note[:2]; A, FT, S, R = f["presets"][note[6]][:4]
pc = lambda v: 100 * v / 65536; true = pc(S); assert f"{true:.1f}" == "61.0" and FT == 4096
s = Svg(W, 96); px = lambda p: 28 + 584 * p / 100; s.line(px(0), 52, px(100), 52, RULE, 2)
for i in range(9): s.rect(px(12.5 * i) - 1.75, 42, 3.5, 20, INK, rx=1); s.text(px(12.5 * i), 84, f"{12.5*i:g}%", "gnote", "middle", INKS)
s.circle(px(true), 52, 6, TEAL); s.text(px(true), 28, "correct level 61.0%", "ghead", "middle", f'style="fill:{TEAL}"'); out(s, "fig-level")

s = Svg(W, 232); E = 7600; X = lambda n: 60 + 390 * n / E; Y = lambda p: 184 - 1.55 * p
env = synth.envelope(E, length, A, FT, S, R); ns = sorted(set(range(0, E, 32)) | {A, A + FT})
s.line(X(0), Y(0), X(E), Y(0), RULE, 1.5); s.polyline([(X(n), Y(pc(int(env[n])))) for n in ns], MUTED, 3)
s.line(X(A), Y(100), X(A + FT), Y(true), TEAL, 4)
s.text(8, 14, "loudness of one note", "gnote"); s.text(52, Y(100) + 5, "100%", "gnote", "end"); s.text(52, Y(0) + 5, "0%", "gnote", "end")
s.text(X(A + FT / 2) + 12, Y(82) - 10, "loses 9.51% of full loudness per 1,000 samples", "ghead", extra=f'style="fill:{TEAL}"')
s.text(X(E) + 12, Y(true) + 5, "resting level 61.0%", "ghead")
s.path(f"M{X(A):.1f},{Y(0)+10} v7 H{X(A+FT):.1f} v-7", TEAL, 2); s.text(X(A + FT / 2), Y(0) + 38, "falls for 4,096 samples", "ghead", "middle"); out(s, "fig-fall")

# ---- fig-presets and fig-arms: full mixes exact in each trial ----------------------------------------------------------------
def arms(name, rows):
    s = Svg(W, 10); y = 26; x0, bw = 236, 300; tot = {}
    s.text(x0, 14, "full mixes reproduced in each trial", "gnote"); s.text(x0 + bw + 12, 14, "total", "gnote")
    for head, model, arm, lab in rows:
        if head: s.text(8, y + 14, head, "glabel"); y += 26
        ts = sorted((sum(KIND[f] == "full" for f in t["exact"]) for t in ALL if t["model"] == model and t["arm"] == arm), reverse=True)
        s.text(8, y + 12 * len(ts) / 2 + 4, lab, "gsub", extra=INKS)
        for i, n in enumerate(ts):
            s.rect(x0, y + 12 * i, bw, 8, FAINT, rx=1)
            if n: s.rect(x0, y + 12 * i, bw * n / 14, 8, TEAL, rx=1)
        s.text(x0 + bw + 12, y + 12 * len(ts) / 2 + 4, f"{sum(ts)} of {14*len(ts)}", "gsub", extra=INKS); print(name, model, arm, ts)
        y += 12 * len(ts) + 16
    s.h = y - 6; out(s, name)
arms("fig-presets", [("Claude Sonnet 5.6", S6, "unaided", "unaided"), (None, S6, "presets", "with presets"), ("Mistral 5 Flash", "mistral-5-flash", "unaided", "unaided"), (None, "mistral-5-flash", "presets", "with presets"), ("Claude Sonnet 5.5", S5, "unaided", "unaided"), (None, S5, "presets", "with presets")])
arms("fig-arms", [(None, S5, "presets", "with presets"), (None, S5, "unaided", "unaided"), (None, S5, "hint", "hint"), (None, S5, "value-list", "value list"), (None, S5, "not-told", "clean notes, not mentioned"), (None, S5, "told", "clean notes, mentioned")])

# ---- fig-tokens: output tokens before the tenth exact duet, one dot per trial --------------------------------------------------
R = [r for r in json.load(open(NEW + "cost.json"))["trials"] if r["arm"] == "unaided"]
s = Svg(W, 10); sx = lambda v: 190 + 330 * v / 300000; y = 20
for m in ("Claude Sonnet 5.6", "Mistral 5 Flash", "Claude Sonnet 5.5"):
    rs = [r for r in R if r["model"] == m]; v = sorted(r["duet_10th"]["output_tokens"] for r in rs if r["duet_10th"]); print(m, v, "never", len(rs) - len(v))
    s.text(8, y + 5, m, "gsub", extra=INKS); s.line(190, y, 520, y, RULE, 1.5)
    put = []
    for q in v:
        dy = next(o for o in (0, -11, 11) if all(abs(sx(q) - a) >= 11 or abs(o - b) >= 11 for a, b in put)); put.append((sx(q), dy)); s.add(f'<circle cx="{sx(q):.1f}" cy="{y + dy}" r="5.5" fill="{TEAL}" stroke="{BG}" stroke-width="1.5"/>')
    s.text(534, y + 5, f"{v[0]/1000:.0f}k to {v[-1]/1000:.0f}k", "gsub", extra=INKS); y += 34
for v in (0, 100, 200, 300): s.text(sx(v * 1000), y + 2, f"{v}k" if v else "0", "gnote", "middle")
s.text(sx(150000), y + 22, "tokens written", "gnote", "middle"); s.h = y + 32; out(s, "fig-tokens")

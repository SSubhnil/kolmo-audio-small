"""Separated files for kolmo-audio-ctl2: tools/taskbuild/kolmo/grammar.py's make_file with two changes, and the
same random draws in the same order otherwise, so note counts, presets and instruments follow the same grammar.

  1. no legato: the lead's gap is drawn from [step//8, step//4], never 0;
  2. each voice sits on its own regular grid, shifted by a fixed fraction of the 16th-note tick (`step`).

Offsets, in sixteenths of a tick:
  lead 0; bass 8 (1/2 tick); pad tones 3, 7, 11 (1/4 tick apart);
  kick 10; snare 18 = kick + 8 and hat 2 = kick - 8 (both 1/2 tick from the kick).
The hat is on the other side of the kick from the snare because in the grammar the two share ticks 4 and 12: the
same +1/2 for both would leave them on one sample. Snare and hat have equal offsets modulo a tick but lie an odd
number of ticks apart. The kick cannot sit at offset 0 or 8 without landing on the lead or the bass.

Only the mono, base-synth configuration is supported (config a: no echo, stereo, kit, vibrato or detune).
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kolmo"))
import grammar  # noqa: E402

OFFSET_16TH = {"lead": 0, "bass": 8, "kick": 10, "snare": 18, "hat": 2, "pad": (3, 7, 11)}


def offset(step, sixteenths):
    return step * sixteenths // 16


def make_file(cfg, seed, kind):
    """Returns (file dict for synth.render, meta). kind is duet or full."""
    assert kind in ("duet", "full")
    assert not any(cfg["features"].values()), "separated files support the base synth only"
    rng = random.Random(seed)
    f = {"channels": 1, "presets": [], "events": [], "echo": None, "kit": None}
    lo, hi = cfg["duration_s"]
    target = int(rng.uniform(lo, hi) * grammar.SR)

    def add_preset(inst, pkind):
        f["presets"].append(grammar.preset(rng, inst, cfg, pkind))
        return len(f["presets"]) - 1

    ev = f["events"]
    bpm = rng.randint(*cfg["tempo"])
    step = (grammar.SR * 60) // (bpm * 4)
    root = rng.randint(0, 11)
    scale = grammar.SCALES[rng.choice(list(grammar.SCALES))]
    prog = rng.choice(grammar.PROGS)
    bars = max(2, target // (16 * step))
    depth = cfg.get("grammar_depth", 2)
    lead_inst = grammar.pick_inst(rng, cfg)
    bass_inst = grammar.pick_inst(rng, cfg, avoid=(lead_inst,))
    lead_p, bass_p = add_preset(lead_inst, "lead"), add_preset(bass_inst, "bass")

    def deg(d, octave):
        n = len(scale)
        return 12 * (octave + d // n) + scale[d % n] + root

    motif, pos, d = [], 0, 0
    while pos < 32:
        L = rng.choice([1, 2, 2, 3, 4])
        if rng.random() < 0.75:
            d = max(-4, min(9, d + rng.choice([-2, -1, -1, 0, 1, 1, 2, 3])))
            motif.append((pos, min(L, 32 - pos), d, rng.choice([0, 0, 0, 12])))
        pos += L
    variants = [motif]
    for _ in range(depth):
        sh = rng.choice([-2, -1, 1, 2, 3])
        v = [(p, L, dd + sh, acc) for (p, L, dd, acc) in variants[-1] if rng.random() > 0.15]
        variants.append(v)
    form = [rng.randrange(len(variants)) for _ in range((bars + 1) // 2)]
    gap = rng.choice([step // 8, step // 4])  # CHANGED: grammar.py draws from [0, step // 8, step // 4]
    base_v = rng.randint(55, 85)
    o_lead = offset(step, OFFSET_16TH["lead"])
    for i, vi in enumerate(form):
        t0 = i * 32 * step
        for (p, L, dd, acc) in variants[vi]:
            vel = min(110, base_v + (15 if p % 4 == 0 else 0) + rng.randint(-6, 6))
            ev.append((t0 + p * step + o_lead, L * step - gap, lead_inst, deg(dd, 5) + acc - (12 if acc else 0), vel, 64, lead_p, 0))
    bass_rhythm = rng.choice([[0, 8], [0, 4, 8, 12], [0, 6, 8, 14], [0, 2, 4, 6, 8, 10, 12, 14]])
    o_bass = offset(step, OFFSET_16TH["bass"])
    for b in range(len(form) * 2):
        chord = prog[b % len(prog)]
        for p in bass_rhythm:
            L = (bass_rhythm + [16])[bass_rhythm.index(p) + 1] - p
            ev.append((b * 16 * step + p * step + o_bass, L * step - step // 4, bass_inst, deg(chord, 3), rng.randint(60, 85), 64, bass_p, 0))
    has_pad = False
    if kind == "full":
        kick_p, snare_p, hat_p = add_preset(grammar.INST["sine"], "drum"), add_preset(grammar.INST["noise"], "drum"), add_preset(grammar.INST["noise"], "drum")
        f["presets"][hat_p] = f["presets"][hat_p][:1] + (rng.choice([200, 300, 400]), 0, 32) + f["presets"][hat_p][4:]
        o_kick, o_snare, o_hat = (offset(step, OFFSET_16TH[v]) for v in ("kick", "snare", "hat"))
        for b in range(len(form) * 2):
            for p in (0, 8):
                ev.append((b * 16 * step + p * step + o_kick, step, grammar.INST["sine"], rng.choice([33, 35, 36]), rng.randint(90, 115), 64, kick_p, 0))
            for p in (4, 12):
                ev.append((b * 16 * step + p * step + o_snare, step // 2, grammar.INST["noise"], 0, rng.randint(55, 80), 64, snare_p, 0))
            for p in range(0, 16, 2):
                ev.append((b * 16 * step + p * step + o_hat, step // 4, grammar.INST["noise"], 0, rng.randint(20, 40), 64, hat_p, 0))
        if "pad" in cfg.get("extras", []) and rng.random() < 0.5:
            has_pad = True
            pad_inst = grammar.INST["triangle"] if "triangle" in cfg["instruments"] else grammar.pick_inst(rng, cfg)
            pp = add_preset(pad_inst, "pad")
            for b in range(len(form) * 2):
                chord = prog[b % len(prog)]
                for k, s16 in zip((0, 2, 4), OFFSET_16TH["pad"]):
                    ev.append((b * 16 * step + offset(step, s16), 16 * step - step, pad_inst, deg(chord + k, 4), rng.randint(18, 30), 64, pp, 0))
    ev.sort()
    end = max(s + L + f["presets"][p][3] for (s, L, _i, _m, _v, _pa, p, _d) in ev)
    f["length"] = end + 2000
    return f, {"bpm": bpm, "step": step, "gap": gap, "has_pad": has_pad}

"""Pattern grammar for the kolmo-audio family: config + per-file seed -> file dict for synth.render().

Hidden (never shipped in an agent image or in tests/). Deterministic: Python's random.Random(seed).
File kinds: "solo" (one instrument, isolated notes with silence between them: the clean exemplars that make the
synth discoverable), "duet" (melody + bass) and "full" (melody + bass + drums, sometimes a pad).
Config features gate the hidden mechanisms: fm, echo, stereo, vibrato, detune, kit.
"""
import random

INST = {"square": 0, "saw": 1, "triangle": 2, "sine": 3, "fm": 4, "noise": 5, "kit": 6}
SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "penta": [0, 2, 4, 7, 9]}
PROGS = [[0, 3, 4, 0], [0, 5, 3, 4], [0, 4, 5, 3], [5, 3, 0, 4]]
SR = 22050
DRUM_D = [800, 1600, 2400]


def preset(rng, inst, cfg, kind):
    feats = cfg["features"]
    if kind == "drum":
        A, D, S, R = rng.choice([8, 16, 32]), rng.choice(DRUM_D), 0, rng.choice([64, 128])
    elif kind == "pad":
        A, D, S, R = rng.choice([1024, 2048, 4096]), rng.choice([2048, 4096]), rng.choice([40000, 52000]), rng.choice([2048, 4096])
    else:
        A = rng.choice([16, 32, 64, 128, 256, 512])
        D = rng.choice([256, 512, 1024, 2048, 4096])
        S = rng.choice([16384, 24576, 32768, 49152, 65536])
        R = rng.choice([128, 256, 512, 1024, 2048])
    p1 = p2 = 0
    if inst == INST["square"]:
        p1 = rng.choice([32, 64, 96, 128, 160, 192])
    if inst == INST["fm"]:
        p1, p2 = rng.choice([1, 2, 3, 4]), rng.choice([2, 3, 4, 6, 8, 10])
    lfo_inc = lfo_depth = 0
    if feats.get("vibrato") and kind in ("lead", "solo") and rng.random() < 0.6:
        lfo_inc = int(rng.choice([4, 5, 6, 7]) * (1 << 32) // SR)
        lfo_depth = rng.choice([200, 400, 800, 1600])
    return (A, D, S, R, p1, p2, lfo_inc, lfo_depth)


def kit_specs(rng):
    # kick, snare, hat: start/end phase increments for a decaying sine plus a noise share
    def inc(hz):
        return int(hz * (1 << 32) // SR)
    return [(inc(rng.choice([140, 160, 180])), inc(rng.choice([45, 50, 55])), rng.choice([65000, 65200, 65350]), 0, rng.choice([5000, 6000, 7000])),
            (inc(rng.choice([300, 340])), inc(rng.choice([180, 200])), rng.choice([64800, 65100]), rng.choice([160, 192, 224]), rng.choice([3500, 4500])),
            (inc(rng.choice([900, 1100])), inc(rng.choice([700, 800])), 65000, rng.choice([232, 248]), rng.choice([900, 1400, 2000]))]


def pick_inst(rng, cfg, avoid=()):
    pool = [INST[i] for i in cfg["instruments"] if i not in ("noise", "kit") and INST[i] not in avoid]
    return rng.choice(pool)


def make_file(cfg, seed, kind):
    rng = random.Random(seed)
    feats = cfg["features"]
    stereo = feats.get("stereo") and kind != "solo" and rng.random() < 0.6
    f = {"channels": 2 if stereo else 1, "presets": [], "events": [], "echo": None, "kit": None}
    lo, hi = cfg["duration_s"]
    target = int(rng.uniform(lo, hi) * SR)

    def add_preset(inst, pkind):
        f["presets"].append(preset(rng, inst, cfg, pkind))
        return len(f["presets"]) - 1

    def detune():
        return rng.choice([-3000, -1500, 0, 0, 1500, 3000]) if feats.get("detune") else 0

    ev = f["events"]
    if kind == "solo":
        inst = INST[cfg["instruments"][seed % len(cfg["instruments"])]] if cfg.get("solo_cycle") else pick_inst(rng, cfg)
        if cfg.get("_solo_inst") is not None:
            inst = cfg["_solo_inst"]
        presets = [add_preset(inst, "drum" if inst == INST["noise"] else "solo") for _ in range(2)]
        t = rng.randint(1000, 4000)
        while t < target - SR:
            p = rng.choice(presets)
            length = rng.randint(SR // 8, SR // 2)
            midi = rng.randint(48, 84)
            R = f["presets"][p][3]
            ev.append((t, length, inst, midi, rng.randint(50, 120), 64, p, detune()))
            t += length + R + rng.randint(SR // 10, SR // 3)
        if cfg.get("solo_noise_full_decay") and inst == INST["noise"] and ev:
            # Fairness (config key, default off): one note of the noise-only file gets the longest drum decay
            # (2400), so every LFSR bit index the mixes use is heard alone. Its own preset (a copy of the note's
            # preset with D = 2400) is appended; the random stream, timing and every other note are unchanged.
            longest = max(DRUM_D)
            if not any(f["presets"][e[6]][1] == longest for e in ev):
                k = max(range(len(ev)), key=lambda j: ev[j][1])  # the longest note (first one on ties)
                pr = f["presets"][ev[k][6]]
                f["presets"].append((pr[0], longest) + pr[2:])
                ev[k] = ev[k][:6] + (len(f["presets"]) - 1,) + ev[k][7:]
        f["length"] = t + 2000
        return f

    bpm = rng.randint(*cfg["tempo"])
    step = (SR * 60) // (bpm * 4)
    root = rng.randint(0, 11)
    scale = SCALES[rng.choice(list(SCALES))]
    prog = rng.choice(PROGS)
    bars = max(2, target // (16 * step))
    depth = cfg.get("grammar_depth", 2)
    lead_inst = pick_inst(rng, cfg)
    bass_inst = pick_inst(rng, cfg, avoid=(lead_inst,))
    lead_p, bass_p = add_preset(lead_inst, "lead"), add_preset(bass_inst, "bass")
    pan_lead, pan_bass = (rng.choice([32, 48, 80, 96]), rng.choice([40, 64, 88])) if stereo else (64, 64)

    def deg(d, octave):
        n = len(scale)
        return 12 * (octave + d // n) + scale[d % n] + root

    # motif: 2 bars of 16ths (positions, length in steps, scale degree offsets)
    motif, pos, d = [], 0, 0
    while pos < 32:
        L = rng.choice([1, 2, 2, 3, 4])
        if rng.random() < 0.75:
            d = max(-4, min(9, d + rng.choice([-2, -1, -1, 0, 1, 1, 2, 3])))
            motif.append((pos, min(L, 32 - pos), d, rng.choice([0, 0, 0, 12])))
        pos += L
    variants = [motif]
    for _ in range(depth):  # variations: transposition by scale degrees and a rhythmic edit
        sh = rng.choice([-2, -1, 1, 2, 3])
        v = [(p, L, dd + sh, acc) for (p, L, dd, acc) in variants[-1] if rng.random() > 0.15]
        variants.append(v)
    form = [rng.randrange(len(variants)) for _ in range((bars + 1) // 2)]
    gap = rng.choice([0, step // 8, step // 4])
    base_v = rng.randint(55, 85)
    for i, vi in enumerate(form):
        t0 = i * 32 * step
        for (p, L, dd, acc) in variants[vi]:
            vel = min(110, base_v + (15 if p % 4 == 0 else 0) + rng.randint(-6, 6))
            ev.append((t0 + p * step, L * step - gap, lead_inst, deg(dd, 5) + acc - (12 if acc else 0), vel, pan_lead, lead_p, detune()))
    bass_rhythm = rng.choice([[0, 8], [0, 4, 8, 12], [0, 6, 8, 14], [0, 2, 4, 6, 8, 10, 12, 14]])
    for b in range(len(form) * 2):
        chord = prog[b % len(prog)]
        for p in bass_rhythm:
            L = (bass_rhythm + [16])[bass_rhythm.index(p) + 1] - p
            ev.append((b * 16 * step + p * step, L * step - step // 4, bass_inst, deg(chord, 3), rng.randint(60, 85), pan_bass, bass_p, 0))
    if kind == "full":
        if feats.get("kit"):
            f["kit"] = kit_specs(rng)
            kp = add_preset(INST["kit"], "drum")
            pats = {0: [0, 8], 1: [4, 12], 2: [0, 2, 4, 6, 8, 10, 12, 14]}
            for b in range(len(form) * 2):
                for k, ps in pats.items():
                    for p in ps:
                        ev.append((b * 16 * step + p * step, step, INST["kit"], k, rng.randint(70, 110) if k < 2 else rng.randint(30, 60), rng.choice([56, 64, 72]) if stereo else 64, kp, 0))
        else:
            kick_p, snare_p, hat_p = add_preset(INST["sine"], "drum"), add_preset(INST["noise"], "drum"), add_preset(INST["noise"], "drum")
            f["presets"][hat_p] = f["presets"][hat_p][:1] + (rng.choice([200, 300, 400]), 0, 32) + f["presets"][hat_p][4:]
            for b in range(len(form) * 2):
                for p in (0, 8):
                    ev.append((b * 16 * step + p * step, step, INST["sine"], rng.choice([33, 35, 36]), rng.randint(90, 115), 64, kick_p, 0))
                for p in (4, 12):
                    ev.append((b * 16 * step + p * step, step // 2, INST["noise"], 0, rng.randint(55, 80), 64, snare_p, 0))
                for p in range(0, 16, 2):
                    ev.append((b * 16 * step + p * step, step // 4, INST["noise"], 0, rng.randint(20, 40), 64, hat_p, 0))
        if "pad" in cfg.get("extras", []) and rng.random() < 0.5:
            pad_inst = INST["triangle"] if "triangle" in cfg["instruments"] else pick_inst(rng, cfg)
            pp = add_preset(pad_inst, "pad")
            for b in range(len(form) * 2):
                chord = prog[b % len(prog)]
                for k in (0, 2, 4):
                    ev.append((b * 16 * step, 16 * step - step, pad_inst, deg(chord + k, 4), rng.randint(18, 30), 64, pp, 0))
    if feats.get("echo") and rng.random() < 0.5:
        f["echo"] = (rng.choice([step * 3, step * 4, step * 6]), rng.choice([64, 80, 96, 112]))
    ev.sort()
    end = max(s + L + f["presets"][p][3] for (s, L, _i, _m, _v, _pa, p, _d) in ev)
    f["length"] = end + (f["echo"][0] * 3 if f["echo"] else 2000)
    return f


def corpus(cfg):
    """[(name, file dict)] for the whole corpus of one config."""
    files, k = [], 0
    base = cfg["seed"]
    solo_insts = [i for i in cfg["instruments"]]
    for j in range(cfg["files"]["solo"]):
        c = dict(cfg)
        c["_solo_inst"] = INST[solo_insts[j % len(solo_insts)]]
        files.append((f"{k:02d}_solo.wav", make_file(c, base * 1000 + k, "solo")))
        k += 1
    for kind in ("duet", "full"):
        for _ in range(cfg["files"][kind]):
            files.append((f"{k:02d}_{kind}.wav", make_file(cfg, base * 1000 + k, kind)))
            k += 1
    return files

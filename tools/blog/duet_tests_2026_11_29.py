"""29 Nov 2026: the Run C separated-versus-plain duet test,
recomputed from the verifiers. No model calls.

Data: the 6 Run C trials (blog-jobs/run-c/status.log), exact duets from each verifier/metrics.json, primary count =
from parameters (KVG9zyE's 13_duet.wav stored, c_trials.STORED) and raw count beside it. Halves from
blog/kolmo-audio-ctl2-v2/tests/halves.json (10 plain, 10 separated duets).

1. Stratified by trial (the readout fixed on 8 Nov): exact one-sided conditional test of
   Cochran-Mantel-Haenszel type. Per trial, the 2x2 table (half x exact) with fixed margins; the statistic is the
   total exact separated duets; its null distribution is the convolution of the per-trial hypergeometrics.
2. File as the unit (the earlier estimate): per duet file, exact count over the 6 trials; statistic = sum over
   separated files; exact permutation over all C(20, 10) = 184,756 assignments of the half labels to the 20 files;
   one-sided (pre-registered direction) and, for comparison with an earlier estimate of about 0.005, two-sided.
Run: uv run -q --no-project --python 3.12 --with numpy==2.2.6 python tools/blog/duet_tests_2026_11_29.py OUT.json
"""
import itertools
import json
import sys
from datetime import datetime, timezone
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from c_trials import halves, metrics, sonnet_trials, STORED  # noqa: E402


def cmh_exact(tables):
    """tables: [(sep_exact, sep_n, plain_exact, plain_n)] -> one-sided p = P(sum sep_exact >= observed)."""
    dist = {0: 1.0}
    for a, n1, b, n2 in tables:
        K, N = a + b, n1 + n2
        h = {x: comb(K, x) * comb(N - K, n1 - x) / comb(N, n1) for x in range(max(0, K - n2), min(K, n1) + 1)}
        nd = {}
        for s, p in dist.items():
            for x, q in h.items():
                nd[s + x] = nd.get(s + x, 0) + p * q
        dist = nd
    obs = sum(t[0] for t in tables)
    return obs, sum(p for s, p in dist.items() if s >= obs)


def file_permutation(per_file, sep):
    names = sorted(per_file)
    v = [per_file[n] for n in names]
    obs = sum(per_file[n] for n in sep)
    allv = sum(v)
    ge = ge2 = tot = 0
    for idx in itertools.combinations(range(len(v)), len(sep)):
        s = sum(v[i] for i in idx)
        tot += 1
        ge += s >= obs
        ge2 += abs(2 * s - allv) >= abs(2 * obs - allv)
    return obs, ge, tot, ge / tot, ge2 / tot


def main():
    H = halves("kolmo-audio-ctl2-v2")
    duets = sorted(n for n, v in H.items() if v["kind"] == "duet")
    sep = [n for n in duets if H[n]["half"] == "separated"]
    res = dict(generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
               script="tools/blog/duet_tests_2026_11_29.py", claims_checked={
                   "stratified_primary_p": "3.8e-5 (the readout fixed before launch)", "stratified_raw_p": "1.5e-5",
                   "file_unit_p": "about 0.005 (earlier estimate)"})
    runc = [t for t in sonnet_trials() if t["arm"] == "unaided"]
    for count in ("primary", "raw"):
        tables, per_file, per_trial = [], {n: 0 for n in duets}, []
        for t in runc:
            ex = {n for n, ok in metrics(t["dir"])["files_exact_by_name"].items() if ok}
            if count == "primary":
                ex -= STORED.get(t["trial"], set())
            a = sum(n in ex for n in sep)
            b = sum(n in ex for n in duets if n not in sep)
            tables.append((a, len(sep), b, len(duets) - len(sep)))
            per_trial.append(dict(trial=t["trial"], separated=a, plain=b))
            for n in duets:
                per_file[n] += n in ex
        obs, p = cmh_exact(tables)
        fobs, ge, tot, fp, fp2 = file_permutation(per_file, sep)
        res[count] = dict(per_trial=per_trial, per_file=per_file,
                          separated_total=obs, plain_total=sum(t[2] for t in tables),
                          stratified_exact_one_sided_p=p,
                          file_unit_permutation=dict(statistic=fobs, assignments_ge=ge, assignments=tot, p=fp,
                                                     p_two_sided=fp2))
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()

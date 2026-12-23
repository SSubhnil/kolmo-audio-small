"""Unit test of the OpenRouter inspector's model and provider pin (tools/blog/egress/gateway_inspect_orp.py, 21 Dec 2026).
Every PAID model passes with its pinned provider and no fallbacks, and is refused with any other provider, with fallbacks
allowed, or with no provider routing; a model not in PAID is refused; a second model in one trial is refused.
Usage: python3 tools/blog/test_gateway_inspect_orp.py [path/to/gateway_inspect_orp.py]. No network."""
import importlib.util
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "egress", "gateway_inspect_orp.py")
spec = importlib.util.spec_from_file_location("gateway_inspect_orp", path)
gi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gi)

fails = 0


def check(name, data, want):
    global fails
    gi._first_model = None
    ok, why = gi.model_pin(data)
    if ok != want:
        fails += 1
    print(f"{'PASS' if ok == want else 'FAIL'} {name}: allowed={ok} ({why})")


tags = sorted(set(gi.PAID.values()))
for model, tag in gi.PAID.items():
    check(f"{model} pinned to {tag}", {"model": model, "provider": {"order": [tag], "allow_fallbacks": False}}, True)
    for other in tags + ["openrouter"]:
        if other != tag:
            check(f"{model} on {other}", {"model": model, "provider": {"order": [other], "allow_fallbacks": False}}, False)
    check(f"{model} with fallbacks", {"model": model, "provider": {"order": [tag], "allow_fallbacks": True}}, False)
    check(f"{model} with two providers", {"model": model, "provider": {"order": [tag, tags[0] if tags[0] != tag else tags[-1]], "allow_fallbacks": False}}, False)
    check(f"{model} without routing", {"model": model}, False)
check("model not in PAID", {"model": "anthropic/claude-sonnet-5-5", "provider": {"order": ["anthropic"], "allow_fallbacks": False}}, False)

# A second PAID model in the same trial is refused even with its own correct pin.
models = list(gi.PAID)
gi._first_model = None
gi.model_pin({"model": models[0], "provider": {"order": [gi.PAID[models[0]]], "allow_fallbacks": False}})
ok, why = gi.model_pin({"model": models[1], "provider": {"order": [gi.PAID[models[1]]], "allow_fallbacks": False}})
fails += ok
print(f"{'FAIL' if ok else 'PASS'} second model in one trial: allowed={ok} ({why})")

print(f"{fails} failed")
sys.exit(1 if fails else 0)

"""Smoke-test one blind role on the golden IntRange(step=...) spec.

usage: uv run python scripts/role_smoke.py implementer anthropic/claude-opus-5-5
       uv run python scripts/role_smoke.py test_author openai/gpt-6.2-sol
"""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from tests.conftest import GOLDEN, make_golden_bundle  # noqa: E402
from triadforge.profile import load_profile  # noqa: E402
from triadforge.sandbox import Sandbox  # noqa: E402
from triadforge.stages.authoring import run_role  # noqa: E402

role, model = sys.argv[1], sys.argv[2]
profile = load_profile(ROOT / "profiles" / "click.yaml")
spec = make_golden_bundle(p2p=[]).spec
work = ROOT / ".work" / f"smoke-{role}"
start = time.time()
out = run_role(role, spec, profile, model, work)
print(f"trial={out.trial_dir} seconds={time.time() - start:.0f}")
print(f"source patch lines={len(out.patch.splitlines())} test files={list(out.test_files)}")
sandbox = Sandbox(profile, work / "sandbox")
golden_tests = {"tests/test_tf_intrange_step.py": (GOLDEN / "test_tf_intrange_step.py").read_text(encoding="utf-8")}
if role == "implementer":
    result = sandbox.run_tests(patch=out.patch or None, test_files=golden_tests)[0]
    print("golden feature tests on blind implementation:", {k: v for k, v in result.items() if "test_tf_" in k})
    print("regressions:", [k for k, v in result.items() if v in {"failed", "error"} and "test_tf_" not in k][:10])
else:
    reference = (GOLDEN / "solution.patch").read_text(encoding="utf-8")
    on_ref = sandbox.run_tests(patch=reference, test_files=out.test_files)[0]
    on_base = sandbox.run_tests(patch=None, test_files=out.test_files)[0]
    ids = sorted(k for k in on_ref if "test_tf_" in k)
    print("blind tests on reference:", {k: on_ref[k] for k in ids})
    print("blind tests on base:", {k: on_base.get(k) for k in ids})

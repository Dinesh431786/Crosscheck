from pathlib import Path

import pytest

from triadforge.models import FeatureCard, Requirement, SpecDoc, TaskBundle
from triadforge.profile import load_profile

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden"
GOLDEN_F2P = [
    "tests/test_tf_intrange_step.py::test_r1_accepts_values_on_step_from_min",
    "tests/test_tf_intrange_step.py::test_r2_rejects_off_step_value_with_message",
    "tests/test_tf_intrange_step.py::test_r2_base_is_zero_without_min",
    "tests/test_tf_intrange_step.py::test_r3_non_positive_step_rejected",
]


def make_golden_bundle(p2p: list[str], patch: str | None = None) -> TaskBundle:
    card = FeatureCard(
        card_id="golden", seed_id="golden", title="IntRange step", summary="Accept only values on a step grid.",
        category="param_type", modules=frozenset({"click.types"}), interacts_with=frozenset({"IntRange.clamp"}),
        size="S",
    )
    spec = SpecDoc(
        slug="intrange-step",
        title="Add a `step` constraint to `click.IntRange`",
        context="CLI authors want an integer option that only accepts values on a fixed grid, e.g. ports in steps of 10.",
        requirements=[
            Requirement("R1", "`click.IntRange` accepts a new keyword argument `step: int | None = None`. "
                        "With `step` set, a value that is a whole number of steps away from the base is accepted."),
            Requirement("R2", "The base is `min` when `min` is set, otherwise 0. An off-step value fails conversion "
                        "(a usage error, exit code 2 on the command line) with the message "
                        "`{value} is not a multiple of {step} from {base}.`"),
            Requirement("R3", "Constructing `IntRange` with `step` less than or equal to 0 raises `ValueError`."),
        ],
        interface="```python\nclick.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)\n```",
        examples="With `IntRange(min=1, max=20, step=3)`: `--n 7` is accepted; `--n 8` fails with "
                 "`8 is not a multiple of 3 from 1.` With `IntRange(step=5)`: 15 is accepted, 7 fails with "
                 "`7 is not a multiple of 5 from 0.`",
        out_of_scope="`FloatRange`, help-text changes, and `to_info_dict()` output.",
    )
    return TaskBundle(
        slug="intrange-step",
        card=card,
        spec=spec,
        solution_patch=patch if patch is not None else (GOLDEN / "solution.patch").read_text(encoding="utf-8"),
        test_files={"tests/test_tf_intrange_step.py": (GOLDEN / "test_tf_intrange_step.py").read_text(encoding="utf-8")},
        f2p=list(GOLDEN_F2P),
        p2p=list(p2p),
        metadata={"seed_issue": "golden-fixture (hand-written, not a shipped task)"},
    )


@pytest.fixture
def click_profile():
    return load_profile(ROOT / "profiles" / "click.yaml")

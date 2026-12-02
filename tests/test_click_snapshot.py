"""Guard: click task packages must render byte for byte as they did when the 5 click tasks shipped.

Changes made for other repositories (adapters, profile fields, templates) must not alter click's packages.
The snapshot in tests/fixtures/snapshots/click-intrange-step/ was rendered from the golden bundle at commit
16b9177; regenerate it only for a deliberate, reviewed change to click's packages.
"""

from pathlib import Path

from tests.conftest import make_golden_bundle
from crosscheck.package import write_task

SNAPSHOT = Path(__file__).parent / "fixtures" / "snapshots" / "click-intrange-step"


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_click_packages_render_unchanged(tmp_path, click_profile):
    rendered = write_task(make_golden_bundle(p2p=["tests/test_basic.py::p"]), click_profile, tmp_path)
    expected, actual = _files(SNAPSHOT), _files(rendered)
    assert sorted(actual) == sorted(expected)
    changed = [name for name in expected if actual[name] != expected[name]]
    assert changed == [], f"click package files changed: {changed}"

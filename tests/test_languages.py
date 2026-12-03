"""Language hooks for TypeScript repositories; the Python paths must not change (click guard)."""

from pathlib import Path

TS_SURFACE = """\
import { thing } from "./thing";
export function parse(input: string, opts?: Options): Result {
  return thing(input, opts);
}
export const string = (params?: string) => new ZodString(params);
export class ZodType {
  parse(data: unknown) { return data; }
}
export class ZodString extends ZodType {
  min(len: number) { if (len < 0) { throw new Error("{ not a brace"); } return this; }
  private secret() { return `}`; }
  static create() { return new ZodString(); }
  get isEmail() { return /}/.test("x"); }
}
export type Infer<T> = T;
export interface Options { strict: boolean }
const internal = 1;
function hidden() {}
"""


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8", newline="\n")


def test_ts_source_text_respects_exclude(tmp_path):
    from crosscheck.stages.spec import source_text

    _write(tmp_path, {"src/core/a.ts": "export const a = 1;\n", "src/core/b.ts": "export const b = 2;\n",
                      "src/tests/x.test.ts": "test('x', () => {});\n", "src/locales/en.ts": "export default {};\n"})
    text = source_text(tmp_path, ["src"], suffixes=(".ts",), exclude=["src/tests/*", "src/locales/*"])
    assert "file: src/core/a.ts" in text and "file: src/core/b.ts" in text
    assert "x.test.ts" not in text and "en.ts" not in text
    assert source_text(tmp_path, ["src"]) == ""  # the default stays Python-only


def test_ts_surface_finds_exports_and_methods(tmp_path):
    from crosscheck.stages.surface import build_surface_map

    _write(tmp_path, {"src/core/schemas.ts": TS_SURFACE, "src/tests/a.test.ts": "export function inTest() {}\n"})
    surface = build_surface_map(tmp_path, ["src"], suffixes=(".ts",), exclude=["src/tests/*"])
    for name in ("parse", "string", "ZodType", "ZodString", "ZodString.min", "ZodString.create",
                 "ZodString.isEmail", "ZodString.parse", "Infer", "Options"):
        assert surface.has_symbol(name), name
    for name in ("internal", "hidden", "ZodString.secret", "inTest", "thing"):
        assert not surface.has_symbol(name), name
    assert "def parse(input, opts)" in surface.to_prompt()


TS_PATCH = """\
diff --git a/src/core/thing.ts b/src/core/thing.ts
new file mode 100644
--- /dev/null
+++ b/src/core/thing.ts
@@ -0,0 +1,5 @@
+export function makeThing(input: string) {
+  // explain how the value is checked before anything else happens here
+  if (input.length === 0) throw new Error("the value must not be empty when making a thing for users");
+  return `thing made from ${input} with all the default options applied right now`;
+}
"""


def test_ts_leakage_ignores_strings_and_templates():
    from crosscheck.gates.leakage import max_shared_run

    prose = ("explain how the value is checked before anything else happens here. The value must not be empty "
             "when making a thing for users. Thing made from the input with all the default options applied right now")
    assert max_shared_run(prose, TS_PATCH, set()) <= 1
    code = "Do this: if (input.length === 0) throw new Error(...)"
    assert max_shared_run(code, TS_PATCH, set()) >= 7


TS_MUTATE = """\
export function check(a: number, b: string): boolean {
  const label = "a === b && c < d"; // a === b || true
  const t = `x < ${a} === y`;
  /* a < b */
  if (a === 1 && b !== "x") return true;
  return a < 10;
}
"""


def test_ts_text_mutants_swap_operators_not_strings():
    from crosscheck.gates.mutation import text_mutants

    original = TS_MUTATE.splitlines()
    mutants = text_mutants(TS_MUTATE, set(range(1, len(original) + 1)))
    changed = set()
    for operator, line_no, new_text, _ in mutants:
        lines = new_text.splitlines()
        assert len(lines) == len(original)  # never a line deletion
        diff = [i for i, (x, y) in enumerate(zip(original, lines), start=1) if x != y]
        assert diff == [line_no]
        changed.add((line_no, lines[line_no - 1]))
    assert changed == {
        (5, '  if (a !== 1 && b !== "x") return true;'),
        (5, '  if (a === 1 && b === "x") return true;'),
        (5, '  if (a === 1 || b !== "x") return true;'),
        (5, '  if (a === 2 && b !== "x") return true;'),
        (5, '  if (a === 1 && b !== "x") return false;'),
        (5, '  if (a === 1 && b !== "x") return undefined;'),
        (6, "  return a <= 10;"),
        (6, "  return a < 11;"),
        (6, "  return undefined;"),
    }
    assert text_mutants(TS_MUTATE, {2, 3, 4}) == []  # strings, template literals and comments are left alone


def test_ts_mechanical_mutants_use_text_mutants(tmp_path):
    from crosscheck.gates.mutation import mechanical_mutants

    patch = ("diff --git a/src/core/check.ts b/src/core/check.ts\nnew file mode 100644\n--- /dev/null\n"
             "+++ b/src/core/check.ts\n@@ -0,0 +1,7 @@\n" + "".join(f"+{line}\n" for line in TS_MUTATE.splitlines()))
    mutants = mechanical_mutants(tmp_path, patch)
    assert len(mutants) == 9 and {m.file for m in mutants} == {"src/core/check.ts"}


def test_ts_changed_functions_from_hunks(tmp_path):
    from crosscheck.diversity import changed_functions

    patch = """\
diff --git a/src/core/util.ts b/src/core/util.ts
--- a/src/core/util.ts
+++ b/src/core/util.ts
@@ -10,6 +10,7 @@ export function joinValues<T>(array: T[], separator = " | "): string {
   const a = 1;
+  const b = 2;
@@ -40,3 +41,4 @@ export class Thing {
+  x = 1;
diff --git a/src/core/fresh.ts b/src/core/fresh.ts
new file mode 100644
--- /dev/null
+++ b/src/core/fresh.ts
@@ -0,0 +1,2 @@
+export const a = 1;
+export const b = 2;
"""
    assert changed_functions(tmp_path, patch) == {"core.util.joinValues", "core.util.Thing", "core.fresh"}


def test_source_files_keep_ts_source_and_drop_tests():
    from crosscheck.gates.semantic import source_files

    files = {"src/a.py": "", "src/core/b.ts": "", "src/core/b.test.ts": "", "packages/x/tests/c.ts": "",
             "tests/test_a.py": "", "README.md": ""}
    assert sorted(source_files(files)) == ["src/a.py", "src/core/b.ts"]
    assert sorted(source_files(files, (".py",))) == ["src/a.py"]


def test_factory_reads_source_with_the_adapter_suffixes_and_excludes(tmp_path, monkeypatch, click_profile):
    from dataclasses import replace

    import crosscheck.factory as factory_mod

    _write(tmp_path / "repo", {"src/pkg/a.py": "def keep():\n    pass\n", "src/pkg/skip/b.py": "def dropped():\n    pass\n"})
    monkeypatch.setattr(factory_mod, "ensure_checkout", lambda profile, root: tmp_path / "repo")
    profile = replace(click_profile, src_roots=["src/pkg"], src_exclude=["src/pkg/skip/*"])
    factory = factory_mod.LiveFactory(profile, tmp_path / "work", tmp_path / "run", None, models={},
                                      seeds_path=tmp_path / "seeds.json", ship_dir=tmp_path / "tasks", repo_slug="x/y")
    assert factory.surface.has_symbol("keep") and not factory.surface.has_symbol("dropped")
    assert "def keep" in factory.src_text and "dropped" not in factory.src_text


def test_card_categories_come_from_the_profile():
    from crosscheck.llm.client import LLMResponse
    from crosscheck.models import CATEGORIES, Seed
    from crosscheck.stages.planner import make_card
    from crosscheck.stages.surface import SurfaceMap

    calls = []

    class LLM:
        def complete(self, **kwargs):
            calls.append(kwargs)
            data = {"title": "t", "summary": "s", "category": kwargs["schema"]["properties"]["category"]["enum"][0],
                    "modules": ["m"], "interacts_with": [], "size": "S"}
            return LLMResponse("{}", data, 1, 1, 0.0, False)

    seed = Seed("issue-1", "issue", "title", "body")
    make_card(seed, SurfaceMap(), LLM(), repo="pallets/click", tag="8.5.1")
    assert calls[0]["schema"]["properties"]["category"]["enum"] == list(CATEGORIES)
    zod = ["schema_type", "validation_rule"]
    card = make_card(seed, SurfaceMap(), LLM(), repo="colinhacks/zod", tag="v4.5.4", categories=zod)
    assert calls[1]["schema"]["properties"]["category"]["enum"] == zod and "schema_type, validation_rule" in calls[1]["system"]
    assert card.category == "schema_type"


def test_factory_states_the_graded_paths_in_every_spec(tmp_path, monkeypatch, click_profile):
    from dataclasses import replace

    import crosscheck.factory as factory_mod
    from tests.conftest import make_golden_bundle

    spec = make_golden_bundle(p2p=[]).spec
    monkeypatch.setattr(factory_mod, "ensure_checkout", lambda profile, root: tmp_path)
    monkeypatch.setattr(factory_mod, "write_spec", lambda *a, **k: spec)
    monkeypatch.setattr(factory_mod, "revise_spec", lambda s, ruling, llm, **k: replace(s, title="revised"))
    kwargs = dict(models={}, seeds_path=tmp_path / "s.json", ship_dir=tmp_path / "t", repo_slug="x/y")
    click = factory_mod.LiveFactory(click_profile, tmp_path / "w1", tmp_path / "r1", None, **kwargs)
    monkeypatch.setattr(factory_mod.LiveFactory, "src_text", "")
    assert click.spec(None, None).grading == ""
    zod = factory_mod.LiveFactory(replace(click_profile, graded_paths=["packages/zod/src"]), tmp_path / "w2",
                                  tmp_path / "r2", None, **kwargs)
    note = zod.spec(None, None).grading
    assert "`packages/zod/src`" in note and "not graded" in note
    assert zod.revise(spec, {"verdict": "spec_ambiguous"}).grading == note  # a rewritten spec keeps the note


def test_seed_proposals_spread_over_the_profile_categories():
    from pathlib import Path

    from crosscheck.llm.client import LLMResponse
    from crosscheck.stages.seeds import propose_seeds

    calls = []

    class LLM:
        def complete(self, **kwargs):
            calls.append(kwargs)
            return LLMResponse("{}", {"ideas": [{"title": "t", "body": "b"}]}, 1, 1, 0.0, False)

    class Surface:
        def to_prompt(self):
            return "class IntRange(_NumberRangeBase)"

    propose_seeds(LLM(), Surface(), 6, repo="pallets/click", tag="8.5.1")
    snapshot = Path(__file__).parent / "fixtures" / "snapshots" / "prompts" / "click-seed_propose.md"
    assert calls[0]["system"] == snapshot.read_bytes().decode("utf-8")  # click's prompt is unchanged
    propose_seeds(LLM(), Surface(), 6, repo="colinhacks/zod", tag="v4.5.4", categories=["schema_type", "transform"])
    assert "schema type, transform" in calls[1]["system"] and "help/usage output" not in calls[1]["system"]


TS_INTERFACES = """\
export interface _ZodType<T = unknown> {
  parse(data: unknown): T;
  readonly description?: string;
}
export interface _ZodString<T extends core.$ZodStringInternals<unknown> = core.$ZodStringInternals<unknown>>
  extends _ZodType<T> {
  trim(): this;
  min<N extends number>(minLength: N, params?: string): this;
  _private(): void;
}
export interface ZodString extends _ZodString<core.$ZodStringInternals<string>> {}
export const ZodString: core.$constructor<ZodString> = core.$constructor("ZodString", (inst, def) => {});
export class Builder<T>
  extends Base<T>
  implements Thing {
  build(): T { return this.x; }
}
export function after() {}
"""


def test_ts_surface_reads_interface_members_and_extends(tmp_path):
    from crosscheck.stages.surface import build_surface_map

    _write(tmp_path, {"src/core/schemas.ts": TS_INTERFACES})
    s = build_surface_map(tmp_path, ["src"], suffixes=(".ts",))
    for name in ("ZodString.trim", "ZodString.min", "ZodString.parse", "ZodString.description", "_ZodType.parse",
                 "Builder.build", "after"):
        assert s.has_symbol(name), name
    for name in ("ZodString._private", "ZodString.after", "Builder.parse"):
        assert not s.has_symbol(name), name
    assert "interface _ZodString(_ZodType)" in s.to_prompt() and "class Builder(Base)" in s.to_prompt()

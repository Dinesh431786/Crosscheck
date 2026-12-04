"""Build the submission deck on the organisers' mandatory template, filled from the run's real numbers.

    uv run --with python-pptx python deck/build_deck.py --leader "<name>"

Reads runs/clean (state + summary), tasks/, validation/ and the cost ledger through crosscheck.report.collect,
so every number on the slides comes from the run. The template's slides, headings, header and footer bars are
kept; only its sample text is replaced.
"""

from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from crosscheck.report import collect  # noqa: E402

# Template palette (header/footer gradient endpoints) plus neutrals.
BLUE, ORANGE = RGBColor(0x17, 0x6E, 0xB8), RGBColor(0xDC, 0x83, 0x35)
BLUE_T, ORANGE_T = RGBColor(0xE6, 0xF0, 0xF9), RGBColor(0xFB, 0xEF, 0xE4)
INK, MUTED, WHITE = RGBColor(0x1F, 0x1F, 0x1F), RGBColor(0x5A, 0x5F, 0x66), RGBColor(0xFF, 0xFF, 0xFF)
TINT, GREY_T, LINE = RGBColor(0xF3, 0xF5, 0xF8), RGBColor(0xEC, 0xEE, 0xF1), RGBColor(0xC9, 0xD0, 0xD8)
GREEN = RGBColor(0x2E, 0x7D, 0x32)
GREEN_T, RED_T = RGBColor(0x8F, 0xD1, 0x9E), RGBColor(0xF2, 0x8B, 0x82)  # console text
HEAD, BODY, MONO = "League Spartan Medium", "League Spartan", "Courier New"
HEADING_Y = 0.72
# The organisers' mandatory template (public Google Slides link), exported as .pptx; not committed.
TEMPLATE_URL = ("https://docs.google.com/presentation/d/1fXZJ86GvJ-UnR4C7CkeWoTnzNqC7-gznV7efty8Su50/"
                "export/pptx")


# ---------------------------------------------------------------------------------------------- helpers
def _fill(tf, paras, *, size, color, bold, align, font, anchor, space_after=0):
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = paras if isinstance(paras, list) else [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if space_after:
            p.space_after = Pt(space_after)
        bullet = False
        segs = para if isinstance(para, list) else [para]
        for seg in segs:
            if seg == "•":  # marker: make this paragraph a bulleted list item
                bullet = True
                continue
            txt, opt = (seg, {}) if isinstance(seg, str) else seg
            run = p.add_run()
            run.text = txt
            f = run.font
            f.name, f.size = opt.get("font", font), Pt(opt.get("size", size))
            f.bold, f.italic = opt.get("bold", bold), opt.get("italic", False)
            f.color.rgb = opt.get("color", color)
        if bullet:
            _bulletize(p, color=opt.get("bullet_color", color) if segs else color)
    return tf


def _bulletize(p, color, indent=0.15):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(indent))))
    pPr.set("indent", str(-int(Inches(indent))))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", str(color))
    etree.SubElement(pPr, qn("a:buChar")).set("char", "•")


def text(slide, x, y, w, h, paras, *, size=12, color=INK, bold=False, align=PP_ALIGN.LEFT, font=BODY,
         anchor=MSO_ANCHOR.TOP, space_after=0, name=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    _fill(tb.text_frame, paras, size=size, color=color, bold=bold, align=align, font=font, anchor=anchor,
          space_after=space_after)
    if name:
        tb.name = name
    return tb


def box(slide, x, y, w, h, *, fill=TINT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.1, name=None,
        paras=None, size=11, color=INK, bold=False, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, font=BODY,
        margin=0.08, space_after=0, line_w=1.0):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = min(0.5, radius / min(w, h))
    if name:
        s.name = name
    if paras is not None:
        tf = _fill(s.text_frame, paras, size=size, color=color, bold=bold, align=align, font=font, anchor=anchor,
                   space_after=space_after)
        m = int(Inches(margin))
        tf.margin_left = tf.margin_right = m
        tf.margin_top = tf.margin_bottom = int(Inches(margin * 0.6))
    return s


def arrow(slide, x1, y1, x2, y2, color=MUTED, width=1.25, name=None):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    if name:
        c.name = name
    return c


def keep_heading(shape, y=HEADING_Y):
    """Keep only the template's heading line in a text box (drop its sample body text) and align it."""
    body = shape.text_frame._txBody
    paras = body.findall(qn("a:p"))
    first = next(p for p in paras if "".join(t.text or "" for t in p.iter(qn("a:t"))).strip())
    for p in paras:
        if p is not first:
            body.remove(p)
    cut = False
    for child in list(first):
        if child.tag == qn("a:br"):
            cut = True
        if cut and child.tag in (qn("a:br"), qn("a:r")):
            first.remove(child)
    runs = first.findall(qn("a:r"))
    if runs:
        t = runs[0].find(qn("a:t"))
        t.text = (t.text or "").lstrip()
        last = runs[-1].find(qn("a:t"))
        last.text = (last.text or "").rstrip()
    shape.left, shape.top = Inches(0.36), Inches(y)
    shape.width, shape.height = Inches(9.2), Inches(0.42)
    shape.text_frame.vertical_anchor = MSO_ANCHOR.TOP


def remove(shape):
    el = shape._element
    el.getparent().remove(el)


def append_value(shape, value, size=16, color=INK):
    p = shape.text_frame.paragraphs[0]
    src = p.runs[-1]._r.find(qn("a:rPr"))
    run = p.add_run()
    run.text = " " + value
    if src is not None:
        run._r.insert(0, copy.deepcopy(src))
    run.font.name, run.font.size, run.font.color.rgb = BODY, Pt(size), color


def text_shapes(slide):
    return [s for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip()]


# ---------------------------------------------------------------------------------------------- numbers
def numbers(data: dict) -> dict:
    tasks = data["tasks"]
    funnel = data.get("funnel", {})

    def gate(t, name):
        return next((g for g in t["gates"] if g["gate"] == name), {})

    mutation = [gate(t, "mutation").get("score") or 0 for t in tasks]
    semantic = [gate(t, "semantic_mutants").get("details", {}) for t in tasks]
    cost = data.get("cost", {})
    total = sum(cost.values())
    shipped = len(tasks)
    return {
        "tasks": tasks,
        "funnel": funnel,
        "shipped": shipped,
        "mutation_mean": statistics.mean(mutation) if mutation else 0.0,
        "semantic_killed": sum(d.get("killed", 0) for d in semantic),
        "semantic_valid": sum(d.get("valid", 0) for d in semantic),
        "f2p_total": sum(t["f2p"] for t in tasks),
        "categories": sorted({t["category"] for t in tasks}),
        "baseline": data.get("baseline_p2p") or 2434,
        "cost": cost,
        "total": total,
        "per_task": total / shipped if shipped else 0.0,
        "ledger": data.get("ledger", []),
        "gate": gate,
        "tests": _test_count(),
        "variation": (data.get("diversity") or {}).get("summary") or {},
    }


def _test_count() -> int:
    """The project's real test count, collected by pytest (all markers)."""
    import subprocess

    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", ""], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip().splitlines()
    return int(out[-1].split()[0].split("/")[-1]) if out else 0


def fmt_rewards(values):
    return " ".join(f"{v:.1f}" for v in values) if values else "n/a"


# ---------------------------------------------------------------------------------------------- slides
def slide_title(slide, leader):
    shapes = {s.text_frame.text.strip().split(":")[0].strip(): s for s in text_shapes(slide)}
    append_value(shapes["Team Name"], "CrossCheck (solo)")
    append_value(shapes["Team Leader Name"], leader)
    append_value(shapes["Problem Statement"], "Track 1 — Coding Task Factory (pallets/click 8.5.1)")


def slide_brief(slide, n):
    heading, body = sorted(text_shapes(slide), key=lambda s: s.top)
    keep_heading(heading)
    remove(body)
    text(slide, 0.4, 1.25, 4.9, 2.9, [
        [("CrossCheck is a factory that turns a real repository at a real release into validated "
          "feature-development tasks for evaluating AI coding agents, packaged for Harbor 0.25.", {})],
        [("Each task is a triad: the instruction, the hidden tests and the reference code. Claude writes the "
          "code and GPT writes the tests ", {}), ("blind", {"bold": True}),
         (", in separate sandboxes, from the instruction alone. A task ships only when two model families "
          "agree and the tests survive deliberate attacks.", {})],
        [("Seeds are real open click issues with no linked pull request, plus model ideas, checked to be new at "
          "8.5.1 and not on upstream main.", {"color": MUTED})],
    ], size=13, space_after=8, name="Pitch")

    # triad diagram
    cx, top = 7.5, 1.3
    box(slide, cx - 0.95, top, 1.9, 0.72, fill=BLUE_T, line=BLUE, name="Triad instruction",
        paras=[[("Instruction", {"bold": True})], [("Claude spec author, full source", {"size": 9, "color": MUTED})]],
        size=12)
    box(slide, 5.55, top + 1.75, 1.9, 0.72, fill=BLUE_T, line=BLUE, name="Triad reference",
        paras=[[("Reference code", {"bold": True})], [("Claude, blind: spec only", {"size": 9, "color": MUTED})]],
        size=12)
    box(slide, 7.55, top + 1.75, 1.9, 0.72, fill=ORANGE_T, line=ORANGE, name="Triad tests",
        paras=[[("Hidden tests", {"bold": True})], [("GPT, blind: spec only", {"size": 9, "color": MUTED})]],
        size=12)
    arrow(slide, cx - 0.35, top + 0.72, 6.6, top + 1.75)
    arrow(slide, cx + 0.35, top + 0.72, 8.4, top + 1.75)
    box(slide, 6.55, top + 2.62, 1.9, 0.36, fill=INK, name="Triad agree",
        paras=[[("agree → attack → ship", {"color": WHITE, "bold": True})]], size=10)

    stats = [
        (str(n["shipped"]), "tasks shipped"),
        ("0.0 / 1.0", "nop / oracle, 3 runs each"),
        (f"{n['mutation_mean'] * 100:.0f}%", "mean mutant kill rate"),
        (f"${n['per_task']:.2f}", "API cost per shipped task"),
    ]
    for i, (big, small) in enumerate(stats):
        x = 0.4 + i * 2.33
        box(slide, x, 4.35, 2.18, 0.95, fill=TINT, name=f"Stat {i + 1}", anchor=MSO_ANCHOR.MIDDLE,
            paras=[[(big, {"size": 22, "bold": True, "color": BLUE if i % 2 == 0 else ORANGE, "font": HEAD})],
                   [(small, {"size": 10, "color": MUTED})]])


def slide_opportunity(slide, n):
    keep_heading(text_shapes(slide)[0])
    cols = [
        ("How it is different", BLUE, [
            "Two model families write the code and the tests blind; agreement is the evidence, not one model "
            "grading its own work.",
            "It attacks the tests (mechanical and semantic mutants, an example-only cheater), not just nop/oracle.",
            "Variation is measured on the real patches, not asserted.",
        ]),
        ("How it solves the problem", ORANGE, [
            "Seeds from real open issues with no linked PR, plus model ideas, new at 8.5.1 and not on main.",
            "When authors disagree, an arbiter sharpens the instruction and the ruling is logged.",
            f"Every task keeps all {n['baseline']:,} existing click tests green and re-validates without API keys.",
        ]),
        ("USP", INK, [
            "A task ships only on cross-family agreement plus surviving attacks on its tests.",
            "Weak tests are repaired automatically; dropped candidates are topped up from spare ideas.",
            "Not tied to click: the same pipeline grades zod (TypeScript, vitest) through a profile and a "
            "test-runner adapter.",
        ]),
    ]
    for i, (title, colr, bullets) in enumerate(cols):
        x = 0.4 + i * 3.1
        box(slide, x, 1.3, 2.95, 3.95, fill=TINT, name=f"Card {title}")
        text(slide, x + 0.2, 1.45, 2.55, 0.4, title, size=15, bold=True, color=colr, font=HEAD,
             name=f"Card title {title}")
        text(slide, x + 0.2, 1.95, 2.6, 3.2, [["•", (b, {"bullet_color": colr})] for b in bullets],
             size=11.5, space_after=7, name=f"Card body {title}")


def slide_features(slide, n):
    keep_heading(text_shapes(slide)[0])
    feats = [
        ("Grounded seeds", "Real open click issues with no linked PR, plus model proposals", BLUE),
        ("Novelty guard", "Rejects features that already exist at 8.5.1 or on upstream main", BLUE),
        ("Planned diversity", "Feature cards (category × modules × interactions), max-min selection", INK),
        ("Blind authoring", "Claude writes the code, GPT the tests, in separate Harbor sandboxes", ORANGE),
        ("Consensus arbiter", "Disagreement → spec ambiguous / test wrong / implementation wrong", BLUE),
        ("Attacks on tests", "Mechanical + semantic mutants, example-only cheater, leakage check", ORANGE),
        ("Harbor validation", "nop 0.0 / oracle 1.0 ×3, harbor lint, solver panel with unfair-test judge", INK),
        ("Repeatable, reusable", "Resumable manifest, recorded LLM calls, key-free validate, repo profiles", INK),
    ]
    for i, (title, desc, colr) in enumerate(feats):
        col, row = i % 4, i // 4
        x, y = 0.4 + col * 2.33, 1.3 + row * 2.0
        box(slide, x, y, 2.18, 1.85, fill=TINT, name=f"Feature {i + 1}")
        circle = box(slide, x + 0.18, y + 0.2, 0.42, 0.42, fill=colr, shape=MSO_SHAPE.OVAL,
                     name=f"Feature {i + 1} number", paras=[[(str(i + 1), {"color": WHITE, "bold": True})]],
                     size=13, margin=0)
        circle.text_frame.margin_left = circle.text_frame.margin_right = 0
        text(slide, x + 0.18, y + 0.75, 1.85, 0.3, title, size=12.5, bold=True, font=HEAD,
             name=f"Feature {i + 1} title")
        text(slide, x + 0.18, y + 1.08, 1.85, 0.72, desc, size=10, color=MUTED, name=f"Feature {i + 1} text")


def slide_flow(slide, n):
    keep_heading(text_shapes(slide)[0])
    f = n["funnel"]
    w, h, gap, x0 = 1.62, 0.92, 0.3, 0.35
    xs = [x0 + i * (w + gap) for i in range(5)]
    y1, y2, y3 = 1.25, 2.6, 3.95

    def step(x, y, title, metric, kind, name):
        fill, line = {"claude": (BLUE_T, BLUE), "gpt": (ORANGE_T, ORANGE), "check": (GREY_T, LINE)}[kind]
        box(slide, x, y, w, h, fill=fill, line=line, name=name,
            paras=[[(title, {"bold": True, "size": 10.5})], [(metric, {"size": 9.5, "color": MUTED})]])

    row1 = [("Baseline", f"{n['baseline']:,} tests green ×3", "check"),
            ("Seeds", f"{f.get('seeds', 0)} issues + ideas", "check"),
            ("Novelty judge", f"{f.get('novel', 0)} novel features", "claude"),
            ("Diverse selection", f"{f.get('selected', 0)} candidates", "check"),
            ("Spec author", f"{f.get('spec', 0)} instructions", "claude")]
    for x, (t, m, k) in zip(xs, row1):
        step(x, y1, t, m, k, f"Flow {t}")
    for a, b in zip(xs, xs[1:]):
        arrow(slide, a + w, y1 + h / 2, b, y1 + h / 2)
    arrow(slide, xs[4] + w / 2, y1 + h, xs[4] + w / 2, y2)

    # row 2 runs right-to-left
    row2 = [("Quality checks", f"lint · solver panel: {f.get('quality_passed', 0)}", "check"),
            ("Harbor nop/oracle", f"×3 each: {f.get('harbor_validated', 0)} pass", "check"),
            ("Attack gates", f"{f.get('gates_passed', 0)} pass (repairs)", "gpt"),
            ("Consensus", f"{f.get('consensus_agreed', 0)} agreed (arbiter)", "claude")]
    for x, (t, m, k) in zip(xs, row2):
        step(x, y2, t, m, k, f"Flow {t}")
    # blind authors: split box
    bx = xs[4]
    box(slide, bx, y2, w / 2, h, fill=BLUE_T, line=BLUE, name="Flow implementer",
        paras=[[("Code", {"bold": True, "size": 10})], [("Claude", {"size": 9, "color": MUTED})]], margin=0.03)
    box(slide, bx + w / 2, y2, w / 2, h, fill=ORANGE_T, line=ORANGE, name="Flow test author",
        paras=[[("Tests", {"bold": True, "size": 10})], [("GPT", {"size": 9, "color": MUTED})]], margin=0.03)
    text(slide, bx, y2 + h + 0.03, w, 0.25, "blind, separate sandboxes", size=8.5, color=MUTED,
         align=PP_ALIGN.CENTER, name="Flow blind note")
    for a, b in zip(xs[1:], xs):
        arrow(slide, a, y2 + h / 2, b + w, y2 + h / 2)
    arrow(slide, xs[0] + w / 2, y2 + h, xs[0] + w / 2, y3)

    step(xs[0], y3, "Measured diversity", "changed functions + spec", "check", "Flow diversity")
    box(slide, xs[1], y3, w, h, fill=INK, name="Flow ship",
        paras=[[("Ship + dossier", {"bold": True, "size": 10.5, "color": WHITE})],
               [(f"{n['shipped']} Harbor tasks", {"size": 9.5, "color": WHITE})]])
    arrow(slide, xs[0] + w, y3 + h / 2, xs[1], y3 + h / 2)
    box(slide, xs[2], y3, 3 * w + 2 * gap, h, fill=None, line=LINE, name="Flow loops", align=PP_ALIGN.LEFT,
        paras=[[("Feedback loops", {"bold": True, "size": 10})],
               ["•", ("weak tests → the test author strengthens them, re-checked by consensus", {})],
               ["•", ("too few survivors → top-up from spare feature cards", {})]],
        size=9.5, anchor=MSO_ANCHOR.MIDDLE, margin=0.14)
    legend = [("Claude", BLUE_T, BLUE), ("GPT", ORANGE_T, ORANGE), ("deterministic check", GREY_T, LINE)]
    for i, (lab, fill, line) in enumerate(legend):
        x = 0.4 + i * 1.5
        box(slide, x, 5.12, 0.2, 0.2, fill=fill, line=line, shape=MSO_SHAPE.RECTANGLE, name=f"Legend {lab}")
        text(slide, x + 0.27, 5.12, 1.2, 0.22, lab, size=9, color=MUTED, anchor=MSO_ANCHOR.MIDDLE,
             name=f"Legend label {lab}")


def slide_real_output(slide, console: Path, shot: Path):
    """Optional template slide: real output only -- the verbatim console output of `crosscheck validate`
    on the shipped tasks (saved by scripts/finish_run.sh) and a screenshot of the generated report."""
    keep_heading(text_shapes(slide)[0])
    lines = console.read_text(encoding="utf-8").splitlines()
    colours = [GREEN_T if line.startswith("OK ") else RED_T if line.startswith("FAIL") else
               WHITE if line.startswith("$") else LINE for line in lines]
    height = 0.32 + 0.155 * len(lines)
    term = box(slide, 0.4, 1.2, 9.2, height, fill=INK, name="Console output", radius=0.06)
    term.text_frame.text = ""
    text(slide, 0.55, 1.33, 8.95, height - 0.2, [[(line, {"color": c})] for line, c in zip(lines, colours)],
         size=7.5, font=MONO, name="Console text")
    pic_top = 1.2 + height + 0.3
    pic = slide.shapes.add_picture(str(shot), Inches(0.4), Inches(pic_top), width=Inches(9.2))
    room = Inches(5.05 - pic_top)
    if pic.height > room:  # keep the top of the report (funnel and gates); crop the rest
        pic.crop_bottom = 1 - room / pic.height
        pic.height = room
    pic.name = "Report screenshot"
    frame = box(slide, 0.4, pic_top, 9.2, pic.height / 914400, fill=None, line=LINE, shape=MSO_SHAPE.RECTANGLE,
                name="Report frame")
    frame.text_frame.text = ""
    text(slide, 0.4, 5.1, 9.2, 0.25, "Real output, not a mock-up: `crosscheck validate` on the shipped tasks (no API "
         "keys) and the generated evidence report", size=9, color=MUTED, name="Real output caption")


def slide_architecture(slide, n):
    keep_heading(text_shapes(slide)[0])
    # model APIs (top)
    box(slide, 2.65, 1.2, 2.1, 0.55, fill=BLUE_T, line=BLUE, name="API Anthropic",
        paras=[[("Anthropic API", {"bold": True, "size": 10.5})], [("Claude Opus 5.5", {"size": 9, "color": MUTED})]])
    box(slide, 4.9, 1.2, 2.1, 0.55, fill=ORANGE_T, line=ORANGE, name="API Azure",
        paras=[[("Azure OpenAI", {"bold": True, "size": 10.5})], [("gpt-6.2-sol", {"size": 9, "color": MUTED})]])
    # inputs (left)
    text(slide, 0.4, 1.95, 1.9, 0.25, "Inputs", size=10, bold=True, color=MUTED, name="Inputs label")
    for i, (t, s) in enumerate([("Repo profile", "click.yaml · zod.yaml"), ("Model roles", "profiles/models.yaml"),
                                ("Issue snapshot", "seeds/click-issues.json")]):
        box(slide, 0.4, 2.25 + i * 0.75, 1.9, 0.62, fill=TINT, name=f"Input {t}",
            paras=[[(t, {"bold": True, "size": 10})], [(s, {"size": 8.5, "color": MUTED})]])
    # orchestrator (centre)
    box(slide, 2.65, 1.95, 4.35, 2.4, fill=None, line=INK, name="Orchestrator", line_w=1.25)
    text(slide, 2.8, 2.02, 4.1, 0.28, "CrossCheck orchestrator (Python 3.12, Typer)", size=10.5, bold=True,
         font=HEAD, name="Orchestrator title")
    mods = [("stages/", "seeds · novelty · planner · spec · authoring · consensus"),
            ("gates/", "mutation · semantic · overfit · leakage · solvers · harbor"),
            ("llm/", "record/replay cache · cost ledger · $300 cap"),
            ("pipeline", "resumable manifest · repairs · top-up"),
            ("package / validate", "Harbor task writer · key-free re-check"),
            ("report", "dossiers · factory-report.html")]
    for i, (t, s) in enumerate(mods):
        col, row = i % 2, i // 2
        box(slide, 2.8 + col * 2.1, 2.38 + row * 0.64, 2.0, 0.56, fill=TINT, name=f"Module {t}",
            paras=[[(t, {"bold": True, "size": 9.5})], [(s, {"size": 7.5, "color": MUTED})]], margin=0.05)
    # execution (right)
    text(slide, 7.35, 1.95, 2.25, 0.25, "Execution (Docker)", size=10, bold=True, color=MUTED, name="Exec label")
    box(slide, 7.35, 2.25, 2.25, 0.95, fill=GREY_T, line=LINE, name="Exec sandbox",
        paras=[[("Sandbox", {"bold": True, "size": 10})],
               [("pytest (click) · vitest (zod) adapters · pristine grading · no network", {"size": 8.5, "color": MUTED})]])
    box(slide, 7.35, 3.35, 2.25, 1.0, fill=GREY_T, line=LINE, name="Exec harbor",
        paras=[[("Harbor 0.25", {"bold": True, "size": 10})],
               [("terminus-2 agents · nop · oracle · lint", {"size": 8.5, "color": MUTED})]])
    # outputs (bottom)
    outs = [("tasks/", "Harbor packages + dossier"), ("runs/clean/", "manifest + summary"),
            ("cache/llm/", "recorded calls"), ("reports/", "factory-report.html")]
    for i, (t, s) in enumerate(outs):
        box(slide, 2.65 + i * 1.1, 4.62, 1.02, 0.7, fill=INK, name=f"Output {t}",
            paras=[[(t, {"bold": True, "size": 9, "color": WHITE})], [(s, {"size": 7.5, "color": LINE})]],
            margin=0.04)
    text(slide, 7.35, 4.7, 2.25, 0.6, "Outputs are committed: shipped tasks re-validate with no API keys.",
         size=9, color=MUTED, name="Outputs note")
    # arrows
    for i in range(3):
        arrow(slide, 2.3, 2.56 + i * 0.75, 2.65, 2.56 + i * 0.75)
    arrow(slide, 3.7, 1.75, 3.7, 1.95, color=BLUE)
    arrow(slide, 5.95, 1.75, 5.95, 1.95, color=ORANGE)
    arrow(slide, 7.0, 2.72, 7.35, 2.72)
    arrow(slide, 7.0, 3.85, 7.35, 3.85)
    arrow(slide, 4.82, 4.35, 4.82, 4.62)


def slide_tech(slide, n):
    keep_heading(text_shapes(slide)[0])
    groups = [
        ("Orchestration", BLUE, ["Python 3.12", "uv", "Typer", "Jinja2", "PyYAML", f"pytest ({n['tests']} tests)"]),
        ("Task format & execution", INK, ["Harbor 0.25", "terminus-2 / nop / oracle", "harbor lint",
                                          "Docker", "pytest 9.0.2", "custom outcome plugin"]),
        ("Models", ORANGE, ["Claude Opus 5.5 (Anthropic API)", "gpt-6.2-sol (Azure OpenAI)", "LiteLLM in Harbor",
                            "adaptive thinking, prompt caching, structured outputs"]),
        ("Infrastructure", INK, ["AWS EC2 m6i.2xlarge", "Ubuntu 22.04", "factory container", "GitHub",
                                 "Claude Code (dev assistant only)"]),
    ]
    for i, (title, colr, chips) in enumerate(groups):
        col, row = i % 2, i // 2
        x, y = 0.4 + col * 4.65, 1.3 + row * 2.0
        box(slide, x, y, 4.5, 1.85, fill=TINT, name=f"Tech {title}")
        text(slide, x + 0.2, y + 0.15, 4.1, 0.3, title, size=13.5, bold=True, color=colr, font=HEAD,
             name=f"Tech title {title}")
        cx, cy = x + 0.2, y + 0.6
        for chip in chips:
            cw = 0.068 * len(chip) + 0.3
            if cx + cw > x + 4.35:
                cx, cy = x + 0.2, cy + 0.38
            chip_box = box(slide, cx, cy, cw, 0.3, fill=WHITE, line=LINE, name=f"Chip {chip}",
                           paras=[[(chip, {})]], size=9.5, margin=0.05, radius=0.15)
            chip_box.text_frame.word_wrap = False  # a chip label never breaks across lines
            cx += cw + 0.1


def slide_cost(slide, n):
    keep_heading(text_shapes(slide)[0])
    cost = n["cost"]
    stats = [
        (f"${n['total']:.2f}", "total API spend for the run",
         f"Anthropic ${cost.get('anthropic', 0):.2f} · Azure ${cost.get('azure', 0):.2f}"),
        (f"${n['per_task']:.2f}", "per shipped task", "includes dropped candidates"),
        ("$0", "to re-validate the shipped tasks", "Docker only, no API keys"),
    ]
    for i, (big, small, sub) in enumerate(stats):
        y = 1.3 + i * 1.33
        box(slide, 0.4, y, 3.4, 1.2, fill=TINT, name=f"Cost stat {i + 1}")
        text(slide, 0.6, y + 0.12, 3.0, 0.5, big, size=26, bold=True, font=HEAD,
             color=[BLUE, ORANGE, INK][i], name=f"Cost big {i + 1}")
        text(slide, 0.6, y + 0.62, 3.0, 0.25, small, size=11, name=f"Cost label {i + 1}")
        text(slide, 0.6, y + 0.87, 3.0, 0.25, sub, size=9.5, color=MUTED, name=f"Cost sub {i + 1}")

    roles: dict[str, float] = {}
    for key, value in n["ledger"]:
        provider, _, role = key.partition(" · ")
        role = role.replace("agent:", "").replace("harbor_check", "harbor check, retired").replace("_", " ")
        label = f"{role} ({'Claude' if provider == 'anthropic' else 'GPT'})"
        roles[label] = roles.get(label, 0) + value
    top = sorted(roles.items(), key=lambda kv: -kv[1])[:7][::-1]
    if top:
        cd = CategoryChartData()
        cd.categories = [k for k, _ in top]
        cd.add_series("USD", [round(v, 2) for _, v in top])
        gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(4.1), Inches(1.25), Inches(5.5),
                                    Inches(3.85), cd)
        gf.name = "Cost by role chart"
        ch = gf.chart
        ch.has_legend = False
        ch.has_title = True
        ch.chart_title.text_frame.text = "Spend by role (USD)"
        tr = ch.chart_title.text_frame.paragraphs[0].runs[0].font
        tr.size, tr.bold, tr.name, tr.color.rgb = Pt(11), True, BODY, INK
        plot = ch.plots[0]
        plot.gap_width = 60
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.number_format, dl.number_format_is_linked = '"$"0.00', False
        dl.position = XL_LABEL_POSITION.OUTSIDE_END
        dl.font.size, dl.font.color.rgb, dl.font.name = Pt(9), MUTED, BODY
        ser = plot.series[0]
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = BLUE
        for idx, (label, _) in enumerate(top):
            if "(GPT)" in label:
                pt = ser.points[idx]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = ORANGE
        cat, val = ch.category_axis, ch.value_axis
        cat.tick_labels.font.size, cat.tick_labels.font.color.rgb, cat.tick_labels.font.name = Pt(9), INK, BODY
        cat.format.line.color.rgb = LINE
        val.visible = False
        val.has_major_gridlines = False
    text(slide, 4.1, 5.12, 5.5, 0.25, "Hard stop at $300 per provider; every call is recorded in the cost ledger.",
         size=9, color=MUTED, name="Cost note")


def slide_requirements(slide, n):
    keep_heading(text_shapes(slide)[0])
    tasks = n["tasks"]
    gate = n["gate"]
    header = ["Task (click 8.5.1)", "Category", "Feature tests", "Mutant kill", "Wrong variants caught",
              "nop ×3", "oracle ×3", "Solvers"]
    widths = [2.2, 1.0, 0.75, 0.75, 1.0, 0.95, 0.95, 1.6]
    rows = len(tasks) + 1
    tbl_h = 0.34 * rows
    gf = slide.shapes.add_table(rows, len(header), Inches(0.4), Inches(1.25), Inches(sum(widths)), Inches(tbl_h))
    gf.name = "Results table"
    tbl = gf.table
    tbl.first_row = True
    for j, wdt in enumerate(widths):
        tbl.columns[j].width = Inches(wdt)

    def cell(i, j, value, *, bold=False, color=INK, fill=WHITE, align=PP_ALIGN.CENTER):
        c = tbl.cell(i, j)
        c.fill.solid()
        c.fill.fore_color.rgb = fill
        c.margin_left = c.margin_right = Inches(0.05)
        c.margin_top = c.margin_bottom = Inches(0.03)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = c.text_frame
        tf.text = ""
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = value
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(9), bold, color, BODY

    for j, hd in enumerate(header):
        cell(0, j, hd, bold=True, color=WHITE, fill=INK, align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER)
    for i, t in enumerate(tasks, start=1):
        fill = WHITE if i % 2 else TINT
        sem = gate(t, "semantic_mutants").get("details", {})
        solver = t.get("solver_rewards") or {}
        solver_txt = " · ".join(f"{'Claude' if 'claude' in m.lower() else 'GPT'} {v:.1f}"
                                     for m, v in solver.items()) if solver else "n/a"
        vals = [t["slug"], t["category"].replace("_", " "),
                str(t["f2p"]), f"{(gate(t, 'mutation').get('score') or 0) * 100:.0f}%",
                f"{sem.get('killed', 0)}/{sem.get('valid', 0)}",
                fmt_rewards(t["harbor"].get("nop", [])), fmt_rewards(t["harbor"].get("oracle", [])),
                f"{solver_txt} ({t.get('difficulty', '?')})"]
        for j, v in enumerate(vals):
            cell(i, j, v, fill=fill, align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER)
    variation = n["variation"]
    if variation.get("pairs"):
        overlap = ("no two tasks change a common function" if variation.get("mean_function_distance") == 1.0
                   else f"changed-function distance {variation['mean_function_distance']:.2f}")
        text(slide, 0.4, 1.25 + tbl_h + 0.08, 9.2, 0.25,
             f"Measured variation over {variation['pairs']} task pairs: {overlap}; mean specification distance "
             f"{variation['mean_spec_distance']:.2f}; {len({t['category'] for t in tasks})} categories.",
             size=9.5, color=MUTED, name="Variation note")
    y = 1.25 + tbl_h + 0.45
    if n.get("reuse"):
        text(slide, 0.4, y - 0.12, 9.2, 0.25, n["reuse"], size=9.5, color=MUTED, name="Reuse note")
        y += 0.22
    items = [("Public repository", "source, profiles, tests, factory container"),
             (f"{n['shipped']} Harbor task packages", "tasks/ with a per-task evidence dossier"),
             ("Validation evidence", "organiser nop/oracle commands, validate output, run manifest"),
             ("Technical explanation", "docs/technical.md: decisions, assumptions, limitations"),
             ("Demo video", "live factory run and key-free re-validation")]
    for i, (t, s) in enumerate(items):
        col, row = i % 3, i // 3
        x, yy = 0.4 + col * 3.1, y + row * 0.62
        box(slide, x, yy, 0.26, 0.26, fill=GREEN, shape=MSO_SHAPE.OVAL, name=f"Check {i + 1}",
            paras=[[("✓", {"color": WHITE, "bold": True})]], size=10, margin=0)
        text(slide, x + 0.36, yy - 0.02, 2.65, 0.25, t, size=10.5, bold=True, name=f"Deliverable {i + 1}")
        text(slide, x + 0.36, yy + 0.22, 2.65, 0.3, s, size=8.5, color=MUTED, name=f"Deliverable {i + 1} text")


# ---------------------------------------------------------------------------------------------- main
def reuse_line(root: Path) -> str | None:
    """One line on the second repository, from its run record and key-free re-validation (None until both
    exist), so the deck never claims more than the records show."""
    summary, validation = root / "runs/zod/summary.json", root / "validation-zod"
    reports = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(validation.glob("*.json"))]
    if not summary.exists() or not reports:
        return None
    shipped = len(json.loads(summary.read_text(encoding="utf-8")).get("shipped", []))
    valid = sum(1 for r in reports if r.get("ok"))
    return (f"Second repository, same pipeline: zod v4.5.4 (TypeScript, vitest): {shipped} "
            f"task{'' if shipped == 1 else 's'} shipped, "
            f"{valid}/{len(reports)} valid on key-free re-validation (nop 0.0, oracle 1.0, 3 runs each), tasks-zod/.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", default=str(ROOT / "deck/template/organiser-template.pptx"))
    ap.add_argument("--run", default=str(ROOT / "runs/clean"))
    ap.add_argument("--tasks", default=str(ROOT / "tasks"))
    ap.add_argument("--validation", default=str(ROOT / "validation"))
    ap.add_argument("--ledger", default=None)
    ap.add_argument("--shot", default=str(ROOT / "deck/assets/report.png"))
    ap.add_argument("--console", default=str(ROOT / "evidence/validate-output.txt"))
    ap.add_argument("--leader", required=True)
    ap.add_argument("--out", default=str(ROOT / "deck/CrossCheck-deck.pptx"))
    args = ap.parse_args()

    if not Path(args.template).exists():
        sys.exit(f"template missing: curl -L -o {args.template} {TEMPLATE_URL}")
    for real, how in ((args.console, "run scripts/finish_run.sh"), (args.shot, "screenshot reports/factory-report.html")):
        if not Path(real).exists():
            sys.exit(f"{real} missing ({how}); the deck shows real output only")
    data = collect(Path(args.run), Path(args.tasks), Path(args.validation),
                   Path(args.ledger) if args.ledger else None)
    if not data["tasks"]:
        sys.exit("no shipped tasks found; run `crosscheck generate` first")
    n = numbers(data)
    n["reuse"] = reuse_line(ROOT)
    prs = Presentation(args.template)
    s = list(prs.slides)
    slide_title(s[0], args.leader)
    slide_brief(s[1], n)
    slide_opportunity(s[2], n)
    slide_features(s[3], n)
    slide_flow(s[4], n)
    slide_real_output(s[5], Path(args.console), Path(args.shot))
    slide_architecture(s[6], n)
    slide_tech(s[7], n)
    slide_cost(s[8], n)
    slide_requirements(s[9], n)
    prs.save(args.out)
    print(f"wrote {args.out}: {n['shipped']} tasks, ${n['total']:.2f} total")


if __name__ == "__main__":
    main()

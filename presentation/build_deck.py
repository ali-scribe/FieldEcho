"""
Builds the FieldEcho pitch deck (editable .pptx) for TechTarka: A DSN Hack Day.

Development-only script: it needs python-pptx and Pillow, which are NOT application dependencies.
    pip install python-pptx pillow
    python presentation/build_deck.py

Every diagram is made of native PowerPoint shapes and text boxes, so it stays editable.
The only pictures are two real screenshots of the running app in presentation/images/.
Fonts are Segoe UI and Consolas so the deck renders the same on any Windows presenting machine.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).parent
OUT = HERE / "FieldEcho_TechTarka_Pitch.pptx"
IMG = HERE / "images"

# ---------------------------------------------------------------- design tokens
def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h.lstrip("#").upper())

BG, PANEL, PANEL2, LINE = "0B0F14", "121820", "18212B", "2A3442"
TEXT, MUTED = "F2F5F8", "9AA6B5"
TEAL, TEAL_DIM = "2DD4BF", "0F3B38"
AMBER, AMBER_DIM = "F0A04B", "3A2A14"
VIOLET, VIOLET_DIM = "A78BFA", "2A2347"
SANS, MONO = "Segoe UI", "Consolas"

SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.7
CONTENT_W = SLIDE_W - 2 * MARGIN

FONT_FILES = {
    (SANS, False): r"C:\Windows\Fonts\segoeui.ttf",
    (SANS, True): r"C:\Windows\Fonts\segoeuib.ttf",
    (MONO, False): r"C:\Windows\Fonts\consola.ttf",
    (MONO, True): r"C:\Windows\Fonts\consolab.ttf",
}
LINE_HEIGHT = {SANS: 1.36, MONO: 1.20}  # multiples of the font size, a little above the true metrics

def lerp(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(c2[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join("%02X" % round(a[i] + (b[i] - a[i]) * t) for i in range(3))

# ---------------------------------------------------------------- text fit registry
TEXT_BOXES: list[dict] = []   # every text box, for the overflow check
_font_cache: dict = {}

def _font(name: str, bold: bool, size_pt: float):
    key = (name, bold, size_pt)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(FONT_FILES[(name, bold)], max(1, round(size_pt * 96 / 72 * 4)))
    return _font_cache[key]

def count_lines(text: str, name: str, bold: bool, size_pt: float, width_in: float) -> int:
    f = _font(name, bold, size_pt)
    max_w = width_in * 96 * 4
    total = 0
    for para in text.split("\n"):
        cur, n = "", 1
        for word in para.split(" "):
            trial = f"{cur} {word}" if cur else word
            if f.getlength(trial) <= max_w:
                cur = trial
            else:
                if cur:
                    n += 1
                cur = word
        total += n
    return total

def widest_word_px(text: str, name: str, bold: bool, size_pt: float) -> float:
    f = _font(name, bold, size_pt)
    return max(f.getlength(w) for w in text.replace("\n", " ").split(" ") if w) / 4

class Para:
    """One paragraph. `runs` is a string or a list of (text, {color, bold, font}) tuples."""
    def __init__(self, runs, size=18, color=TEXT, bold=False, font=SANS, align="l", after=0, max_lines=None):
        self.runs = [(runs, {})] if isinstance(runs, str) else list(runs)
        self.size, self.color, self.bold, self.font, self.align, self.after = size, color, bold, font, align, after
        self.max_lines = max_lines

    @property
    def plain(self) -> str:
        return "".join(t for t, _ in self.runs)

    @property
    def any_bold(self) -> bool:
        return self.bold or any(o.get("bold") for _, o in self.runs)

# ---------------------------------------------------------------- drawing helpers
def new_slide(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    return s

def box(slide, x, y, w, h, fill=None, line=None, line_w=1.0, radius=0.0, dash=False, name=None, shape=None):
    kind = shape or (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE)
    sh = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = min(0.5, radius / min(w, h))
    if fill:
        sh.fill.solid(); sh.fill.fore_color.rgb = rgb(fill)
    else:
        sh.fill.background()
    if line:
        sh.line.color.rgb = rgb(line); sh.line.width = Pt(line_w)
        if dash:
            sh.line.dash_style = MSO_LINE.DASH
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    if name:
        sh.name = name
    return sh

def text(slide, x, y, w, h, paras, anchor="t", name=None, check=True):
    if isinstance(paras, Para):
        paras = [paras]
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[p.align]
        para.line_spacing = 1.0
        para.space_after = Pt(p.after)
        for t, opt in p.runs:
            r = para.add_run()
            r.text = t
            r.font.name = opt.get("font", p.font)
            r.font.size = Pt(p.size)
            r.font.bold = opt.get("bold", p.bold)
            r.font.color.rgb = rgb(opt.get("color", p.color))
    if name:
        tb.name = name
    if check:
        TEXT_BOXES.append({"slide": len(slide.part.package.presentation_part.presentation.slides), "name": name or "text",
                           "x": x, "y": y, "w": w, "h": h, "paras": paras, "anchor": anchor})
    return tb

def pill(slide, x, y, w, h, label, color, fill=None, size=14, font=MONO, bold=True):
    box(slide, x, y, w, h, fill=fill, line=color, line_w=1.25, radius=h / 2, name=f"pill {label}")
    text(slide, x, y, w, h, Para(label, size=size, color=color, bold=bold, font=font, align="c", max_lines=1), anchor="m", name=f"pill text {label}")

def lock(slide, x, y, color, s=1.0):
    box(slide, x + 0.045 * s, y, 0.14 * s, 0.17 * s, line=color, line_w=1.75, radius=0.07 * s, name="lock shackle")
    box(slide, x, y + 0.09 * s, 0.23 * s, 0.17 * s, fill=color, radius=0.035 * s, name="lock body")

def logo(slide, x, y, s, bars=TEXT, mid=AMBER):
    """The FieldEcho waveform mark (same proportions as static/favicon.svg), s = inches per SVG unit."""
    spec = [(3, 11, 6), (8, 7, 14), (13, 3, 22), (18, 8, 12), (23, 12, 4)]
    for i, (bx, by, bh) in enumerate(spec):
        box(slide, x + bx * s, y + by * s, 3 * s, bh * s, fill=(mid if i == 2 else bars), radius=1.5 * s, name=f"logo bar {i + 1}")

def footer(slide, n):
    text(slide, MARGIN, 7.04, 7.5, 0.26, Para([("FieldEcho", {"bold": True, "color": TEXT}), ("   |   TechTarka: A DSN Hack Day", {})],
         size=12, color=MUTED, max_lines=1), name="footer")
    text(slide, SLIDE_W - MARGIN - 1.2, 7.04, 1.2, 0.26, Para(f"{n} / 6", size=12, color=MUTED, align="r", max_lines=1), name="page number")

def title(slide, label, size=38):
    text(slide, MARGIN, 0.5, CONTENT_W, 0.85, Para(label, size=size, bold=True, max_lines=1), anchor="m", name="title")

def notes(slide, body):
    slide.notes_slide.notes_text_frame.text = body

def alt(shape, description):
    el = shape._element
    for tag in ("nvPicPr", "nvSpPr"):
        nv = getattr(el, tag, None)
        if nv is not None:
            nv.cNvPr.set("descr", description)

def wave(slide, x, y_mid, n, pitch, bar_w, heights, color_a, color_b, accent_index=None, accent=AMBER):
    hmax = max(heights)
    for i, h in enumerate(heights):
        c = accent if i == accent_index else lerp(color_a, color_b, h / hmax)
        box(slide, x + i * pitch, y_mid - h / 2, bar_w, h, fill=c, radius=bar_w / 2, name=f"wave bar {i + 1}")

# ================================================================= slides
def slide_title(prs):
    s = new_slide(prs)
    # decorative waveform, right side
    n, center = 27, 13
    hs = []
    for i in range(n):
        env = math.exp(-((i - center) / 7.2) ** 2)
        wob = 0.55 + 0.45 * abs(math.sin(i * 1.7 + 0.6))
        hs.append(0.3 + 4.4 * env * wob)
    hs[center] = 5.5
    wave(s, 7.15, 3.75, n, 0.215, 0.115, hs, "16363A", TEAL, accent_index=center)

    pill(s, MARGIN, 0.62, 3.2, 0.42, "TechTarka: A DSN Hack Day", TEAL, size=14, font=SANS)
    logo(s, MARGIN, 1.45, 0.045)
    text(s, MARGIN, 2.7, 6.3, 1.6, Para([("Field", {"bold": True, "color": TEXT}), ("Echo", {"bold": False, "color": TEAL})], size=80, max_lines=1), name="wordmark")
    text(s, MARGIN, 4.38, 6.3, 0.4, Para("AI-assisted survey consistency auditor", size=20, color=MUTED, max_lines=1), name="subtitle")
    text(s, MARGIN, 4.95, 5.9, 1.1, Para("Check what was submitted against what was said.", size=28, bold=True, max_lines=2), name="tagline")

    box(s, MARGIN, 6.2, 5.9, 0.85, fill=PANEL, line=LINE, radius=0.12, name="team card")
    text(s, MARGIN + 0.25, 6.3, 5.4, 0.65, [Para("Team: [Team name]", size=18, bold=True, max_lines=1),
                                            Para("[Member 1], [Member 2], [Member 3]", size=14, color=MUTED, max_lines=1)], anchor="m", name="team placeholder")
    notes(s, "Open with the one-line idea: FieldEcho checks what was submitted in a survey against what the respondent actually said in the interview.\n"
             "Replace the team placeholders with your team name and members before presenting.")

def slide_problem(prs):
    s = new_slide(prs)
    title(s, "One interview. Two different answers.")

    # left: the interview
    box(s, MARGIN, 1.75, 4.9, 2.75, fill=PANEL, line=LINE, radius=0.14, name="interview panel")
    text(s, MARGIN + 0.3, 1.97, 4.3, 0.3, Para("What the respondent said", size=16, color=MUTED, max_lines=1), name="interview label")
    hs = [0.14 + 0.62 * abs(math.sin(i * 0.93) * math.cos(i * 0.41 + 0.4)) + 0.1 for i in range(24)]
    wave(s, MARGIN + 0.32, 2.97, 24, 0.17, 0.09, hs, "16363A", TEAL)
    text(s, MARGIN + 0.3, 3.55, 4.3, 0.85, Para("\u201cI am thirty-five years old.\u201d", size=22, font=MONO, max_lines=2), name="spoken quote")

    # middle: the mismatch glyph
    text(s, 5.65, 2.0, 2.03, 2.1, Para("\u2260", size=100, bold=True, color=AMBER, align="c", font=SANS, max_lines=1), anchor="m", name="not-equal glyph")

    # right: the survey form
    box(s, 7.73, 1.75, 4.9, 2.75, fill=PANEL, line=LINE, radius=0.14, name="survey panel")
    text(s, 7.73 + 0.3, 1.97, 4.3, 0.3, Para("What was submitted", size=16, color=MUTED, max_lines=1), name="survey label")
    text(s, 7.73 + 0.3, 2.55, 4.3, 0.4, Para("age", size=20, font=MONO, color=MUTED, max_lines=1), name="field name")
    text(s, 7.73 + 0.3, 2.95, 4.3, 1.3, Para("53", size=72, font=MONO, bold=True, max_lines=1), name="submitted value")
    text(s, MARGIN, 4.62, 11.93, 0.3, Para("Illustrative example", size=14, color=MUTED, align="c", max_lines=1), name="example caption")

    points = [("Too much audio", "Nobody can listen to every interview."),
              ("Errors slip through", "Mistyped or misheard answers look like normal data."),
              ("No starting point", "Reviewers do not know which fields to check first.")]
    cw, gap = 3.83, 0.22
    for i, (h, b) in enumerate(points):
        x = MARGIN + i * (cw + gap)
        box(s, x, 5.2, 0.55, 0.06, fill=AMBER, name=f"rule {i + 1}")
        text(s, x, 5.4, cw, 0.42, Para(h, size=22, bold=True, max_lines=1), name=f"problem {i + 1} heading")
        text(s, x, 5.88, cw, 0.85, Para(b, size=17, color=MUTED, max_lines=2), name=f"problem {i + 1} body")
    footer(s, 2)
    notes(s, "Survey teams collect interviews on audio, but nobody has time to listen to all of them.\n"
             "A typo or a misheard answer looks exactly like valid data, and reviewers have no way to know where to listen first.\n"
             "The example on this slide is illustrative.")

def slide_solution(prs):
    s = new_slide(prs)
    title(s, "FieldEcho flags what needs a second look")
    text(s, MARGIN, 1.4, CONTENT_W, 0.4, Para("Built to check every survey answer against the interview audio.", size=20, color=MUTED, max_lines=1), name="subtitle")

    cards = [("=", "MATCH", TEAL, TEAL_DIM, "The verified answer equals the submitted answer."),
             ("\u2260", "POTENTIAL_MISMATCH", AMBER, AMBER_DIM, "The verified answer differs from the submitted answer."),
             ("?", "NEEDS_REVIEW", VIOLET, VIOLET_DIM, "The evidence is missing, unclear or unsupported.")]
    cw, gap = 3.79, 0.28
    for i, (glyph, label, col, dim, desc) in enumerate(cards):
        x = MARGIN + i * (cw + gap)
        box(s, x, 2.15, cw, 3.3, fill=PANEL, line=col, line_w=1.5, radius=0.16, name=f"{label} card")
        text(s, x, 2.3, cw, 1.6, Para(glyph, size=80, bold=True, color=col, align="c", max_lines=1), anchor="m", name=f"{label} glyph")
        pill(s, x + 0.45, 3.95, cw - 0.9, 0.46, label, col, fill=dim, size=16)
        text(s, x + 0.35, 4.6, cw - 0.7, 0.75, Para(desc, size=17, align="c", max_lines=3), name=f"{label} description")

    w = 5.83
    box(s, MARGIN, 5.8, w, 0.85, fill=PANEL, line=TEAL, line_w=1.25, radius=0.12, name="privacy chip")
    lock(s, MARGIN + 0.3, 6.1, TEAL)
    text(s, MARGIN + 0.75, 5.8, w - 0.95, 0.85, Para("Submitted answers never reach the AI", size=18, bold=True, max_lines=2), anchor="m", name="privacy text")
    box(s, MARGIN + w + 0.27, 5.8, w, 0.85, fill=PANEL, line=LINE, line_w=1.25, radius=0.12, name="human chip")
    text(s, MARGIN + w + 0.27 + 0.3, 5.8, w - 0.6, 0.85, Para([("Reviewers decide: ", {"bold": True}), ("Accept, Reject or Flag", {"color": MUTED})], size=18, max_lines=2), anchor="m", name="human text")
    footer(s, 3)
    notes(s, "Every field ends up in one of three states: MATCH, POTENTIAL_MISMATCH or NEEDS_REVIEW.\n"
             "Anything unclear goes to NEEDS_REVIEW rather than being guessed. The AI never decides; reviewers accept, reject or flag each finding.\n"
             "Stress the privacy rule: submitted answers are never sent to the extraction or verification steps.")

def slide_architecture(prs):
    s = new_slide(prs)
    title(s, "From audio to a reviewed finding")

    nw, gap, x0, ny, nh = 2.15, 0.30, 0.69, 2.15, 3.3
    xs = [x0 + i * (nw + gap) for i in range(5)]

    # AI zone behind nodes 2 and 3
    zx, zw = xs[1] - 0.12, (xs[2] + nw + 0.12) - (xs[1] - 0.12)
    box(s, zx, 1.65, zw, 4.1, fill=PANEL2, line=TEAL, line_w=1.25, radius=0.16, dash=True, name="AI zone")
    lock(s, zx + 0.25, 1.82, TEAL, s=0.85)
    text(s, zx + 0.6, 1.76, zw - 0.8, 0.32, Para("Never sees submitted answers", size=14, bold=True, color=TEAL, max_lines=1), anchor="m", name="AI zone label")

    nodes = [("INPUT", MUTED, "Interview audio", "Plus field IDs, questions and answer types"),
             ("AI", TEAL, "DNotifier AI extraction", "Candidate answers with supporting quotes"),
             ("AI", TEAL, "Evidence verification", "Supported, unsupported or uncertain"),
             ("PYTHON", TEXT, "Python comparison engine", "Fixed rules, no AI"),
             ("HUMAN", TEXT, "Human review", "Accept, Reject or Flag each finding")]
    for i, (tag, tcol, head, sub) in enumerate(nodes):
        x = xs[i]
        edge = TEAL if tag == "AI" else LINE
        box(s, x, ny, nw, nh, fill=PANEL, line=edge, line_w=1.5, radius=0.14, name=f"node {i + 1}")
        text(s, x + 0.2, ny + 0.18, nw - 0.4, 0.28, Para(tag, size=14, bold=True, color=tcol, max_lines=1), name=f"node {i + 1} tag")
        text(s, x + 0.2, ny + 0.55, nw - 0.4, 1.2, Para(head, size=20, bold=True, max_lines=3), name=f"node {i + 1} title")
        text(s, x + 0.2, ny + 1.8, nw - 0.4, 0.85, Para(sub, size=14, color=MUTED, max_lines=3), name=f"node {i + 1} detail")
        if i < 4:
            box(s, x + nw + 0.04, ny + nh / 2 - 0.19, 0.22, 0.38, fill=TEAL, shape=MSO_SHAPE.CHEVRON, name=f"arrow {i + 1}")

    # result pills inside node 4
    for j, (lab, col, dim) in enumerate([("MATCH", TEAL, TEAL_DIM), ("POTENTIAL_MISMATCH", AMBER, AMBER_DIM), ("NEEDS_REVIEW", VIOLET, VIOLET_DIM)]):
        pill(s, xs[3] + 0.1, ny + 2.2 + j * 0.31, nw - 0.2, 0.26, lab, col, fill=dim, size=12)

    # submitted answers enter only at the comparison engine
    bx = xs[3]
    box(s, bx, 6.1, nw, 0.75, fill=PANEL, line=AMBER, line_w=1.5, radius=0.12, name="submitted answers box")
    text(s, bx + 0.15, 6.1, nw - 0.3, 0.75, Para("Submitted survey answers", size=16, bold=True, align="c", max_lines=2), anchor="m", name="submitted answers label")
    box(s, bx + nw / 2 - 0.17, 5.55, 0.34, 0.5, fill=AMBER, shape=MSO_SHAPE.UP_ARROW, name="enter arrow")
    text(s, bx + nw / 2 + 0.32, 5.6, 2.5, 0.45, Para("Enters here only", size=17, bold=True, color=AMBER, max_lines=1), anchor="m", name="enter label")
    footer(s, 4)
    notes(s, "Walk the flow left to right: audio goes to DNotifier-powered extraction, then a second AI pass verifies the evidence.\n"
             "Then plain Python compares the verified answer with the submitted answer using fixed rules, and a person reviews each finding.\n"
             "The teal zone is the integrity boundary: the two AI steps never receive submitted answers. They enter only at the Python comparison step.")

def slide_demo(prs):
    s = new_slide(prs)
    title(s, "The reviewer's view")
    top = 1.4
    # Audit screen (left, smaller): crop the empty lower part of the page
    aw, crop = 4.9, 0.17
    audit = s.shapes.add_picture(str(IMG / "audit.png"), Inches(MARGIN), Inches(top), width=Inches(aw))
    audit.crop_bottom = crop
    audit.height = Emu(int(audit.height * (1 - crop)))
    audit.line.color.rgb = rgb(LINE); audit.line.width = Pt(1)
    audit.name = "screenshot audit.png"
    alt(audit, "Screenshot of the FieldEcho Audit page: recording upload, survey fields and the Run audit button")
    ah = aw * 2200 / 2880 * (1 - crop)
    text(s, MARGIN, top + ah + 0.12, aw, 0.35, Para("Audit: add the recording and the fields", size=17, bold=True, max_lines=1), name="caption audit")

    legend = [("\u2260  ", AMBER, "Disagreement shows at a glance"),
              ("\u201c  ", TEAL, "The quote from the audio is the evidence"),
              ("\u2192  ", VIOLET, "Reviewers record Accept, Reject or Flag")]
    text(s, MARGIN, top + ah + 0.68, aw, 1.25,
         [Para([(g, {"color": c, "bold": True}), (t, {})], size=16, after=8, max_lines=1) for g, c, t in legend], name="legend")
    text(s, MARGIN, 6.38, aw, 0.58, Para("Screens captured from the running app. Findings use built-in sample data, not live AI output.", size=14, color=MUTED, max_lines=3), name="sample data note")

    # Findings screen (right, larger)
    fx = MARGIN + aw + 0.33
    fw = CONTENT_W - aw - 0.33
    fpic = s.shapes.add_picture(str(IMG / "findings.png"), Inches(fx), Inches(top), width=Inches(fw))
    fpic.line.color.rgb = rgb(LINE); fpic.line.width = Pt(1)
    fpic.name = "screenshot findings.png"
    alt(fpic, "Screenshot of the FieldEcho Findings page showing labelled sample data")
    fh = fw * 2200 / 2880
    text(s, fx, top + fh + 0.08, fw, 0.35, Para("Findings: submitted vs extracted, with evidence", size=17, bold=True, max_lines=1), name="caption findings")
    footer(s, 5)
    notes(s, "Both screens are real screenshots of the running app.\n"
             "The Findings screen uses the built-in sample data, which is labelled in the app as not real AI output. Say this out loud if you show it.\n"
             "Point out: the submitted and extracted answers side by side, the operator between them, the supporting quote, and the reviewer actions.\n"
             "If you demo live, use Load demo results on the Audit page.")

def slide_closing(prs):
    s = new_slide(prs)
    title(s, "Review the right fields first")

    benefits = [("Reviewers start with the riskiest fields", "Mismatches and unclear answers are grouped first."),
                ("Every finding carries its evidence", "A quote from the audio and a verification result."),
                ("Transparent and private by design", "Fixed rules decide. Submitted answers never reach the AI.")]
    for i, (h, b) in enumerate(benefits):
        y = 1.6 + i * 1.08
        box(s, MARGIN, y + 0.08, 0.1, 0.78, fill=TEAL, radius=0.05, name=f"benefit {i + 1} marker")
        text(s, MARGIN + 0.3, y, 6.3, 0.42, Para(h, size=21, bold=True, max_lines=1), name=f"benefit {i + 1} heading")
        text(s, MARGIN + 0.3, y + 0.45, 6.3, 0.45, Para(b, size=16, color=MUTED, max_lines=1), name=f"benefit {i + 1} body")

    box(s, 7.9, 1.6, 4.73, 3.1, fill=PANEL, line=LINE, radius=0.16, name="next panel")
    text(s, 8.2, 1.8, 4.2, 0.4, Para("What's next", size=20, bold=True, color=TEAL, max_lines=1), name="next heading")
    nxt = ["Live audio audits with a connected audio model", "More languages and longer interviews", "Exportable review reports"]
    text(s, 8.2, 2.35, 4.15, 2.2, [Para([("\u2192  ", {"color": TEAL, "bold": True}), (t, {})], size=17, after=12, max_lines=3) for t in nxt], name="next list")

    text(s, MARGIN, 4.95, CONTENT_W, 1.55,
         [Para("The AI listens. The code compares.", size=40, bold=True, max_lines=1),
          Para("People decide.", size=40, bold=True, color=TEAL, max_lines=1)], anchor="m", name="closing statement")
    text(s, MARGIN, 6.6, CONTENT_W, 0.3, Para("[Team name]   |   [Contact]   |   [GitHub link]", size=14, color=MUTED, max_lines=1), name="closing placeholders")
    footer(s, 6)
    notes(s, "Close with the three-part statement: the AI listens, the code compares, people decide.\n"
             "Be upfront about status: the comparison engine and review interface are tested, and the live audio run needs an audio-capable DNotifier model, which is the first item under What's next.\n"
             "Replace the placeholders with your team name, contact and repository link.")

# ================================================================= verification
def verify(prs) -> list[str]:
    problems, report = [], []
    sw, sh = prs.slide_width / 914400, prs.slide_height / 914400
    # 1. every shape inside the slide
    for n, slide in enumerate(prs.slides, 1):
        for shp in slide.shapes:
            l, t, w, h = shp.left / 914400, shp.top / 914400, shp.width / 914400, shp.height / 914400
            if l < -0.001 or t < -0.001 or l + w > sw + 0.001 or t + h > sh + 0.001:
                problems.append(f"slide {n}: '{shp.name}' leaves the slide ({l:.2f},{t:.2f},{w:.2f},{h:.2f})")
    # 2. text fits its box; one-line items stay on one line; no word wider than its box
    est_rects = []
    for tb in TEXT_BOXES:
        total_h, notes_ = 0.0, []
        for p in tb["paras"]:
            lines = count_lines(p.plain, p.font, p.any_bold, p.size, tb["w"])
            if p.max_lines and lines > p.max_lines:
                problems.append(f"slide {tb['slide']}: '{tb['name']}' wraps to {lines} lines (max {p.max_lines}): {p.plain[:50]!r}")
            if widest_word_px(p.plain, p.font, p.any_bold, p.size) / 96 > tb["w"]:
                problems.append(f"slide {tb['slide']}: '{tb['name']}' has a word wider than its box")
            total_h += (lines * p.size * LINE_HEIGHT[p.font] + p.after) / 72
        total_h -= tb["paras"][-1].after / 72
        slack = tb["h"] - total_h
        if slack < -0.02:
            problems.append(f"slide {tb['slide']}: '{tb['name']}' text needs {total_h:.2f}in but box is {tb['h']:.2f}in")
        report.append((slack, tb["slide"], tb["name"], total_h, tb["h"]))
        top = tb["y"] if tb["anchor"] == "t" else (tb["y"] + (tb["h"] - total_h) / 2 if tb["anchor"] == "m" else tb["y"] + tb["h"] - total_h)
        est_rects.append((tb["slide"], tb["name"], tb["x"], top, tb["w"], total_h, tb["paras"][0].align))
    # 3. text boxes do not collide with each other (estimated used area, minus a small tolerance)
    for i in range(len(est_rects)):
        for j in range(i + 1, len(est_rects)):
            a, b = est_rects[i], est_rects[j]
            if a[0] != b[0]:
                continue
            ox = min(a[2] + a[4], b[2] + b[4]) - max(a[2], b[2])
            oy = min(a[3] + a[5], b[3] + b[5]) - max(a[3], b[3])
            if ox > 0.05 and oy > 0.05:
                problems.append(f"slide {a[0]}: text '{a[1]}' overlaps '{b[1]}' ({ox:.2f}x{oy:.2f}in)")
    tight = sorted(report)[:6]
    print("tightest text boxes (slack in inches):")
    for slack, sn, name, need, have in tight:
        print(f"   slide {sn} {name}: need {need:.2f} of {have:.2f} (slack {slack:+.2f})")
    return problems

def main() -> int:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    for build in (slide_title, slide_problem, slide_solution, slide_architecture, slide_demo, slide_closing):
        build(prs)
    prs.core_properties.title = "FieldEcho - TechTarka: A DSN Hack Day"
    prs.core_properties.author = "FieldEcho team"
    prs.core_properties.subject = "AI-assisted survey consistency auditor"
    prs.save(OUT)
    print(f"saved {OUT.name}: {len(prs.slides)} slides")
    problems = verify(prs)
    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("\nlayout checks passed: no shape outside the slide, no text overflow, no text collisions")
    return 0

if __name__ == "__main__":
    sys.exit(main())

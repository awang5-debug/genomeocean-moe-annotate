#!/usr/bin/env python3
"""Build sparse 15-min team talk on the JGI slide template.

Requires figures from generate_team_talk_figures.py.
Outputs: phase0/reports/team_talk_15min_jgi.pptx
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TEMPLATE = REPO / "team_reviews" / "JGI-slide-template.pptx"
FIG = HERE / "figures" / "talk"
OUT = HERE / "team_talk_15min_jgi.pptx"


def _delete_all_slides(prs: Presentation) -> None:
    """Remove template sample slides, including relationships."""
    sld_id_lst = prs.slides._sldIdLst  # noqa: SLF001
    for sld_id in list(sld_id_lst):
        r_id = sld_id.get(qn("r:id"))
        if r_id:
            try:
                prs.part.drop_rel(r_id)
            except KeyError:
                pass
        sld_id_lst.remove(sld_id)


def _set_ph_text(slide, idx: int, text: str, *, size: int | None = None) -> None:
    for shape in slide.placeholders:
        if shape.placeholder_format.idx == idx:
            tf = shape.text_frame
            tf.clear()
            p = tf.paragraphs[0]
            run = p.add_run()
            run.text = text
            if size is not None:
                run.font.size = Pt(size)
            return
    raise KeyError(f"placeholder idx={idx} not found")


def _fill_bullets(slide, idx: int, lines: list[str], *, size: int = 18) -> None:
    for shape in slide.placeholders:
        if shape.placeholder_format.idx == idx:
            tf = shape.text_frame
            tf.clear()
            for i, line in enumerate(lines):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = line
                p.level = 0
                for run in p.runs:
                    run.font.size = Pt(size)
            return
    raise KeyError(f"placeholder idx={idx} not found")


def _add_picture_fit(slide, path: Path, *, left, top, max_w, max_h) -> None:
    """Add picture scaled to fit box, centered horizontally in the box."""
    from PIL import Image

    with Image.open(path) as im:
        pw, ph = im.size
    aspect = pw / ph
    box_aspect = max_w / max_h
    if aspect >= box_aspect:
        w, h = max_w, max_w / aspect
    else:
        h, w = max_h, max_h * aspect
    x = left + (max_w - w) / 2
    slide.shapes.add_picture(str(path), Inches(x), Inches(top), width=Inches(w), height=Inches(h))


def build() -> Path:
    if not TEMPLATE.is_file():
        raise FileNotFoundError(TEMPLATE)
    missing = [
        "talk_fig_rq1_phase0.png",
        "talk_fig_rq2_pooling.png",
        "talk_fig_rq3_family_md.png",
        "talk_fig_rq4_recall.png",
        "talk_fig_progress.png",
    ]
    for name in missing:
        if not (FIG / name).is_file():
            raise FileNotFoundError(FIG / name)

    prs = Presentation(str(TEMPLATE))
    _delete_all_slides(prs)

    L_TITLE = prs.slide_layouts[0]
    L_BODY = prs.slide_layouts[5]  # title + subtitle + body
    L_CUSTOM = prs.slide_layouts[1]  # title + big body (good for figures)
    L_TWO = prs.slide_layouts[3]

    # 1. Title
    s = prs.slides.add_slide(L_TITLE)
    _set_ph_text(s, 0, "MoE routing vs AA composition")
    _set_ph_text(s, 1, "Anthony Wang  ·  Phase 0 → Phase 1  ·  ~15 min")

    # 2. Research questions — sparse
    s = prs.slides.add_slide(L_BODY)
    _set_ph_text(s, 0, "Research questions")
    _set_ph_text(s, 1, "What we asked")
    _fill_bullets(
        s, 2,
        [
            "RQ1. Does frozen MoE (F7) beat BC3_aa on retrieval@10?",
            "RQ2. Does better pooling reverse that?",
            "RQ3. Do finer Pfam family labels favor MoE?",
            "RQ4. Multidomain / localization claim?",
            "RQ5. Any composition-weak niche where MoE wins?",
        ],
        size=18,
    )

    # 3. Win rule — sparse
    s = prs.slides.add_slide(L_BODY)
    _set_ph_text(s, 0, "Win rule (locked)")
    _set_ph_text(s, 1, "Same panel the whole way")
    _fill_bullets(
        s, 2,
        [
            "leave_genus · hard identity · hit@10",
            "Paired MoE − BC3; win if CI_lo > 0",
            "20 genomes · BC3_aa = composition control",
        ],
        size=20,
    )

    # 4–8 figure slides on CUSTOM (title + large body area we overwrite with image)
    fig_slides = [
        ("RQ1 — Phase 0", "talk_fig_rq1_phase0.png"),
        ("RQ2 — Pooling", "talk_fig_rq2_pooling.png"),
        ("RQ3–RQ4 — Family & multidomain", "talk_fig_rq3_family_md.png"),
        ("RQ4 — Component recall", "talk_fig_rq4_recall.png"),
        ("All endpoints", "talk_fig_progress.png"),
    ]
    for title, fname in fig_slides:
        s = prs.slides.add_slide(L_CUSTOM)
        _set_ph_text(s, 0, title)
        # Hide / clear body placeholder text so it does not show over the figure
        for shape in s.placeholders:
            if shape.placeholder_format.idx == 1:
                shape.text_frame.clear()
                # Shrink placeholder so it does not cover the figure
                shape.width = Inches(0.1)
                shape.height = Inches(0.1)
                shape.left = Inches(9.5)
                shape.top = Inches(5.0)
        _add_picture_fit(
            s, FIG / fname,
            left=0.35, top=0.72, max_w=9.2, max_h=4.2,
        )

    # 9. RQ5 Phase 1B
    s = prs.slides.add_slide(L_BODY)
    _set_ph_text(s, 0, "RQ5 — Composition-weak niches")
    _set_ph_text(s, 1, "Phase 1B + today’s QC (Jul 14)")
    _fill_bullets(
        s, 2,
        [
            "A remote family (n=3417): MoE loses (~−15 pp)",
            "C hypo+HMMER (n=695): MoE loses (~−21 pp)",
            "B short fragments: still incomplete",
            "QC: 21.8% zero-id (descriptive) — caution, not a rebuild yet",
            "Verdict: Fail on A±C · no P0-B",
        ],
        size=18,
    )

    # 10. Ask
    s = prs.slides.add_slide(L_BODY)
    _set_ph_text(s, 0, "Ask")
    _set_ph_text(s, 1, "Close Phase 1 as a negative — then pick one")
    _fill_bullets(
        s, 2,
        [
            "A. Reframe product (coding / OOD / abstain)",
            "B. Finish or drop short-fragment regime",
            "C. One F6/F8 probe (with leakage audit)",
            "D. Representation repair = new project",
        ],
        size=20,
    )

    prs.save(str(OUT))
    return OUT


if __name__ == "__main__":
    # Soft dependency: Pillow for aspect fit
    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        import subprocess, sys
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--user", "Pillow", "-q"])
    out = build()
    print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB)")

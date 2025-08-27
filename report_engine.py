
from pptx import Presentation
from pptx.util import Inches as I, Pt
from pptx.enum.text import PP_ALIGN
from pathlib import Path

def _title(slide, txt):
    if slide.shapes.title:
        slide.shapes.title.text = txt
    else:
        tf = slide.shapes.add_textbox(I(0.6), I(0.4), I(9.0), I(1.0)).text_frame
        run = tf.paragraphs[0].add_run()
        run.text = txt; run.font.bold = True; run.font.size = Pt(28)

def build_report(payload: dict, out_path: str, template_path: str|None):
    tpl = template_path if template_path and Path(template_path).exists() else None
    prs = Presentation(tpl) if tpl else Presentation()
    # Cover
    s0 = prs.slides.add_slide(prs.slide_layouts[0])
    _title(s0, "Operational Excellence Assessment — Charter & Summary")
    ph = s0.shapes.placeholders
    body = ph[1].text_frame if len(ph)>1 else s0.shapes.add_textbox(I(0.8),I(1.4),I(7.5),I(4.5)).text_frame
    body.clear()
    p = body.paragraphs[0]; p.text = f"Client: {payload.get('client_name','Client')}"; p.level = 0
    for line in [
        f"Champion product: {payload.get('champion','—')}",
        f"Cost reduction target (Y1): {payload.get('financial',{}).get('cr_targets', ['—'])[0]}",
        f"Quick ratio (current): {payload.get('financial',{}).get('quick_ratio','—')}",
        f"Profit margin (current): {payload.get('financial',{}).get('profit_margin','—')}",
    ]:
        pr = body.add_paragraph(); pr.text = line; pr.level = 0

    # Observations placeholder
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    _title(s1, "Charter (auto-filled)")
    tf = s1.shapes.placeholders[1].text_frame if len(s1.shapes.placeholders)>1 else s1.shapes.add_textbox(I(0.8),I(1.0),I(8.0),I(5.0)).text_frame
    tf.clear()
    for k in ["scope","objectives","team","timeline"]:
        pr = tf.add_paragraph(); pr.text = f"{k.capitalize()}: {payload.get('charter',{}).get(k,'—')}"; pr.level = 0

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    prs.save(out_path)
    return out_path

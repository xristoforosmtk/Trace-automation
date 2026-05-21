# ─────────────────────────────────────────────
#  RevCloud Extractor — Word Generator
# ─────────────────────────────────────────────

import os
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from typing import List, Dict

from parser import RevisionCloud
import config


def _add_heading_style(doc: Document, text: str, level: int):
    p = doc.add_heading(text, level=level)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    return p


def create_word_report(
    clouds_by_layer: Dict[str, List[RevisionCloud]],
    selected_layers: List[str],
    image_dir: str,
    output_path: str,
    drawing_name: str,
) -> str:
    """
    Build the Word document.
    Layout per cloud (one page each):
      ┌────────────────────────────┐
      │  Layer: A-REV C            │  ← layer heading (only on first of layer)
      │  Frame: 55                 │  ← bold label
      │  [screenshot image]        │
      └────────────────────────────┘

    Returns output_path.
    """
    doc = Document()

    # ── Page setup: A4 landscape ──────────────
    section = doc.sections[0]
    section.page_width   = Cm(29.7)
    section.page_height  = Cm(21.0)
    section.left_margin  = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.top_margin   = Cm(1.5)
    section.bottom_margin = Cm(1.5)

    # ── Cover header ──────────────────────────
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_p.add_run('Revision Cloud Report')
    run.bold = True
    run.font.size = Pt(18)

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.add_run(f'Drawing: {drawing_name}')

    # Summary table
    total_clouds = sum(len(clouds_by_layer.get(l, [])) for l in selected_layers)
    doc.add_paragraph()
    tbl = doc.add_table(rows=1, cols=2)
    tbl.style = 'Light Shading Accent 1'
    hdr = tbl.rows[0].cells
    hdr[0].text = 'Layer'
    hdr[1].text = '# Clouds'
    for layer in selected_layers:
        n = len(clouds_by_layer.get(layer, []))
        row = tbl.add_row().cells
        row[0].text = layer
        row[1].text = str(n)
    row = tbl.add_row().cells
    row[0].text = 'TOTAL'
    row[0].paragraphs[0].runs[0].bold = True
    row[1].text = str(total_clouds)

    # ── Per-cloud pages ───────────────────────
    first_cloud_overall = True

    for layer in selected_layers:
        clouds = clouds_by_layer.get(layer, [])
        if not clouds:
            continue

        for cloud in clouds:
            doc.add_page_break()

            # Layer label (small, grey)
            layer_p = doc.add_paragraph()
            layer_run = layer_p.add_run(f'Layer: {layer}')
            layer_run.font.size = Pt(9)
            layer_run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)

            # Frame number (prominent)
            frame_p = doc.add_paragraph()
            frame_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            frame_run = frame_p.add_run(f'Frame: {cloud.frame_number or "?"}')
            frame_run.bold = True
            frame_run.font.size = Pt(14)

            # Separator
            doc.add_paragraph()

            # Image
            img_name = _img_filename(layer, cloud.index)
            img_path = os.path.join(image_dir, img_name)

            if os.path.exists(img_path):
                try:
                    doc.add_picture(img_path, width=Cm(config.WORD_IMAGE_WIDTH_CM))
                except Exception as exc:
                    doc.add_paragraph(f'[Image error: {exc}]')
            else:
                doc.add_paragraph(f'[Image not found: {img_name}]')

    doc.save(output_path)
    return output_path


def _img_filename(layer: str, index: int) -> str:
    """Sanitised image filename for a cloud."""
    safe = layer.replace('/', '_').replace('\\', '_').replace(' ', '_')
    return f"{safe}_{index:03d}.png"

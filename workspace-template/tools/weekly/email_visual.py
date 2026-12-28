"""Render a curated weekly email visual as exactly one slide, page and PNG.

The only part of the kit that needs packages beyond the standard library. Run it with them:
    uv run --no-project --python 3.12 --with reportlab --with python-pptx --with pypdfium2 python email_visual.py <input.json> <output-prefix>
"""
import argparse
import importlib.util
from pathlib import Path
import sys
from xml.sax.saxutils import escape
import json
import math

# The module each package gives, and the package's name to install it by.
MISSING = [package for module, package in (('pypdfium2', 'pypdfium2'), ('pptx', 'python-pptx'), ('reportlab', 'reportlab'))
           if importlib.util.find_spec(module) is None]
if MISSING:
    sys.exit('The one-slide visual needs these packages, missing here: ' + ', '.join(MISSING) +
             '. Run it with uv run --no-project --python 3.12 --with reportlab --with python-pptx --with pypdfium2 python email_visual.py <input.json> <output-prefix>.')

import pypdfium2
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle

WIDTH, HEIGHT = 1200, 675
BLUE, INK, MUTED, PALE, WHITE = '#334155', '#16314A', '#536779', '#F3F6FA', '#FFFFFF'
# Arial and Arial bold, where Windows and a Mac keep them.
# ponytail: any system but Windows is taken for a Mac; Linux fonts if a Linux PO ever appears.
FONTS = (('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/arialbd.ttf') if sys.platform == 'win32' else
         ('/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'))


def render(data, prefix):
    cards = data['cards']
    if not 1 <= len(cards) <= 6:
        raise ValueError('Select one to six cards for one email visual.')
    prefix.parent.mkdir(parents=True, exist_ok=True)
    pdf, pptx, png = (prefix.with_suffix(ext) for ext in ('.pdf', '.pptx', '.png'))
    for name, font in zip(('Arial', 'Arial-Bold'), FONTS):
        pdfmetrics.registerFont(TTFont(name, font))
    c = canvas.Canvas(str(pdf), pagesize=(WIDTH, HEIGHT))
    c.setTitle(data['title'])
    c.setAuthor('PO Kit')
    prs = Presentation()
    prs.slide_width, prs.slide_height = Pt(WIDTH), Pt(HEIGHT)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor.from_string(PALE[1:])
    c.setFillColor(PALE)
    c.rect(0, 0, WIDTH, HEIGHT, fill=1, stroke=0)

    def rect(x, y, width, height, color):
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(y), Pt(width), Pt(height))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color[1:])
        shape.line.fill.background()
        c.setFillColor(color)
        c.rect(x, HEIGHT-y-height, width, height, fill=1, stroke=0)

    def text(value, x, y, width, size=18, bold=False, color=INK):
        style = ParagraphStyle('text', fontName='Arial-Bold' if bold else 'Arial',
                               fontSize=size, leading=size*1.25, textColor=color)
        paragraph = Paragraph(escape(value), style)
        _, height = paragraph.wrap(width, HEIGHT)
        paragraph.drawOn(c, x, HEIGHT-y-height)
        box = slide.shapes.add_textbox(Pt(x), Pt(y-1), Pt(width), Pt(height+5))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.text = value
        p.font.name, p.font.size, p.font.bold = 'Arial', Pt(size), bold
        p.font.color.rgb = RGBColor.from_string(color[1:])
        p.line_spacing = Pt(size*1.25)
        p.space_before = p.space_after = Pt(0)
        return height

    rect(0, 0, WIDTH, 8, BLUE)
    if 28+text(data['title'], 36, 28, 1128, 32, True, BLUE) > 75 or 75+text(data['subtitle'], 36, 75, 1128, 17, False, MUTED) > 120:
        raise ValueError('Shorten the title to one line, and the subtitle to two.')
    columns = min(3, len(cards))
    rows = math.ceil(len(cards)/columns)
    gap, top, bottom, margin = 18, 120, 607, 36
    card_width = (WIDTH-2*margin-gap*(columns-1))/columns
    card_height = (bottom-top-gap*(rows-1))/rows
    for index, card in enumerate(cards):
        x = margin+(index % columns)*(card_width+gap)
        y = top+(index // columns)*(card_height+gap)
        rect(x, y, card_width, card_height, WHITE)
        rect(x, y, 4, card_height, BLUE)
        cursor = y+17
        cursor += text(card['title'], x+20, cursor, card_width-40, 18, True, BLUE)+12
        for paragraph in card['paragraphs']:
            cursor += text(paragraph, x+20, cursor, card_width-40)+10
        if cursor-10 > y+card_height-16:
            raise ValueError(f"Shorten card '{card['title']}'; adding slides or shrinking text is not permitted.")
    footer_height = text(data['footer'], margin, 626, WIDTH-2*margin, 15, False, MUTED)
    if 626+footer_height > HEIGHT-12:
        raise ValueError('Shorten the footer.')
    c.showPage()
    c.save()
    prs.save(pptx)
    with pypdfium2.PdfDocument(pdf) as document:
        if len(document) != 1:
            raise ValueError('Expected exactly one PDF page.')
        page = document[0]
        letters = page.get_textpage()
        for index in range(letters.count_chars()):
            left, low, right, high = letters.get_charbox(index)
            if not (0 <= left <= right <= WIDTH and 0 <= low <= high <= HEIGHT):
                raise ValueError('Text outside page bounds.')
        page.render(scale=1.5).to_pil().save(png)
        pdf_text = letters.get_text_range()
    saved = Presentation(pptx)
    if len(saved.slides) != 1:
        raise ValueError('Expected exactly one PowerPoint slide.')
    pptx_text = '\n'.join(s.text for s in saved.slides[0].shapes if s.has_text_frame)
    return {'png': str(png), 'pdf': str(pdf), 'pptx': str(pptx),
            'pages': 1, 'slides': 1, 'pdf_text': pdf_text, 'pptx_text': pptx_text}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output_prefix', type=Path)
    args = parser.parse_args()
    result = render(json.loads(args.input.read_text(encoding='utf-8-sig')), args.output_prefix)
    print(json.dumps({k: v for k, v in result.items() if not k.endswith('_text')}))

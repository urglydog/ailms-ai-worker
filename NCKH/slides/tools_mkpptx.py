import sys
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.oxml.ns import qn
from lxml import etree

D = sys.argv[1]  # slides dir
OUT = sys.argv[2]
P = lambda v: Emu(int(round(v * 9525)))
def C(h): return RGBColor.from_string(h.lstrip('#'))
NAVY, BLUE2, GOLD, RED, GREEN, INK, MUTE = '21409a', '3459b8', 'f6b21b', 'd32f2f', '2e7d32', '1d2433', '5b6477'
SOFT, GOLDBG, REDBG, GREENBG = 'eef2fb', 'fff8e6', 'fdeeee', 'eaf5ea'
FONT = 'Arial'

prs = Presentation()
prs.slide_width, prs.slide_height = P(1280), P(720)
BL = prs.slide_layouts[6]
TOTAL = 20

def runs_of(t):
    """t: str | list of (text, opts) ; '**x**' bold markup supported in str"""
    if isinstance(t, list): return t
    out = []
    parts = t.split('**')
    for i, p in enumerate(parts):
        if p: out.append((p, {'b': True} if i % 2 else {}))
    return out

def text(s, x, y, w, h, t, size=18, color=INK, bold=False, align='l', anchor='t', font=FONT,
         italic=False, lines=None, spacing=None, wrap=True, inset=0):
    tb = s.shapes.add_textbox(P(x), P(y), P(w), P(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    for side in ('left', 'right', 'top', 'bottom'):
        setattr(tf, 'margin_' + side, P(inset))
    tf.vertical_anchor = {'t': MSO_ANCHOR.TOP, 'm': MSO_ANCHOR.MIDDLE, 'b': MSO_ANCHOR.BOTTOM}[anchor]
    paras = lines if lines is not None else [t]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {'l': PP_ALIGN.LEFT, 'c': PP_ALIGN.CENTER, 'r': PP_ALIGN.RIGHT}[align]
        if spacing: p.space_after = Pt(spacing)
        for txt, o in runs_of(para):
            r = p.add_run(); r.text = txt
            f = r.font; f.name = o.get('font', font); f.size = Pt(o.get('size', size) * 0.75)
            f.bold = o.get('b', bold); f.italic = o.get('i', italic)
            f.color.rgb = C(o.get('c', color))
            if o.get('sub'): r.font._element.set('baseline', '-25000')
            if o.get('sup'): r.font._element.set('baseline', '30000')
    return tb

def box(s, x, y, w, h, fill=None, line=None, lw=1.5, radius=None, shape=None, dash=False, t=None, **kw):
    st = shape or (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE)
    sh = s.shapes.add_shape(st, P(x), P(y), P(w), P(h))
    if radius and st == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = min(0.5, radius / min(w, h))
    if fill: sh.fill.solid(); sh.fill.fore_color.rgb = C(fill)
    else: sh.fill.background()
    if line:
        sh.line.color.rgb = C(line); sh.line.width = Pt(lw)
        if dash:
            from pptx.enum.dml import MSO_LINE
            sh.line.dash_style = MSO_LINE.DASH
    else: sh.line.fill.background()
    sh.shadow.inherit = False
    tf = sh.text_frame
    tf.margin_left = tf.margin_right = P(kw.pop('pad', 8)); tf.margin_top = tf.margin_bottom = P(kw.pop('vpad', 4))
    tf.word_wrap = True
    if t is not None:
        anchor = kw.pop('anchor', 'm'); align = kw.pop('align', 'c')
        tf.vertical_anchor = {'t': MSO_ANCHOR.TOP, 'm': MSO_ANCHOR.MIDDLE, 'b': MSO_ANCHOR.BOTTOM}[anchor]
        lines = kw.pop('lines', None) or [t]
        size = kw.pop('size', 17); color = kw.pop('color', INK); bold = kw.pop('bold', False)
        sp = kw.pop('spacing', None)
        for i, para in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = {'l': PP_ALIGN.LEFT, 'c': PP_ALIGN.CENTER, 'r': PP_ALIGN.RIGHT}[align]
            if sp: p.space_after = Pt(sp)
            for txt, o in runs_of(para):
                r = p.add_run(); r.text = txt; f = r.font; f.name = FONT
                f.size = Pt(o.get('size', size) * .75); f.bold = o.get('b', bold); f.italic = o.get('i', False)
                f.color.rgb = C(o.get('c', color))
    return sh

def card(s, x, y, w, h, kind='blue', t=None, **kw):
    fill, bar = {'blue': (SOFT, NAVY), 'gold': (GOLDBG, GOLD), 'red': (REDBG, RED), 'green': (GREENBG, GREEN)}[kind]
    b = box(s, x, y, w, h, fill=fill, radius=8, t=t, align=kw.pop('align', 'l'), anchor=kw.pop('anchor', 'm'),
            pad=kw.pop('pad', 18), **kw)
    box(s, x, y, 6, h, fill=bar)
    return b

def arrow(s, x1, y1, x2, y2, color=NAVY, w=2, dash=False, head=True):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, P(x1), P(y1), P(x2), P(y2))
    c.line.color.rgb = C(color); c.line.width = Pt(w)
    ln = c.line._get_or_add_ln()
    if dash:
        d = etree.SubElement(ln, qn('a:prstDash')); d.set('val', 'dash')
    if head:
        t = etree.SubElement(ln, qn('a:tailEnd')); t.set('type', 'triangle'); t.set('w', 'med'); t.set('len', 'med')
    return c

def elbow(s, pts, color=NAVY, w=2, dash=False):
    for i in range(len(pts) - 1):
        arrow(s, *pts[i], *pts[i + 1], color=color, w=w, dash=dash, head=(i == len(pts) - 2))

def table(s, x, y, w, rows, cols=None, size=17, rowh=34, header=True, me=None, align=None, hsize=None, bold_first=False, fills=None, hrow=None):
    nr, nc = len(rows), len(rows[0])
    gt = s.shapes.add_table(nr, nc, P(x), P(y), P(w), P(rowh * nr))
    tb = gt.table
    tblPr = tb._tbl.tblPr
    # no style banding
    tblPr.set('bandRow', '0'); tblPr.set('firstRow', '1' if header else '0')
    sid = tblPr.find(qn('a:tableStyleId'))
    if sid is None: sid = etree.SubElement(tblPr, qn('a:tableStyleId'))
    sid.text = '{5940675A-B579-460E-94D1-54222C63F5DA}'  # No Style, Table Grid -> we override
    cols = cols or [1] * nc
    tot = sum(cols)
    for j, cw in enumerate(cols): tb.columns[j].width = P(w * cw / tot)
    for i, row in enumerate(rows):
        tb.rows[i].height = P(hrow if (header and i == 0 and hrow) else rowh)
        for j, val in enumerate(row):
            cell = tb.cell(i, j)
            cell.margin_left = cell.margin_right = P(8); cell.margin_top = cell.margin_bottom = P(3)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            a = (align[j] if align else ('l' if j == 0 else 'c'))
            p.alignment = {'l': PP_ALIGN.LEFT, 'c': PP_ALIGN.CENTER, 'r': PP_ALIGN.RIGHT}[a]
            hd = header and i == 0
            for txt, o in runs_of(val if isinstance(val, list) else str(val)):
                r = p.add_run(); r.text = txt; f = r.font; f.name = FONT
                f.size = Pt((o.get('size') or (hsize if hd and hsize else size)) * .75)
                f.bold = True if hd or (me is not None and i == me) or (bold_first and j == 0) else o.get('b', False)
                f.color.rgb = C('ffffff' if hd else o.get('c', INK))
            fill = NAVY if hd else ('fff3cf' if me is not None and i == me else (fills[i] if fills and fills[i] else 'ffffff'))
            cell.fill.solid(); cell.fill.fore_color.rgb = C(fill)
            # borders: bottom only
            tcPr = cell._tc.get_or_add_tcPr()
            for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
                ln = etree.SubElement(tcPr, qn(tag));
                if tag == 'a:lnB' and not hd:
                    ln.set('w', '9525'); sf = etree.SubElement(ln, qn('a:solidFill')); c = etree.SubElement(sf, qn('a:srgbClr')); c.set('val', 'd5dbe8')
                else:
                    ln.set('w', '0'); etree.SubElement(ln, qn('a:noFill'))
    return tb

def pic(s, path, x, y, w=None, h=None):
    return s.shapes.add_picture(path, P(x), P(y), P(w) if w else None, P(h) if h else None)

def content(n, title):
    s = prs.slides.add_slide(BL)
    box(s, 0, 0, 1280, 96, fill=NAVY)
    box(s, 0, 96, 1280, 3, fill='e0a72a')
    pic(s, f'{D}/assets/logo-khoa.png', 48, 23, h=50)
    box(s, 290, 24, 2, 48, fill='7f8fc4')
    text(s, 316, 0, 930, 96, title, size=29, color='ffffff', bold=True, anchor='m')
    box(s, 66, 665, 1148, 1, fill='d5dbe8')
    text(s, 66, 672, 800, 24, "SSRC-II'2026 · Lồng tiếng tự động với điều chỉnh tốc độ đọc thích ứng", size=13, color=MUTE)
    text(s, 1014, 672, 200, 24, f'{n} / {TOTAL}', size=13, color=MUTE, align='r')
    return s

def bullets(s, x, y, w, h, items, size=21, gap=8):
    tb = s.shapes.add_textbox(P(x), P(y), P(w), P(h)); tf = tb.text_frame; tf.word_wrap = True
    for side in ('left', 'right', 'top', 'bottom'): setattr(tf, 'margin_' + side, 0)
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        pPr = p._p.get_or_add_pPr(); pPr.set('marL', str(P(24))); pPr.set('indent', str(-P(24)))
        bu = etree.SubElement(pPr, qn('a:buClr')); c = etree.SubElement(bu, qn('a:srgbClr')); c.set('val', GOLD)
        etree.SubElement(pPr, qn('a:buFont')).set('typeface', 'Arial')
        etree.SubElement(pPr, qn('a:buChar')).set('char', '•')
        for txt, o in runs_of(it):
            r = p.add_run(); r.text = txt; f = r.font; f.name = FONT; f.size = Pt(size * .75)
            f.bold = o.get('b', False); f.color.rgb = C(o.get('c', NAVY if o.get('b') else INK))
    return tb

def dark_title_slide(bg, thanks=False):
    s = prs.slides.add_slide(BL)
    pic(s, bg, 0, 0, 1280, 720)
    pic(s, f'{D}/assets/iuh/logo-white.png', 47, 35, h=67)
    pic(s, f'{D}/assets/logo-70.png', 310, 32, h=72)
    return s

# ---------- 1. cover ----------
s = prs.slides.add_slide(BL); pic(s, f'{D}/assets/cover-hd.jpg', 0, 0, 1280, 720)

# ---------- 2. title ----------
s = dark_title_slide(f'{D}/assets/iuh/bg-title.jpg')
text(s, 84, 180, 1076, 30, "HỘI NGHỊ SSRC-II'2026 · TIỂU BAN KỸ THUẬT PHẦN MỀM", size=18, color='e8b84a', bold=True)
text(s, 84, 214, 1076, 120, 'Pipeline lồng tiếng tự động cho video bài giảng trực tuyến với cơ chế điều chỉnh tốc độ đọc thích ứng', size=40, color='ffffff', bold=True)
box(s, 84, 360, 84, 3, fill='e0a72a')
text(s, 84, 386, 900, 90, '', lines=['**Nguyễn Hữu Sang · Nguyễn Chí Thiện**', [('GVHD: ', {'c': 'c9d2f0'}), ('ThS. Nguyễn Thị Hoàng Khánh', {'b': True})]], size=22, color='ffffff', spacing=6)
box(s, 84, 652, 1112, 1, fill='5560b8')
text(s, 84, 660, 900, 24, "Hội nghị SSRC-II'2026 · TP. Hồ Chí Minh, 11/12/2026", size=14, color='c9d2f0')

# ---------- 3. agenda ----------
s = content(3, 'Nội dung trình bày')
items = [('01', 'Bối cảnh và vấn đề', 'Vì sao cần lồng tiếng, vì sao khó khớp thời lượng'), ('02', 'Khoảng trống nghiên cứu', 'Các hướng đã có và điểm còn thiếu'),
         ('03', 'Phương pháp điều phối hai tầng', 'Tầng lời nhắc, tầng hậu xử lý, xếp câu'), ('04', 'Thực nghiệm và kết quả', '4 bài giảng, 780 câu, 4 phương án, hệ thống thật'),
         ('05', 'Hạn chế và hướng phát triển', 'Những gì bài chưa đo, việc làm tiếp'), ('06', 'Kết luận', 'Tóm tắt đóng góp và con số chính')]
for k, (n, t, d) in enumerate(items):
    col, row = k // 3, k % 3
    x, y = 80 + col * 560, 170 + row * 150
    box(s, x, y, 520, 1, fill='d5dbe8')
    text(s, x + 18, y + 26, 80, 70, n, size=44, color='d9a21b', bold=True, font='Cambria', anchor='m')
    text(s, x + 98, y + 26, 420, 36, t, size=24, bold=True)
    text(s, x + 98, y + 62, 420, 28, d, size=17, color=MUTE)

# ---------- 4. context ----------
s = content(4, '01 · Bối cảnh: phụ đề chia đôi sự chú ý')
bullets(s, 70, 150, 590, 300, ['Phần lớn khóa học công nghệ chất lượng cao được giảng bằng **tiếng Anh**.',
    'Người học xem kèm phụ đề: mắt vừa đọc chữ, vừa theo dõi mã nguồn và thao tác màn hình.',
    'Lý thuyết học đa phương tiện: kênh thị giác bị quá tải → **tăng tải nhận thức**, giảm ghi nhớ.',
    'Lồng tiếng giải phóng kênh thị giác, nhưng **làm thủ công không thể mở rộng** cho hàng nghìn video.'], size=21, gap=10)
box(s, 720, 150, 490, 270, fill='2b2f38', radius=14)
box(s, 742, 172, 270, 175, fill='3a4050', radius=6, t=None)
text(s, 760, 186, 250, 100, '', lines=[[('def train(model):', {'c': '8fd18f'})], [('   loss = ...', {'c': 'cfd8ea'})], [('   opt.step()', {'c': 'cfd8ea'})]], size=16, font='Consolas')
box(s, 1065, 200, 95, 95, fill='6b7280', shape=MSO_SHAPE.OVAL)
box(s, 1065, 302, 95, 58, fill='6b7280', radius=14)
box(s, 752, 372, 426, 34, fill='111111', radius=4, t='"Now we call the optimizer step…"', size=17, color='ffffff')
text(s, 720, 440, 490, 34, 'Đọc phụ đề ⟷ Nhìn code', size=21, color='b03030', bold=True, align='c')
text(s, 720, 474, 490, 26, 'sự chú ý bị chia đôi', size=17, color=MUTE, align='c')
for k, (kind, t) in enumerate([('red', '**Phụ đề:** mắt đọc chữ + mắt nhìn màn hình → hai luồng thị giác tranh nhau.'),
                               ('green', '**Lồng tiếng:** tai nghe lời giảng, mắt dành trọn cho code và thao tác.'),
                               ('gold', '**Mục tiêu:** lồng tiếng **tự động**, tích hợp ngay trong LMS.')]):
    card(s, 66 + k * 388, 560, 370, 80, kind, t=t, size=17)

# ---------- 5. problem ----------
s = content(5, '01 · Vấn đề: bản lồng tiếng phải khớp thời lượng')
for k, (kind, t) in enumerate([('blue', 'Tự động hóa đã khả thi: **Nhận dạng → Dịch (LLM) → Giọng nói**'),
                               ('gold', 'Câu tiếng Việt thường **dài hơn** câu tiếng Anh → âm thanh **trễ dần** so với hình.'),
                               ('red', 'Đo thật: bài 15 phút ghép nối tiếp đơn giản trễ tới **96 giây** ở cuối.')]):
    card(s, 66 + k * 388, 120, 370, 82, kind, t=t, size=18)
X0, SC = 310, 42  # px per second
def tx(sec): return X0 + sec * SC
text(s, 70, 238, 220, 26, 'Tiếng gốc (EN)', size=15, color=MUTE, bold=True)
text(s, 70, 300, 230, 60, '', lines=[[('Lồng tiếng (VI)', {'b': True, 'c': MUTE, 'size': 15})], [('dịch không ràng buộc, đọc nối tiếp', {'size': 12, 'c': MUTE})]])
for a, b, lab in [(3.2, 6.0, 'Câu 1 · 2,8 s'), (6.2, 10.0, 'Câu 2 · 3,8 s'), (10.3, 15.0, 'Câu 3 · 4,7 s')]:
    box(s, tx(a), 236, tx(b) - tx(a) - 3, 32, fill='3a5bbf', radius=4, t=lab, size=14, color='ffffff')
for a, b, lab, f in [(3.2, 9.3, 'Câu 1 · 6,1 s', RED), (9.3, 14.6, 'Câu 2 · 5,3 s', 'e05656'), (14.6, 20.6, 'Câu 3 · 6,0 s', RED)]:
    box(s, tx(a), 304, tx(b) - tx(a), 32, fill=f, radius=4, t=lab, size=14, color='ffffff')
for a, b, lab in [(6.2, 9.3, 'trễ +3,2 s'), (10.3, 14.6, 'trễ +4,3 s'), (15.0, 20.6, 'kết thúc muộn +5,6 s')]:
    arrow(s, tx(a), 292, tx(b), 292, color=RED, w=2)
    text(s, tx(a), 270, tx(b) - tx(a), 20, lab, size=13, color=RED, bold=True, align='c')
    arrow(s, tx(a), 270, tx(a), 346, color=NAVY, w=0.75, dash=True, head=False)
box(s, X0, 350, 21 * SC, 1, fill='9aa3b5')
for sec in range(0, 22, 3):
    text(s, tx(sec) - 20, 354, 40, 18, f'{sec} s' if sec in (0, 21) else str(sec), size=12, color=MUTE, align='c')
text(s, 70, 384, 1140, 110, '', lines=[
    [('Câu 1 ', {'b': True}), ('(3,2–6,0 s) “Hi, I\'m Carrie-Anne and welcome to Crash Course Computer Science.”', {})],
    [('        → “Xin chào, tôi là Carrie-Anne và chào mừng các bạn đến với Crash Course Computer Science.”', {'c': 'b02a2a'})],
    [('Câu 2 ', {'b': True}), ('(6,2–10,0 s) “Over the last few episodes we\'ve talked a lot about the mechanics of how computers work,”', {})],
    [('        → “Trong vài tập vừa qua, chúng ta đã nói rất nhiều về cơ chế hoạt động của máy tính,”', {'c': 'b02a2a'})]], size=16, spacing=2)
text(s, 70, 510, 1140, 22, '3 câu đầu bài 1 trong thực nghiệm (dịch không ràng buộc, thời lượng đọc đo thật). Cả bài 15 phút ghép theo cách này trễ tới 96 s ở cuối.', size=14, color=MUTE)
card(s, 66, 560, 1148, 84, 'blue', t='**Câu hỏi nghiên cứu:** chỉ dùng dịch vụ AI có sẵn qua API (không huấn luyện lại mô hình), làm sao để bản lồng tiếng **khớp thời lượng**, với **ít lời gọi** và **đủ nhanh** cho một LMS thật?', size=19)

# ---------- 6. approaches ----------
s = content(6, '02 · Các hướng kiểm soát thời lượng đã có')
rows = [['Hướng tiếp cận', 'Cách làm', 'Huấn luyện', 'LLM qua API', 'Hậu xử lý', 'Trong LMS'],
        [[('Dịch đẳng cự (Isometric MT)\n', {'b': True}), ('Lakew và cộng sự, ICASSP 2022', {'size': 14, 'c': MUTE})], 'Huấn luyện mô hình dịch sao cho bản dịch có số ký tự xấp xỉ câu nguồn.', 'Có', 'Không', 'Không', 'Không'],
        [[('VideoDubber\n', {'b': True}), ('Wu và cộng sự, AAAI 2023', {'size': 14, 'c': MUTE})], 'Đưa thời lượng tiếng nói vào mô hình dịch, kiểm soát độ dài ở mức âm vị.', 'Có', 'Không', 'Không', 'Không'],
        [[('Dịch vụ lồng tiếng thương mại\n', {'b': True}), ('nền tảng video, dịch vụ trả phí', {'size': 14, 'c': MUTE})], 'Lồng tiếng tự động nhưng tách khỏi LMS, tính phí theo phút, không công bố thuật toán.', '–', '–', 'Đóng', 'Không'],
        ['Bài báo này', 'Điều phối dịch vụ có sẵn: lời nhắc + hậu xử lý âm thanh.', 'Không', 'Có', 'Có', 'Có']]
table(s, 66, 128, 1148, rows, cols=[2.3, 3.6, 1.1, 1.1, 1.1, 1.1], size=18, rowh=82, me=4, align='llcccc')
card(s, 66, 560, 560, 84, 'red', t='**Hạn chế chung:** hai hướng nghiên cứu phải **huấn luyện lại mô hình dịch** — không làm được khi LMS chỉ gọi LLM qua API.', size=17)
card(s, 654, 560, 560, 84, 'gold', t='**Thương mại:** đóng, tách rời hệ thống học tập, không có số liệu về số lời gọi hay thời gian xử lý.', size=17)

# ---------- 7. gap ----------
s = content(7, '02 · Khoảng trống nghiên cứu và đóng góp')
card(s, 66, 118, 1148, 66, 'blue', t='**Khoảng trống** = điều các nghiên cứu trước chưa trả lời: khi mọi thành phần (nhận dạng, LLM, giọng nói) đều là dịch vụ đóng gọi qua API, phối hợp chúng thế nào để bản lồng tiếng khớp thời lượng, ít lời gọi và đủ nhanh?', size=16)
box(s, 66, 200, 240, 140, fill='f4f6fb', line='9aa3b5', radius=10, t='', lines=['**Không sửa được mô hình**', [('chỉ điều khiển được:', {'size': 14, 'c': MUTE})], [('① lời nhắc gửi LLM', {'size': 14})], [('② thứ tự, số lời gọi', {'size': 14})], [('③ xử lý âm thanh sau', {'size': 14})]], size=16)
box(s, 360, 200, 430, 62, fill=GOLDBG, line=GOLD, radius=8, t='', lines=[[('TẦNG 1 · LỜI NHẮC (trước khi đọc)', {'b': True, 'c': 'b07800', 'size': 14})], [('Kèm mỗi câu: thời lượng gốc + số ký tự tối đa → bản dịch vừa khung ngay từ đầu', {'size': 13})]])
box(s, 360, 278, 430, 62, fill=REDBG, line=RED, radius=8, t='', lines=[[('TẦNG 2 · HẬU XỬ LÝ (sau khi đọc)', {'b': True, 'c': RED, 'size': 14})], [('Đo thời lượng thật → giữ / tăng tốc / rút gọn → sửa phần tầng 1 còn sót', {'size': 13})]])
arrow(s, 306, 270, 356, 231); arrow(s, 306, 270, 356, 309)
box(s, 850, 200, 364, 140, fill=NAVY, radius=10, t='', lines=[[('Điều phối thích ứng hai tầng', {'b': True, 'c': 'ffffff', 'size': 18})], [('“Thích ứng”: quyết định riêng cho từng câu dựa trên số đo thật', {'c': 'dbe3ff', 'size': 14})], [('Không huấn luyện mô hình mới', {'c': 'f6d27a', 'size': 13})]])
arrow(s, 790, 231, 846, 260); arrow(s, 790, 309, 846, 280)
rows = [['Kết quả điều phối (V4)', 'Độ dài', 'Số câu', "Đoạn 10'", 'LLM dịch', 'LLM rút gọn', 'Câu được rút gọn', 'Tổng hợp giọng (đọc đầu + đọc lại)'],
        ['Bài 1', '9,4 phút', '131', '1', '1', '2', '18', '131 + 27 = 158'],
        ['Bài 2', '13,6 phút', '185', '2', '2', '4', '83', '185 + 135 = 320'],
        ['Bài 3', '12,0 phút', '181', '2', '2', '4', '59', '181 + 86 = 267'],
        ['Bài 4 (giảng trên lớp)', '15,0 phút', '283', '2', '2', '3', '5', '283 + 6 = 289'],
        ['Tổng', '50 phút', '780', '7', '7', '13', '165', '780 + 254 = 1.034']]
table(s, 66, 360, 1148, rows, cols=[2.2, 1, .8, .8, .9, 1, 1.2, 2.1], size=16, hsize=14, rowh=40, hrow=48, me=5)
text(s, 66, 618, 1148, 40, 'Đọc lại nhiều hơn số câu rút gọn vì câu qua 2 vòng rút gọn được đọc lại 2 lần. LLM rút gọn: mỗi vòng 1 lời gọi cho cả lô, tối đa 2 vòng/đoạn.', size=13, color=MUTE)

# ---------- 8. pipeline ----------
s = content(8, '03 · Tổng quan pipeline')
k = 1148 / 1100
def q(x, y): return 66 + x * k, 125 + y * k
def B(x, y, w, h, fill, lines, line=None, color=INK, dash=False, shape=None):
    X, Y = q(x, y); return box(s, X, Y, w * k, h * k, fill=fill, line=line, radius=None if shape else 10, shape=shape, dash=dash, t='', lines=lines, color=color, size=17, lw=2)
def A(*pts, color=NAVY, dash=False):
    elbow(s, [q(*p) for p in pts], color=color, w=2.25, dash=dash)
B(570, 10, 230, 130, None, [''], line=GOLD, dash=True); text(s, *q(570, 14), 230 * k, 22, 'TẦNG 1 · LỜI NHẮC', size=15, color='b07800', bold=True, align='c')
B(130, 190, 960, 190, None, [''], line=GOLD, dash=True); text(s, *q(150, 194), 300, 22, 'TẦNG 2 · HẬU XỬ LÝ', size=15, color='b07800', bold=True)
B(0, 40, 150, 70, NAVY, [[('Video bài giảng', {'c': 'ffffff'})], [('tệp / YouTube', {'c': 'ffffff', 'size': 14})]])
B(185, 40, 160, 70, SOFT, ['Chia đoạn', [('10 phút, độc lập', {'size': 14})]], line=NAVY)
B(380, 40, 160, 70, SOFT, ['Nhận dạng', [('Whisper · mốc từ đầu', {'size': 14})]], line=NAVY)
B(590, 45, 190, 80, 'd9dee9', ['Dịch cả đoạn', [('1 lời gọi LLM · ngân sách thời lượng + giới hạn ký tự', {'size': 14})]])
B(850, 230, 210, 70, SOFT, ['Tổng hợp giọng nói', [('Azure TTS · 16 song song', {'size': 14})]], line=NAVY)
B(610, 225, 180, 80, 'd9dee9', ['R = T_tts/T', [('đo thật', {'size': 14})]], line=NAVY, shape=MSO_SHAPE.DIAMOND)
B(380, 225, 185, 80, 'd9dee9', ['Rút gọn theo lô', [('R > 1,3 · tối đa 2 vòng · khung ≥ 2 s', {'size': 14})]])
B(150, 225, 190, 80, 'd9dee9', ['Tăng tốc atempo', [('f = min(max(R,1), 1,3) · vượt → cảnh báo', {'size': 14})]])
B(0, 400, 300, 62, GREENBG, ['Xếp câu theo mốc tuyệt đối', [('+ ghép nhạc nền → MP3 / đoạn', {'size': 14})]], line=GREEN)
B(360, 400, 300, 62, NAVY, [[('Dual Player', {'c': 'ffffff'})], [('video tắt tiếng + âm thanh lồng', {'c': 'ffffff', 'size': 14})]])
A((150, 75), (183, 75)); A((345, 75), (378, 75)); A((540, 85), (588, 85))
A((780, 85), (955, 85), (955, 228)); A((850, 265), (792, 265)); A((610, 265), (567, 265), color='c0392b')
text(s, *q(575, 240), 40, 18, '>1,3', size=13, color='c0392b')
A((472, 305), (472, 345), (955, 345), (955, 302), color='c0392b', dash=True)
text(s, *q(600, 350), 260, 20, 'TTS lại câu đã rút gọn (k++)', size=14, color='c0392b', align='c')
A((380, 265), (342, 265)); A((245, 305), (245, 398)); A((300, 431), (358, 431))
A((1060, 250), (1080, 250), (1080, 150), (800, 115), color=MUTE, dash=True)
text(s, *q(880, 155), 200, 20, 'cập nhật tốc độ đọc ĉ_v', size=13, color=MUTE)
X, Y = q(760, 410); box(s, X, Y, 22, 16, fill='d9dee9'); text(s, X + 30, Y - 2, 260, 20, 'Khối đóng góp của nhóm', size=14, color=MUTE)

# ---------- 9. tier1 ----------
s = content(9, '03 · Tầng 1: dịch có ràng buộc thời lượng')
bullets(s, 70, 122, 560, 200, ['Dịch **cả đoạn trong một lời gọi** LLM → giữ ngữ cảnh, thuật ngữ nhất quán.',
    [('Mỗi câu kèm ', {}), ('giới hạn ký tự C', {'b': True}), ('i', {'sub': True, 'b': True}), (' (và số giây T', {}), ('i', {'sub': True}), (' của câu gốc).', {})],
    [('Tốc độ đọc ĉ', {}), ('v', {'sub': True}), (' (ký tự/giây) ', {}), ('đo từ chính giọng tổng hợp', {'b': True}), (', cập nhật dần: ĉ ← 0,7·ĉ + 0,3·c', {}), ('mới', {'sub': True}), ('.', {})]], size=19, gap=8)
box(s, 70, 318, 560, 52, fill='ffffff', line=BLUE2, lw=1.5, dash=True, radius=10, t=[('C', {}), ('i', {'sub': True}), (' = ⌊ ĉ', {}), ('v', {'sub': True}), (' · T', {}), ('i', {'sub': True}), (' · ρ ⌋ ,   ρ = 1,15', {})], size=24)
for sh in s.shapes: pass
card(s, 70, 384, 560, 74, 'gold', t='**ρ = 1,15:** cho phép bản dịch đọc lâu hơn câu gốc **khoảng 15%** (tính theo thời lượng âm thanh, không phải số ký tự tiếng Anh).', size=16)
text(s, 660, 120, 560, 50, '', lines=[[('Ví dụ thật (bài 1, câu gốc dài 3,84 s)', {'size': 14, 'c': MUTE})], [('“In response, Joseph Marie Jacquard developed a programmable textile loom,”', {'size': 15, 'i': True})]])
rows = [['Lời nhắc', 'Bản dịch', 'Ký tự', 'Đọc', 'R'],
        ['Không ràng buộc', 'Để giải quyết vấn đề đó, Joseph Marie Jacquard đã phát triển một máy dệt dệt may có thể lập trình được,', '103', '6,41 s', [('1,67', {'c': RED, 'b': True})]],
        [[('Chỉ kèm số giây\n', {}), ('LLM tự ước lượng độ dài', {'size': 12, 'c': MUTE})], 'Để giải quyết, Joseph Marie Jacquard đã phát minh ra máy dệt lập trình được,', '76', '5,04 s', [('1,31', {'c': RED, 'b': True})]],
        ['Kèm “≤ 50 ký tự”', 'Vì thế, Jacquard đã tạo ra khung dệt lập trình được,', '52', '3,92 s', [('1,02', {'c': GREEN, 'b': True})]]]
table(s, 660, 176, 554, rows, cols=[1.5, 3.6, .7, .9, .7], size=14, hsize=14, rowh=66, hrow=36, me=3)
text(s, 660, 420, 554, 22, 'R = thời lượng đọc / thời lượng gốc. R = 1,02 → chỉ cần tăng tốc 2%.', size=13, color=MUTE)
card(s, 66, 478, 1148, 166, 'blue', t='', lines=[
    [('Cách tính C:  ', {'b': True, 'c': NAVY}), ('giọng đọc đo được ĉ', {}), ('v', {'sub': True}), (' = 11,48 ký tự/giây, câu gốc T = 3,84 s', {})],
    [('C = ⌊11,48 × 3,84 × 1,15⌋ = ', {'size': 26, 'font': 'Cambria'}), ('50 ký tự', {'size': 26, 'b': True, 'c': NAVY})],
    [('Gửi LLM đúng con số 50 (đã gồm 15%). LLM trả 52: giới hạn là yêu cầu, không bảo đảm tuyệt đối.', {'size': 15, 'c': MUTE})]], size=19, spacing=6)

# ---------- 10. tier2 ----------
s = content(10, '03 · Tầng 2: điều chỉnh tốc độ đọc thích ứng')
box(s, 320, 116, 640, 50, fill='ffffff', line=BLUE2, dash=True, radius=10, t=[('R', {}), ('i', {'sub': True}), (' = T', {}), ('i', {'sub': True}), ('tts', {'sup': True}), (' / T', {}), ('i', {'sub': True}), ('    (thời lượng đọc / thời lượng gốc)', {'size': 17, 'c': MUTE})], size=26)
for k_, (kind, h, t) in enumerate([('green', 'R ≤ 1,0', 'Giữ nguyên. Phần thiếu là khoảng lặng.'),
                                   ('blue', '1,0 < R ≤ 1,3', 'Tăng tốc trên tệp bằng **FFmpeg atempo**, giữ cao độ. **Không gọi lại TTS.**'),
                                   ('red', 'R > 1,3', 'Gom câu vượt ngưỡng của đoạn → **1 lời gọi rút gọn** mỗi vòng, tối đa **2 vòng**, rồi tăng tốc.')]):
    col = {'green': GREEN, 'blue': NAVY, 'red': RED}[kind]
    card(s, 66 + k_ * 388, 182, 370, 118, kind, t='', lines=[[(h, {'b': True, 'c': col, 'size': 24})], t], size=19, anchor='t', vpad=12)
text(s, 66, 312, 1148, 50, '• Câu có khung < **2 giây** không rút gọn; vẫn vượt ngưỡng thì tăng tối đa **+30%** và ghi cảnh báo.   • TTS lỗi → thử lại 3 lần → chạy lại đoạn → giữ tiếng gốc.', size=17)
rows = [['Câu thật (bài 1)', 'Khung', 'Bản dịch đọc lần đầu', 'R', 'Xử lý', 'File sau xử lý (đo thật)'],
        ['“…getting the program to run could take upwards of three weeks.”', '3,46 s', 'để chạy được có thể tốn tới ba tuần.', [('0,92', {'b': True, 'c': GREEN})], 'Giữ nguyên, phần thiếu là khoảng lặng', '3,17 s'],
        ['“But this was labor intensive, which made pattern fabrics expensive.”', '2,96 s', 'Việc này tốn công, khiến vải có hình rất đắt.', [('1,20', {'b': True, 'c': NAVY})], 'atempo ×1,20, không đọc lại', '2,94 s'],
        ['“Hi, I\'m Carrie-Anne and welcome to Crash Course Computer Science.”', '2,78 s', [('Chào, tôi là Carrie-Anne, mừng bạn đến với Khoa học Máy tính. ', {}), ('(4,93 s)', {'c': MUTE, 'size': 13})], [('1,77', {'b': True, 'c': RED})], 'Rút gọn → “Tôi là Carrie-Anne, chào mừng bạn.” → đọc lại R 1,18 → atempo ×1,18', '2,75 s']]
table(s, 66, 368, 1148, rows, cols=[2.6, .8, 2.4, .6, 2.6, 1.1], size=15, hsize=14, rowh=70, hrow=40, align='lclcll')
text(s, 66, 626, 1148, 22, 'Dữ liệu thật từ thực nghiệm V4 (bài 1). Cả ba file đều không dài hơn khung gốc; atempo làm tròn nên ngắn hơn khung vài phần trăm giây.', size=13, color=MUTE)

# ---------- 11. placement ----------
s = content(11, '03 · Xếp câu theo mốc tuyệt đối và vận hành')
box(s, 66, 118, 690, 48, fill='ffffff', line=BLUE2, dash=True, radius=10, t=[('o', {}), ('i', {'sub': True}), (' = max( b', {}), ('i', {'sub': True}), (' , o', {}), ('i−1', {'sub': True}), (' + d', {}), ('i−1', {'sub': True}), (' )', {})], size=26)
table(s, 66, 176, 690, [['Ký hiệu', 'Nghĩa'], ['oᵢ', 'thời điểm **bắt đầu phát** câu lồng tiếng thứ i'], ['bᵢ', 'mốc bắt đầu của câu gốc thứ i (từ Whisper)'], ['oᵢ₋₁ + dᵢ₋₁', 'lúc câu trước **đọc xong** (d = thời lượng sau tăng tốc)']], cols=[1, 4], size=16, rowh=34, align='cl')
text(s, 66, 316, 690, 44, 'Câu trước xong sớm → phát **đúng mốc gốc**; chưa xong → phát ngay sau, phần tràn chỉ lấn vào khoảng lặng.', size=16)
text(s, 790, 118, 424, 30, 'Vận hành trong LMS', size=20, color=NAVY, bold=True)
for k_, t in enumerate(['Đoạn 10 phút xử lý **theo dây chuyền** → nghe được đoạn đầu sớm.', 'Đoạn lỗi: thử lại 3 lần, rồi **giữ tiếng gốc** riêng đoạn đó.', 'Mỗi cặp (bài giảng, ngôn ngữ) lồng tiếng **một lần**, mọi học viên dùng chung.']):
    card(s, 790, 156 + k_ * 66, 424, 58, 'blue', t=t, size=15)
X0, SC = 250, 78
def tx(sec): return X0 + sec * SC
text(s, 66, 384, 180, 26, 'Tiếng gốc', size=14, color=MUTE, bold=True)
text(s, 66, 432, 180, 40, '', lines=[[('Lặng cố định', {'b': True, 'c': RED, 'size': 14})], [('(truyền thống)', {'size': 12, 'c': MUTE})]])
text(s, 66, 494, 180, 26, 'Mốc tuyệt đối', size=14, color=GREEN, bold=True)
for a, b, l in [(0, 2.5, 'Câu 1 · 0–2,5 s'), (3.0, 5.5, 'Câu 2 · 3,0–5,5 s'), (8.0, 10.0, 'Câu 3 · 8,0–10,0 s')]:
    box(s, tx(a), 382, tx(b) - tx(a) - 2, 28, fill='3a5bbf', radius=4, t=l, size=13, color='ffffff')
for a, b, l in [(0, 3.5, '0–3,5 s'), (4.0, 7.4, '4,0–7,4 s'), (9.9, 11.9, '9,9–11,9 s')]:
    box(s, tx(a), 436, tx(b) - tx(a) - 2, 28, fill=RED, radius=4, t=l, size=13, color='ffffff')
text(s, tx(3.5), 466, 120, 18, '+ lặng 0,5', size=12, color=RED); text(s, tx(7.4), 466, 120, 18, '+ lặng 2,5', size=12, color=RED)
text(s, tx(4.0), 412, 150, 20, 'trễ +1,0 s', size=13, color=RED, bold=True); text(s, tx(9.9), 412, 220, 20, 'trễ +1,9 s (cộng dồn)', size=13, color=RED, bold=True)
for a, b, l in [(0, 3.5, '0–3,5 s'), (3.5, 6.9, '3,5–6,9 s'), (8.0, 10.0, '8,0–10,0 s')]:
    box(s, tx(a), 492, tx(b) - tx(a) - 2, 28, fill=GREEN, radius=4, t=l, size=13, color='ffffff')
text(s, tx(1.2), 524, 430, 20, 'o₂ = max(3,0 ; 0+3,5) = 3,5 → trễ +0,5 s', size=13, color=GREEN)
text(s, tx(6.6), 524, 420, 20, 'o₃ = max(8,0 ; 3,5+3,4) = 8,0 → đúng mốc', size=13, color=GREEN, bold=True)
box(s, X0, 552, 12 * SC, 1, fill='9aa3b5')
for sec in range(0, 13):
    text(s, tx(sec) - 20, 556, 40, 18, f'{sec} s' if sec in (0, 12) else str(sec), size=12, color=MUTE, align='c')
text(s, 66, 590, 1148, 40, 'Minh họa: bản lồng tiếng câu 1 dài 3,5 s, câu 2 dài 3,4 s, câu 3 dài 2,0 s. “Lặng cố định” = chèn trước mỗi câu đúng khoảng lặng của bản gốc.', size=14, color=MUTE)

# ---------- 12. setup ----------
s = content(12, '04 · Thiết lập thực nghiệm')
text(s, 70, 120, 560, 30, 'Dữ liệu', size=22, color=NAVY, bold=True)
bullets(s, 70, 156, 560, 90, ['**4** bài giảng CNTT tiếng Anh (9,4 / 13,6 / 12,0 / 15,0 phút), **780** câu.', 'Dịch Anh → Việt, cùng một giọng đọc.'], size=19)
text(s, 70, 262, 560, 30, 'Bốn phương án so sánh', size=22, color=NAVY, bold=True)
table(s, 70, 300, 560, [['PA', 'Cấu hình (mỗi PA thêm một bước)'], ['V1', 'Dịch không ràng buộc, đọc nguyên'], ['V2', '+ Kèm số giây của câu gốc trong lời nhắc'], ['V3', '+ Giới hạn ký tự C, tăng tốc atempo ≤ 30%'], ['V4', '+ Rút gọn theo lô (đề xuất, đầy đủ)']], cols=[1, 7], size=17, rowh=46, me=4, align='cl')
text(s, 680, 120, 530, 30, 'Công cụ', size=22, color=NAVY, bold=True)
bullets(s, 680, 156, 530, 150, ['Whisper large-v3-turbo (nhận dạng)', 'Gemini 3.6 Flash (dịch, rút gọn)', 'Azure Speech TTS (giọng đọc)', 'FFmpeg atempo (tăng tốc)'], size=19, gap=4)
text(s, 680, 300, 530, 30, 'Độ đo', size=22, color=NAVY, bold=True)
table(s, 680, 338, 534, [['Δ̄ (giây)', 'độ lệch TB giữa thời lượng câu lồng tiếng và câu gốc'], ['Tràn (%)', '% câu sau xử lý vẫn dài hơn khung gốc'], ['R > 1,3 (%)', '% câu sau xử lý vẫn dài hơn khung quá 30%'], ['Trễ', 'lệch giữa lúc phát câu lồng tiếng và mốc gốc'], ['LLM / TTS', 'số lời gọi dịch–rút gọn / số lần đọc giọng']], cols=[1.2, 3.8], size=15, rowh=50, header=False, bold_first=True, align='ll')

# ---------- 13. verification ----------
s = content(13, '04 · Kiểm chứng phần khớp thời lượng trên 780 câu thật')
W3 = 370
cards = [('① Xếp câu lên trục thời gian', 'Câu phát lệch bao nhiêu so với mốc gốc?',
          [['Độ lệch', 'Số câu', '%'], ['đúng mốc (< 0,05 s)', '385', '49,4'], ['0,05 – 0,5 s', '227', '29,1'], ['0,5 – 1 s', '84', '10,8'], ['1 – 2 s', '46', '5,9'], ['> 2 s', '38', '4,9'], ['Tổng', '780', '100']], [2.2, 1, 1], '→ 89% câu lệch dưới 1 s'),
         ('② Điều chỉnh tốc độ theo R', 'R đo ở lần đọc đầu → xử lý → kết quả',
          [['Lần đọc đầu', 'Số câu', 'Xử lý'], ['R ≤ 1', '176', 'giữ nguyên'], ['1 < R ≤ 1,3', '229', 'tăng tốc'], ['R > 1,3, câu ≥ 2 s', '165', 'rút gọn + tăng tốc'], ['R > 1,3, câu < 2 s', '210', 'tăng tốc tối đa 30%'], ['Còn dài hơn khung', '237', '206 câu ngắn + 31 câu đã rút gọn']], [1.6, .8, 1.8], '→ Câu ngắn < 2 s là nguồn tràn chính'),
         ('③ Ghép câu → đoạn → cả bài', '780 câu → 7 đoạn → 4 file. Có dài đúng bằng video?',
          [['Bài', 'Video (s)', 'Sau ghép (s)', 'Chênh'], ['1', '566,0', '566,00', '0,00'], ['2', '815,1', '815,08', '−0,02'], ['3', '718,0', '718,08', '+0,08'], ['4', '900,0', '900,08', '+0,08']], [.6, 1.1, 1.3, .9], '→ Cả 4 bài chênh ≤ 0,1 s')]
for i, (h, q_, rows, cw, kl) in enumerate(cards):
    x = 66 + i * 389
    box(s, x, 116, W3, 424, fill=SOFT, radius=8); box(s, x, 116, 6, 424, fill=NAVY)
    text(s, x + 18, 124, W3 - 30, 28, h, size=20, color=NAVY, bold=True)
    text(s, x + 18, 154, W3 - 30, 22, q_, size=14, color=MUTE)
    table(s, x + 16, 182, W3 - 30, rows, cols=cw, size=15, hsize=14, rowh=40, me=len(rows) - 1)
    text(s, x + 18, 504, W3 - 30, 26, kl, size=15, color=GREEN, bold=True)
card(s, 66, 552, 560, 96, 'gold', t='**Câu < 2 s vẫn tràn?** Ví dụ “needed to be run.” dài 1,02 s → “Rất bất tiện.” đọc 1,47 s dù đã tăng tốc 30%. Câu quá ngắn rút gọn cũng không vừa → phần dư lấn vào khoảng lặng sau.', size=15)
card(s, 654, 552, 560, 96, 'blue', t='**Tăng tốc cả đoạn** (lưới an toàn): nếu sau khi xếp câu mà đoạn 10 phút vẫn dài hơn video thì tăng tốc cả đoạn tối đa ×1,15. Thực tế chỉ cần **×1,002**.', size=15)

# ---------- 14. results ----------
s = content(14, '04 · Kết quả: độ khớp thời lượng từng câu')
cd = CategoryChartData(); cd.categories = ['V1', 'V2', 'V3', 'V4']; cd.add_series('Δ̄ (giây)', (1.89, 1.25, 0.29, 0.19))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, P(66), P(116), P(560), P(400), cd); ch = gf.chart
ch.has_legend = False; ch.has_title = True; ch.chart_title.text_frame.text = 'Độ lệch trung bình Δ̄ (giây)'
tp = ch.chart_title.text_frame.paragraphs[0]; tp.runs[0].font.size = Pt(12); tp.runs[0].font.color.rgb = C(MUTE); tp.runs[0].font.bold = False
pl = ch.plots[0]; pl.gap_width = 60; pl.has_data_labels = True
dl = pl.data_labels; dl.number_format = '0.00'; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END; dl.font.size = Pt(14); dl.font.bold = True
for i, col in enumerate(['8a9ad0', '6f84c6', NAVY, GOLD]):
    pt = pl.series[0].points[i]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = C(col)
ch.value_axis.visible = False; ch.value_axis.has_major_gridlines = False
ch.category_axis.tick_labels.font.size = Pt(13)
rows = [['PA', 'Tràn (%)', 'R>1,3 (%)', 'LLM', 'TTS'], ['V1', '96,9', '82,8', '7', '780'], ['V2', '90,5', '63,7', '7', '780'], ['V3', '46,5', '23,2', '7', '780'], ['V4', '30,4', '19,6', '20', '1.034']]
table(s, 650, 120, 564, rows, size=17, rowh=40, me=4)
box(s, 650, 336, 564, 176, fill='f7f9fd', radius=8, line='d5dbe8', lw=.75)
text(s, 666, 346, 250, 160, '', lines=['**V1**: dịch tự do', '**V2**: + số giây câu gốc', '**V3**: + giới hạn ký tự, tăng tốc', '**V4**: + rút gọn theo lô'], size=15, spacing=4)
text(s, 916, 346, 290, 160, '', lines=['**Δ̄**: lệch thời lượng TB mỗi câu', '**Tràn**: % câu vẫn dài hơn khung', '**R>1,3**: % câu sau xử lý vẫn dài quá 30%', '**LLM** lời gọi · **TTS** lần đọc giọng'], size=15, spacing=4)
for i, (kind, a, b) in enumerate([('blue', 'V1→V2 · ngân sách', '−34%'), ('blue', 'V2→V3 · ký tự + atempo', '−77%'), ('gold', 'V3→V4 · rút gọn lô', '−36%'), ('green', 'Tràn khung', '96,9→30,4%')]):
    card(s, 66 + i * 289, 540, 274, 104, kind, t='', lines=[[(a, {'size': 15, 'c': MUTE})], [(b, {'size': 34, 'b': True, 'c': NAVY if kind != 'green' else GREEN})]], anchor='m')

# ---------- 15. timeline delay ----------
s = content(15, '04 · Kết quả: độ trễ trên toàn bài')
card(s, 66, 116, 560, 110, 'red', t='', lines=[[('V2 · không điều chỉnh tốc độ', {'size': 15, 'c': MUTE})], [('14,88 s', {'size': 44, 'b': True, 'c': RED})], [('trễ trung bình · muộn nhất 58,1 s', {'size': 14, 'c': MUTE})]], align='c')
card(s, 654, 116, 560, 110, 'green', t='', lines=[[('V4 · phương án đề xuất', {'size': 15, 'c': MUTE})], [('0,40 s', {'size': 44, 'b': True, 'c': GREEN})], [('trễ trung bình · P95 = 1,98 s', {'size': 14, 'c': MUTE})]], align='c')
table(s, 66, 244, 1148, [['PA', 'Chênh tổng (s)', 'TB (s)', 'P95 (s)', 'Max (s)', 'Câu lệch > 1 s'], ['V2', '−0,02 … 0,08', '14,88', '44,24', '58,08', '93,1%'], ['V4', '−0,02 … 0,08', '0,40', '1,98', '6,41', '10,8%']], size=17, rowh=40, me=2)
bullets(s, 70, 374, 1140, 70, ['Tổng thời lượng bằng video gốc ở cả hai; nhưng V2 phải cắt tới **93,4 s** cuối mỗi đoạn.', 'Xếp theo mốc tuyệt đối là **cần nhưng chưa đủ** — phải kết hợp giới hạn độ dài, tăng tốc, rút gọn.'], size=17, gap=4)
text(s, 66, 454, 140, 24, 'Câu lệch > 1 s', size=14, color=MUTE)
box(s, 210, 454, 1000 * .931, 24, fill=RED, t='93,1% (V2)', size=13, color='ffffff', align='r', bold=True)
box(s, 210, 484, 1000 * .108, 24, fill=GREEN); text(s, 210 + 112, 484, 200, 24, '10,8% (V4)', size=13, color=GREEN, bold=True, anchor='m')
text(s, 210, 510, 600, 20, 'Thanh dài tối đa = 100% số câu (780 câu, 4 bài)', size=12, color=MUTE)
card(s, 66, 548, 560, 96, 'blue', t='', lines=['**Trễ** = |lúc phát câu lồng tiếng − mốc gốc|', '**TB**: trung bình · **Max**: câu trễ nhất', '**P95**: 95% số câu trễ không quá giá trị này'], size=14, spacing=2)
card(s, 654, 548, 560, 96, 'blue', t='', lines=['**Chênh tổng** = độ dài file ghép − độ dài video', 'Cả hai PA đều xếp theo mốc tuyệt đối', 'V2 không tăng tốc, không rút gọn'], size=14, spacing=2)

# ---------- 16. operations ----------
s = content(16, '04 · Kết quả: vận hành trên hệ thống thật')
for i, (a, b, c_) in enumerate([('16,2 s', 'xử lý / phút video', '(14,5 – 19,3 s)'), ('~3 phút', 'tới khi nghe được đoạn đầu', '(148 – 181 s)'), ('20', 'lời gọi LLM cho 4 bài', '(7 dịch + 13 rút gọn)'), ('1.034', 'lần tổng hợp giọng nói', '(780 câu)')]):
    card(s, 66 + i * 289, 118, 274, 130, 'blue', t='', lines=[[(a, {'size': 42, 'b': True, 'c': NAVY})], [(b, {'size': 15})], [(c_, {'size': 13, 'c': MUTE})]], align='c')
table(s, 66, 270, 1148, [['Bài', 'Dài (s)', 'Đoạn', 'Hoàn tất (s)', 's / phút', 'Nghe được 10 phút đầu (s)'], ['Bài 1', '566', '1', '181,8', '19,3', '181,4'], ['Bài 2', '815', '2', '223,7', '16,5', '173,9'], ['Bài 3', '718', '2', '173,1', '14,5', '148,0'], ['Bài 4', '900', '2', '220,1', '14,7', '170,3']], size=18, rowh=46)
text(s, 66, 520, 1148, 130, '', lines=[[('Hoàn tất', {'b': True}), (': từ lúc tạo tác vụ đến khi xong cả bài · ', {}), ('s/phút', {'b': True}), (': giây xử lý cho mỗi phút video · ', {}), ('Nghe được 10 phút đầu', {'b': True}), (': thời gian từ lúc tạo tác vụ đến khi đoạn đầu sẵn sàng.', {})],
    [('TB 16,2 s/phút ≈ nhanh 3,7 lần thời gian xem video.', {'b': True, 'c': NAVY})],
    [('Lần lồng tiếng đầu (đủ nhận dạng + tách nhạc nền), máy chủ 2 vCPU dùng chung; 4/4 tác vụ thành công, không thử lại.', {'c': MUTE})]], size=16, spacing=6)

# ---------- 17. fidelity ----------
s = content(17, '04 · Kết quả: độ bảo toàn ý khi rút gọn')
box(s, 66, 120, 1148 * .66, 44, fill=GREEN, t='66%', size=20, bold=True, color='ffffff')
box(s, 66 + 1148 * .66, 120, 1148 * .30, 44, fill=GOLD, t='30%', size=20, bold=True, color='ffffff')
box(s, 66 + 1148 * .96, 120, 1148 * .04, 44, fill=RED, t='4%', size=15, bold=True, color='ffffff', pad=0)
rows = [['Điểm', 'Quy tắc chấm', 'Câu gốc', 'Trước rút gọn', 'Sau rút gọn'],
        [[('2', {'b': True, 'c': GREEN, 'size': 20})], 'Chỉ bỏ từ đệm / thay từ đồng nghĩa', 'Fortunately, by the late 1940s and into the 50s, electronic memory was becoming feasible.', 'Đến cuối 1940 - 1950, bộ nhớ điện tử xuất hiện.', 'Cuối 1940 - 1950, bộ nhớ điện tử xuất hiện.'],
        [[('1', {'b': True, 'c': 'b07800', 'size': 20})], 'Mất một chi tiết có nội dung, ý chính còn đúng', 'over memory. As you might imagine, this would get really confusing for programmers to keep', 'khắp bộ nhớ. Như bạn hình dung, việc theo dõi này rất rối cho lập trình viên.', [('khắp bộ nhớ. Việc theo dõi này rất rối. ', {}), ('(mất “cho lập trình viên”)', {'c': RED, 'size': 13})]],
        [[('0', {'b': True, 'c': RED, 'size': 20})], 'Mất / đổi ý chính, hoặc câu cụt', 'computers. With enough computer memory, you could store not only the program you wanted', 'lưu chương trình. Bộ nhớ đủ lớn giúp lưu', [('lưu lệnh. Bộ nhớ đủ lớn ', {}), ('(“chương trình” → “lệnh”, mất “giúp lưu”: câu cụt)', {'c': RED, 'size': 13})]]]
table(s, 66, 180, 1148, rows, cols=[.6, 1.8, 2.6, 2.3, 2.3], size=15, hsize=15, rowh=104, hrow=40, align='cllll')
card(s, 66, 556, 1148, 92, 'blue', t='', lines=[[('50 câu ngẫu nhiên', {'b': True, 'c': NAVY}), (' trong 165 câu rút gọn (V4) · điểm TB ', {}), ('1,62 / 2', {'b': True}), (' · điểm 0: 2 câu (4%)', {})],
    [('2 người chấm độc lập trùng 52% (Gwet AC1 = 0,38) → thống nhất quy tắc rồi cho điểm cuối. ', {}), ('Pipeline chưa có kiểm tra ngữ nghĩa tự động.', {'c': RED})],
    [('Ví dụ thật từ mẫu đã chấm; câu cắt theo đoạn nhận dạng nên có thể bắt đầu/kết thúc giữa câu.', {'size': 13, 'c': MUTE})]], size=16, spacing=3)

# ---------- 18. limitations ----------
s = content(18, '05 · Hạn chế và hướng phát triển')
text(s, 66, 116, 560, 30, 'Hạn chế', size=22, color=RED, bold=True)
for i, t in enumerate(['Chưa đánh giá cảm nhận người nghe (MOS); ngưỡng +30% chọn theo kinh nghiệm.', 'Dữ liệu nhỏ: 4 bài, Anh → Việt; mỗi phương án chạy 1 lần (V4 chạy lại: 0,194 s).', 'Chưa đo chất lượng bản dịch (COMET hoặc người chấm).', 'Giọng tổng hợp có sẵn, chưa giữ âm sắc giảng viên.']):
    card(s, 66, 154 + i * 82, 560, 70, 'red', t=t, size=17)
text(s, 654, 116, 560, 30, 'Hướng phát triển', size=22, color=GREEN, bold=True)
for i, t in enumerate(['Khảo sát **MOS** với nhóm người nghe độc lập.', 'Bước **kiểm tra ngữ nghĩa** tự động sau rút gọn.', '**Gộp câu rất ngắn** với câu kề trước khi dịch.', 'Nhân bản giọng giảng viên; mở rộng lĩnh vực, cặp ngôn ngữ.']):
    card(s, 654, 154 + i * 82, 560, 70, 'green', t=t, size=17)
box(s, 66, 498, 1148, 146, fill=GOLDBG, radius=8); box(s, 66, 498, 6, 146, fill=GOLD)
text(s, 90, 510, 380, 120, '', lines=[[('Trường hợp khó nhất:', {'b': True})], 'bài giảng trên lớp 15 phút — ít lời thoại, nhiều câu ngắn.'], size=17, anchor='m')
for i, (a, b) in enumerate([('0,68 s', 'trễ trung bình'), ('21,6%', 'câu lệch > 1 s'), ('45%', 'câu vẫn R > 1,3')]):
    text(s, 480 + i * 200, 516, 190, 110, '', lines=[[(a, {'size': 40, 'b': True, 'c': RED})], [(b, {'size': 14, 'c': MUTE})]], align='c', anchor='m')
text(s, 1080, 516, 130, 110, '3 bài còn lại: trễ TB 0,11–0,30 s', size=14, color=MUTE, anchor='m')

# ---------- 19. conclusion ----------
s = content(19, '06 · Kết luận')
text(s, 90, 140, 1100, 90, 'Chỉ bằng **điều phối hợp lý các dịch vụ AI có sẵn** ở tầng lời nhắc và tầng hậu xử lý, **không huấn luyện mô hình**:', size=24, align='c', anchor='m')
for i, (a, b) in enumerate([('1,89 → 0,19 s', 'độ lệch thời lượng mỗi câu'), ('0,40 s', 'độ trễ trung bình toàn bài'), ('16 s/phút', 'thời gian xử lý trên LMS thật')]):
    card(s, 66 + i * 388, 260, 370, 170, 'blue', t='', lines=[[(a, {'size': 48, 'b': True, 'c': NAVY})], [(b, {'size': 16, 'c': MUTE})]], align='c')
for i, (kind, a, b) in enumerate([('gold', 'Tầng 1', 'giới hạn ký tự theo tốc độ đọc'), ('red', 'Tầng 2', 'đo R · tăng tốc · rút gọn theo lô'), ('blue', 'Xếp câu', 'theo mốc tuyệt đối'), ('green', 'Vận hành', 'trong nền tảng LinguaLearn')]):
    x = 66 + i * 296
    card(s, x, 480, 250, 150, kind, t='', lines=[[(a, {'size': 22, 'b': True})], [(b, {'size': 16})]], align='c')
    if i < 3: arrow(s, x + 254, 555, x + 292, 555, w=2.5)

# ---------- 20. thanks ----------
s = dark_title_slide(f'{D}/assets/iuh/bg-thanks.jpg', True)
text(s, 84, 250, 900, 100, 'Xin cảm ơn!', size=72, color='ffffff', bold=True)
box(s, 84, 380, 84, 3, fill='e0a72a')
text(s, 84, 406, 1000, 40, 'Rất mong nhận được câu hỏi và góp ý của quý thầy cô', size=26, color='e6eaf7')
box(s, 84, 652, 1112, 1, fill='5560b8')
text(s, 84, 660, 1000, 24, 'Nguyễn Hữu Sang · Nguyễn Chí Thiện — Khoa CNTT, Trường ĐH Công nghiệp TP.HCM', size=14, color='c9d2f0')

prs.save(OUT); print('saved', len(prs.slides))

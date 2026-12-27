"""External dashboards provide JSON or an image, never executable code."""
import io
import json
import math
import re
from functools import lru_cache

from board_schema import validate, weather_condition
from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZE = (250, 122)

# 所有布局共用的网格。位置只取决于条目数和字符数，不取决于数字本身，
# 所以数据变化时只有对应区域的像素改变，适合局部刷新。
LEFT, RIGHT = 8, 241        # 首末可用像素
WIDTH = RIGHT - LEFT + 1
RULE, BOTTOM = 23, 121      # 标题分隔线，屏幕最后一行
FONTS = "/System/Library/Fonts/"
CJK, UNICODE = "STHeiti Medium.ttc", "Supplemental/Arial Unicode.ttf"
HEAVY = "Hiragino Sans GB.ttc"   # 粗体汉字，小于 15px 会糊
PLAIN, BOLD = "Supplemental/Arial.ttf", "Supplemental/Arial Bold.ttf"


# ---- 文字 ----

@lru_cache(maxsize=None)
def _font(path, size):
    return ImageFont.truetype(FONTS + path, size, index=2 if path == HEAVY else 0)


@lru_cache(maxsize=4096)
def _face(char, bold):
    """西文和数字用 Arial，汉字用黑体，缺字时依次回退。"""
    latin = BOLD if bold else PLAIN
    for path in (latin, CJK, UNICODE) if ord(char) < 0x2E80 else (CJK, UNICODE):
        font = _font(path, 16)
        if char == " " or bytes(font.getmask(char)) != bytes(font.getmask("\U0010ffff")):
            return path
    return CJK


@lru_cache(maxsize=1024)
def _runs(text, size, bold):
    """返回 [(字体, 片段, 宽度)]。数字逐个成段，避免 11 等字距微调造成抖动。"""
    parts = []
    for char in text:
        path = _face(char, bold)
        if path == CJK and bold and size >= 15:
            path = HEAVY
        if parts and parts[-1][0] == path and not (char.isdigit() or parts[-1][1][-1].isdigit()):
            parts[-1][1] += char
        else:
            parts.append([path, char])
    return [(_font(path, size), part, round(_font(path, size).getlength(part, mode="1")))
            for path, part in parts]


def _width(text, size, bold=False):
    return sum(run[2] for run in _runs(text, size, bold))


def _clean(text):
    return " ".join(str(text).split())[:128]


def _fit(text, width, size, smallest=12, bold=False):
    """先缩小字号，到下限仍放不下才省略。返回 (文字, 字号)。"""
    text = _clean(text)
    for px in range(size, smallest - 1, -1):
        if _width(text, px, bold) <= width:
            return text, px
    while text and _width(text + "…", smallest, bold) > width:
        text = text[:-1].rstrip()
    return text + "…", smallest


def _common(texts, width, size, smallest=12, bold=False):
    """同级文字使用同一字号。"""
    return min((_fit(text, width, size, smallest, bold)[1] for text in texts), default=size)


def _text(pen, x, y, text, size, bold=False, align="l"):
    """y 为基线。align 为 l、m 或 r；r 的 x 是最后一个可用像素。"""
    runs = _runs(text, size, bold)
    total = sum(run[2] for run in runs)
    x = x + 1 - total if align == "r" else x - total // 2 if align == "m" else x
    for font, part, advance in runs:
        pen.text((x, y), part, font=font, fill=0, anchor="ls")
        x += advance


def _put(pen, x, y, text, width, size, smallest=12, bold=False, align="l"):
    text, size = _fit(text, width, size, smallest, bold)
    _text(pen, x, y, text, size, bold, align)


def _middle(center, size):
    """让大写字母、数字和汉字以 center 垂直居中的基线。"""
    return round(center + .36 * size)


def _number(pen, x, y, value, width, size, smallest=16):
    """主数字：数字最大，单位、百分号和“/ 总数”缩小跟在后面。"""
    value = _clean(value)
    match = re.fullmatch(r"([^\d\s]{0,2}\d[\d,.:]*)\s*(\D{1,6}|/.+)", value)
    if not match:
        if not value.isascii():
            size = min(size, 40)
        return _put(pen, x, y, value, width, size, smallest, True)
    main, unit = match.groups()
    spaced = value[len(main):len(main) + 1] == " "
    for px in range(size, smallest - 1, -1):
        small, gap = max(14, round(px * .5)), max(2, px // (7 if spaced else 14))
        if _width(main, px, True) + gap + _width(unit, small, True) <= width:
            _text(pen, x, y, main, px, True)
            _text(pen, x + _width(main, px, True) + gap, y, unit, small, True)
            return
    _put(pen, x, y, value, width, smallest, 12, True)


def _percent(value):
    if value is None:
        return "—"
    if 0 < value < 1:
        return "<1%"
    return f"{math.floor(value + 1e-9)}%"     # 99.6 不显示成 100%


def _compact(value):
    for unit, name in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= unit * .9995:
            return f"{value / unit:.3g}{name}"
    return f"{value:.3g}"


# ---- 图形 ----

def _dots(pen, x0, y, x1, step=3):
    pen.point([(x, y) for x in range(x0, x1 + 1) if x % step == 0], fill=0)


def _bar(pen, x0, y, x1, height, percent):
    """进度条。外框始终不变，只有填充长度变化；未知时框线变虚。"""
    y1 = y + height - 1
    if percent is None:
        _dots(pen, x0, y, x1)
        _dots(pen, x0, y1, x1)
        return
    pen.rectangle((x0, y, x1, y1), outline=0)
    pen.point([(x0, y), (x1, y), (x0, y1), (x1, y1)], fill=1)
    room = x1 - x0 - 3
    fill = round(room * percent / 100)
    if percent > 0:
        fill = max(2, fill)
    if percent < 100:
        fill = min(room - 1, fill)
    if fill:
        pen.rectangle((x0 + 2, y + 2, x0 + 1 + fill, y1 - 2), fill=0)


def _ceiling(peak):
    """纵轴取整档，峰值小幅增长时其他柱子不必重画。"""
    unit = 10 ** max(-323, math.floor(math.log10(peak)))
    return next((step * unit for step in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8)
                 if step * unit >= peak), 10 * unit)


def _chart(pen, x0, y0, x1, base, values, labels=()):
    """柱状图：峰值实心，其余为灰网；未到时间只留虚线基线。"""
    count, room = len(values), x1 - x0 + 1
    slot = min(room / count, 48)
    gap = 1 if slot < 5 else 2 if slot < 10 else max(3, round(slot * .35))
    bar = max(1, min(22, int(slot) - gap))
    start = x0 + (room - slot * count) / 2
    lefts = [round(start + slot * i + (slot - bar) / 2) for i in range(count)]
    known = [v for v in values if v is not None]
    peak = max(known, default=0)
    top = _ceiling(peak) if peak else 1
    best = values.index(peak) if peak else None
    for i, (left, value) in enumerate(zip(lefts, values)):
        edge0, edge1 = round(start + slot * i), round(start + slot * (i + 1)) - 1
        if value is None:
            _dots(pen, edge0, base, edge1)
            continue
        pen.line((edge0, base, edge1, base), fill=0)
        if not value:
            continue
        high = max(2, round((base - y0) * value / top))
        box = (left, base - high, left + bar - 1, base - 1)
        if i == best:
            pen.rectangle(box, fill=0)
        else:
            # 灰网锚定屏幕坐标，柱子长高时已有像素不变。
            pen.point([(x, y) for x in range(box[0], box[2] + 1)
                       for y in range(box[1], box[3] + 1)
                       if (x + y) % 2 == 0 or y == box[1]], fill=0)
    marks = [i for i, text in enumerate(labels) if _clean(text)]
    marks = marks[::max(1, math.ceil(len(marks) / 7))]
    limit = -99
    for i in marks:
        text = _clean(labels[i])
        size = 11 if text.isascii() else 12
        wide = _width(text, size)
        x = max(x0, min(x1 + 1 - wide, lefts[i] + (bar - wide + 1) // 2))
        if x >= limit + 4:
            _text(pen, x, base + 13, text, size)
            limit = x + wide


# ---- 布局 ----

def _header(pen, title, badge):
    room = WIDTH
    if badge and _clean(badge):
        badge, size = _fit(badge, 96, 13)
        _text(pen, RIGHT, 17, badge, size, True, "r")
        room -= _width(badge, size, True) + 10
    _put(pen, LEFT, 17, title, room, 16, 13, True)
    pen.line((LEFT, RULE, RIGHT, RULE), fill=0)


def _rule(data):
    return RULE if data.get("header", True) and data.get("title") else 1


def _rows(count, data):
    """正文等分成 count 行，返回 (行顶, 行高)。"""
    rule = _rule(data)
    pitch = (BOTTOM - rule) / count
    return [(rule + 1 + pitch * i, pitch) for i in range(count)]


def _wrap(text, width, size):
    """最多两行；西文尽量在空格处断开。"""
    text = _clean(text)
    if _width(text, size) <= width:
        return [text]
    cut = next(n for n in range(len(text), 0, -1) if _width(text[:n], size) <= width)
    if text[cut - 1].isascii() and text[cut].isascii() and " " in text[cut // 2:cut + 1]:
        cut = text.rindex(" ", 0, cut + 1)
    if text[cut] in "，。、；：！？）》”,.;:!?)" and cut > 1:
        cut -= 1
    return [text[:cut].rstrip(), _fit(text[cut:].lstrip(), width, size, size)[0]]


def _list(pen, data):
    items = data["items"]
    count, indent = len(items), LEFT + 20
    width = RIGHT - indent + 1
    size = {1: 20, 2: 18, 3: 18, 4: 16}[count]
    if count > 2:
        size = _common(items, width, size, 14)
    for item, (top, pitch) in zip(items, _rows(count, data)):
        lines = (_wrap(item, width, size) if count < 3
                 else [_fit(item, width, size, size)[0]])
        lead = size + 4
        first = top + pitch / 2 - lead * (len(lines) - 1) / 2
        y = round(first)
        pen.rectangle((LEFT, y - 5, LEFT + 10, y + 5), outline=0)
        for i, text in enumerate(lines):
            _text(pen, indent, _middle(first + i * lead, size), text, size)


def _metric(pen, data):
    percent = data["percent"]
    header = _rule(data) == RULE
    width = WIDTH
    if "weather" in data:
        from weather import draw_mini_weather
        draw_mini_weather(pen, 214, 32 if header else 19, data["weather"])
        width = 168
    _number(pen, LEFT, 72 if header else 64, data["value"], width, 54 if header else 74)
    _bar(pen, LEFT, 83, RIGHT, 11, percent)
    room, share = WIDTH, _percent(percent)
    if _clean(data["value"]) not in ("—", "-", share):
        _text(pen, RIGHT, 113, share, 15, True, "r")
        room -= _width("100%", 15, True) + 8
    _put(pen, LEFT, 113, data["caption"], room, 15)


def _progress(pen, data):
    items = data["items"]
    count = len(items)
    if count == 1:
        item = items[0]
        _number(pen, LEFT, 72 if _rule(data) == RULE else 64, _percent(item["percent"]), WIDTH, 54 if _rule(data) == RULE else 74)
        _bar(pen, LEFT, 83, RIGHT, 11, item["percent"])
        return _put(pen, LEFT, 113, item["label"], WIDTH, 15)
    if count == 2:
        size = _common([item["label"] for item in items], WIDTH - 76, 16, 13)
        for item, (top, _) in zip(items, _rows(count, data)):
            top = round(top + (RULE - _rule(data))/4)
            _put(pen, LEFT, top + 25, item["label"], WIDTH - 76, size, size)
            _text(pen, RIGHT, top + 25, _percent(item["percent"]), 24, True, "r")
            _bar(pen, LEFT, top + 32, RIGHT, 9, item["percent"])
        return
    size = _common([item["label"] for item in items], 118, 16 if count == 3 else 15, 13)
    column = min(118, max(_width(_fit(item["label"], 118, size, size)[0], size)
                          for item in items))
    figure = 18 if count == 3 else 16
    x0, x1 = LEFT + max(32, column) + 10, RIGHT - _width("100%", figure, True) - 8
    for item, (top, pitch) in zip(items, _rows(count, data)):
        center = round(top + pitch / 2)
        _put(pen, LEFT, _middle(center, size), item["label"], column, size, size)
        _bar(pen, x0, center - 5, x1, 10, item["percent"])
        _text(pen, RIGHT, _middle(center, figure), _percent(item["percent"]), figure, True, "r")


def _table(pen, data):
    columns = [_clean(text) for text in data["columns"]]
    rows = [[_clean(text) for text in row] for row in data["rows"]]
    count, gap = len(columns) - 1, 10
    names, body = [row[0] for row in rows], list(zip(*(row[1:] for row in rows)))

    # 先保证数字完整，再把剩余宽度给第一列。
    for size in range({1: 24, 2: 20, 3: 18}.get(len(rows), 16), 9, -1):
        needs = [gap + max(_width(columns[i + 1], 12), *(_width(text, size, True) for text in body[i]))
                 for i in range(count)]
        if sum(needs) <= WIDTH - 42:
            break
    needs = [min(need, (WIDTH - 42) // count) if sum(needs) > WIDTH - 42 else need for need in needs]
    text = max(12, min(size, {1: 20, 2: 18, 3: 16}.get(len(rows), 15)))
    name = max(_width(columns[0], 12), *(_width(value, text) for value in names))
    first = min(name, WIDTH - sum(needs))
    share = min(78, (WIDTH - first) // count)
    if max(needs) <= share:
        widths = [share] * count                  # 等宽列，数字变长时不移位
    else:
        spare = (WIDTH - first - sum(needs)) // count
        widths = [need + spare for need in needs]
    rights = [RIGHT - sum(widths[i + 1:]) for i in range(count)]
    first = WIDTH - sum(widths)

    head = _rule(data) + 14
    _put(pen, LEFT, head, columns[0], first, 12)
    for i, right in enumerate(rights):
        _put(pen, right, head, columns[i + 1], widths[i] - 6, 12, align="r")
    text = _common(names, first, text)
    top = head + 5
    pitch = min(44, (BOTTOM + 1 - top) / len(rows))
    for n, row in enumerate(rows):
        _dots(pen, LEFT, round(top + pitch * n), RIGHT)
        center = top + pitch * (n + .5) + .5
        _put(pen, LEFT, _middle(center, text), row[0], first, text)
        for i, right in enumerate(rights):
            _put(pen, right, _middle(center, size), row[i + 1], widths[i] - 6, size, size,
                 bold=True, align="r")


def _bars(pen, data):
    values = data["values"]
    peak = max((v for v in values if v is not None), default=0)
    room = WIDTH
    shift = RULE - _rule(data)
    if peak:
        note = "峰值 " + _compact(peak) + _clean(data.get("unit", ""))[:4]
        _text(pen, RIGHT, 52 - shift, note, 13, align="r")
        room -= _width(note, 13) + 12
    _number(pen, LEFT, 53 - shift, data["value"], room, 32)
    if data.get("caption"):
        _put(pen, LEFT, 68 - shift, data["caption"], WIDTH, 12)
    _chart(pen, LEFT, (74 if data.get("caption") else 60) - shift, RIGHT, 107, values, data.get("labels") or ())


def _report(pen, data):
    items, split = data["items"], 152
    labels = data.get("labels") or ()
    rule = _rule(data)
    _number(pen, LEFT, rule + 31, data["value"], split - LEFT - 8, 32)
    if data.get("caption"):
        _put(pen, LEFT, rule + 49, data["caption"], split - LEFT - 7, 13)
    _chart(pen, LEFT, rule + (56 if data.get("caption") else 39), split - 9, 105 if any(map(_clean, labels)) else 115,
           data["values"], labels)
    x, size = split + 9, 20 if len(items) == 2 else 16
    width = RIGHT - x + 1
    size = _common([item["value"] for item in items], width, size, 12, True)
    pitch = (BOTTOM - rule - 2) / len(items)
    for i, item in enumerate(items):
        top = rule + 1 + pitch * i
        # 标签与数值作为一组在行内居中。
        lead = 7 if len(items) == 2 else 3
        block = 11 + lead + round(.72 * size)
        y = round(top + (pitch - block) / 2) + 10
        _put(pen, x, y, item["label"], width, 12)
        _put(pen, x, y + lead + round(.72 * size) + 1, item["value"], width, size, bold=True)
    pen.line((split, rule + 6, split, BOTTOM - 5), fill=0)


def _tiles(pen, data):
    top = _rule(data) + 1
    height = (122 - top) // 2
    pen.line((124, top+3, 124, 117), fill=0)
    _dots(pen, LEFT, top+height, RIGHT)
    for i, item in enumerate(data["items"]):
        x, y = LEFT + 124*(i%2), top + height*(i//2)
        _put(pen, x, y+15, item["label"], 110, 13)
        _number(pen, x, y+height-9, item["value"], 70, 26 if height >= 56 else 21, 12)
        values = item["values"]
        low, high = min(values), max(values)
        points = []
        for n, v in enumerate(values):
            u = (v-low)/(high-low) if high > low else .5
            points.append((x+74+round(33*n/(len(values)-1)), y+height-10-round(17*u)))
        pen.line(points, fill=0, width=1)
        a, b = points[-1]
        pen.rectangle((a-1,b-1,a+1,b+1), fill=0)


def _agenda(pen, data):
    top = 0 if _rule(data) == 1 else RULE+1
    middle = (top + 122)//2
    panel = Image.new("1", (80, 122-top), 1)
    side = ImageDraw.Draw(panel)
    for key, y, size in (("label",middle-24,14), ("value",middle+13,40), ("caption",middle+36,14)):
        text, px = _fit(data[key], 73, size, 12, True)
        _text(side, 40, y-top, text, px, True, "m")
    pen.bitmap((0,top), panel, fill=0)
    for i, (item, (y, pitch)) in enumerate(zip(data["items"], _rows(len(data["items"]), data))):
        if i:
            _dots(pen, 91, round(y), RIGHT)
        base = _middle(y+pitch/2, 15)
        _put(pen, 91, base, item["label"], 49, 15, 12, True)
        _put(pen, RIGHT, base, item["value"], 96, 15, 12, align="r")


def _quotas(pen, data):
    head = _rule(data)+14
    _put(pen, LEFT, head, data["columns"][0], 90, 13, 12, True)
    ends = (166, RIGHT)
    for x, label in zip(ends, data["columns"][1:]):
        _put(pen, x, head, label, 67, 13, 12, align="r")
    top = head+5
    pen.line((LEFT,top,RIGHT,top), fill=0)
    pitch = (122-top)/len(data["items"])
    size = _common([item["label"] for item in data["items"]], 90, 16)
    for i, item in enumerate(data["items"]):
        y = round(top + pitch*(i+.5))
        _put(pen, LEFT, _middle(y,size), item["label"], 90, size, size)
        for x, v in zip(ends, item["values"]):
            _text(pen, x, y+2, _percent(v), 15, True, "r")
            _bar(pen, x-60, y+5, x, 6, v)


def _budget(pen, data):
    top = _rule(data)
    divider, width = 123, 108
    if "weather" in data:
        from weather import draw_mini_weather
        divider, width = 92, 79
        pen.line((181, top+4, 181, top+39), fill=0)
        draw_mini_weather(pen, 213, top+1, data["weather"])
    for x, label, value in [(LEFT, data["label"], data["value"]),
                            (divider+11, "剩余", data["remaining"])]:
        _put(pen, x, top+13, label, min(width,104), 13)
        _number(pen, x, top+38, value, width, 28)
    pen.line((divider, top+4, divider, top+39), fill=0)
    _bar(pen, LEFT, top+45, RIGHT, 8, data["percent"])
    _put(pen, LEFT, top+68, data["caption"], 181, 13)
    _text(pen, RIGHT, top+68, _percent(data["percent"]), 14, True, "r")
    labels = data.get("labels", ())
    _chart(pen, LEFT, top+73, RIGHT, 107 if any(labels) else 117, data["values"], labels)


def _weather(pen, data):
    from weather import draw_weather
    draw_weather(pen, dict(data, condition=weather_condition(data["condition"])))


LAYOUTS = {"weather": _weather, "budget": _budget, "tiles": _tiles, "agenda": _agenda, "quotas": _quotas,
           "list": _list, "metric": _metric, "progress": _progress,
           "table": _table, "bars": _bars, "report": _report}


def render(data):
    validate(data)
    kind = data["type"]
    image = Image.new("1", SIZE, 1)
    pen = ImageDraw.Draw(image)
    if kind != "weather" and _rule(data) == RULE:
        _header(pen, data["title"], data.get("badge"))
    LAYOUTS[kind](pen, data)
    return image


def decode(raw):
    if raw.lstrip().startswith(b"{"):
        return render(json.loads(raw))
    with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as src:
        rgba = ImageOps.exif_transpose(src).convert("RGBA")
        white = Image.new("RGBA", rgba.size, "white")
        gray = Image.alpha_composite(white, rgba).convert("L")
        return ImageOps.pad(gray, SIZE, color=255).convert("1")

"""天气看板：左侧程序生成的网点天气图，右侧温度与天气。"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw

ART_W, ART_H = 108, 122
LEFT, RIGHT = 118, 241      # 右侧白底的首末可用像素
WIDTH = RIGHT - LEFT + 1


# ---- 网点与光影 ----

def _bayer(size):
    grid = [[0]]
    while len(grid) < size:
        n = len(grid)
        grid = [[4 * grid[y % n][x % n] + ((0, 2), (3, 1))[y // n][x // n]
                 for x in range(2 * n)] for y in range(2 * n)]
    return grid


DITHER = _bayer(8)


def _lit(value, x, y):
    return value * 64 > DITHER[y % 8][x % 8] + .5


def _paint(light):
    """light(x, y) 返回 0 到 1 的亮度，2×2 采样后用有序网点落到黑底上。"""
    image = Image.new("1", (ART_W, ART_H))
    for y in range(ART_H):
        for x in range(ART_W):
            value = sum(light(x + a, y + b) for a in (.25, .75) for b in (.25, .75)) / 4
            if _lit(value, x, y):
                image.putpixel((x, y), 1)
    return image


def _cloud(puffs, base, gain=1.12, floor=.12):
    """一团受左上方光照的球体，底部压平并渐暗。透明处返回 None。"""
    top = min(y - r for _, y, r in puffs)

    def light(px, py):
        if py >= base:
            return None
        best = None
        for x, y, r in puffs:
            u, v = (px - x) / r, (py - y) / r
            flat = 1 - u * u - v * v
            if flat > 0:
                z = math.sqrt(flat)
                if best is None or z * r > best[0]:
                    best = z * r, u, v, z
        if best is None:
            return None
        _, u, v, z = best
        shade = max(0, -.5 * u - .66 * v + .56 * z)
        fall = 1 - .5 * max(0, (py - top) / (base - top) - .45) / .55
        return min(1, floor + gain * shade ** 1.25 * fall)
    return light


def _stack(*layers):
    """由前到后取第一个不透明的图层。"""
    def light(x, y):
        for layer in layers:
            value = layer(x, y)
            if value is not None:
                return value
        return 0
    return light


def _edge(layer, width=1.6):
    """给前景留一圈黑边，让它与后面的物体分开。"""
    steps = [(width * math.cos(k * math.pi / 4), width * math.sin(k * math.pi / 4))
             for k in range(8)]

    def light(x, y):
        value = layer(x, y)
        if value is None and any(layer(x + a, y + b) is not None for a, b in steps):
            return 0
        return value
    return light


def _sun(cx, cy, radius, reach, rays=16):
    """日面有临边昏暗，外面是一圈暗隙、长短相间的光芒和渐隐的光晕。"""
    def light(px, py):
        x, y = px - cx, py - cy
        d = math.hypot(x, y)
        if d < radius:
            u, v = x / radius, y / radius
            z = math.sqrt(1 - u * u - v * v)
            return min(1, .42 + .85 * max(0, -.42 * u - .42 * v + .72 * z))
        if d < radius + 3 or d > reach:
            return 0 if d < reach else None
        turn = math.atan2(y, x) / math.tau * rays
        near = abs(turn - round(turn)) * math.tau / rays * d
        start, long = radius + 4, round(turn) % 2 == 0
        end = radius + (reach - radius) * (.8 if long else .5)
        if start < d < end and near < (2.5 if long else 1.9) * (end - d) / (end - start) + .35:
            return 1
        return .3 * (1 - (d - radius) / (reach - radius)) ** 1.3
    return light


def _star(pen, x, y, size=0):
    pen.line((x - size, y, x + size, y), fill=1)
    pen.line((x, y - size, x, y + size), fill=1)


def _stars(pen, small, large=()):
    pen.point(small, fill=1)
    for x, y in large:
        _star(pen, x, y, 1)


def _streaks(pen, drops, top, bottom, slant=.42):
    """斜雨丝：尾部是虚点，头部是实线，形成下落方向。"""
    for x, y, length in drops:
        for i in range(length):
            row = y + i
            if top <= row < bottom and (i >= length * .45 or i % 2 == 0):
                col = round(x - i * slant)
                pen.point((col, row), fill=1)
                if i >= length - 3:
                    pen.point((col + 1, row), fill=1)


def _ripple(pen, x, y, rx, ry):
    """水面涟漪，近处实、远处虚。"""
    pen.arc((x - rx, y - ry, x + rx, y + ry), 15, 165, fill=1)
    pen.arc((x - rx, y - ry, x + rx, y + ry), 200, 340, fill=1)


# ---- 九种天气 ----

def _clear():
    image = _paint(_stack(_sun(54, 60, 25, 57)))
    _stars(ImageDraw.Draw(image), [(6, 12), (101, 9), (98, 113), (9, 108)])
    return image


def _night():
    cx, cy, radius = 50, 53, 33
    craters = [(-.62, -.3, .15), (-.72, .16, .11), (-.4, .55, .17), (-.36, -.68, .1),
               (-.5, .12, .08), (-.1, .8, .09), (-.82, -.08, .06)]

    def moon(px, py):
        x, y = (px - cx) / radius, (py - cy) / radius
        d = math.hypot(x, y)
        if d >= 1:
            return .2 * max(0, 1 - (d - 1) / .5) ** 1.5 if x + .3 * y < .1 and d > 1.07 else 0
        z = math.sqrt(1 - d * d)
        shade = max(0, -.86 * x - .2 * y - .3 * z + .1)
        value = min(1, 2.3 * shade ** .8)
        for a, b, r in craters:
            u, v = (x - a) / r, (y - b) / r
            e = math.hypot(u, v)
            if e < 1:
                value *= .42 if u + .4 * v < .1 else .95
            elif e < 1.25 and u > 0:
                value = min(1, value * 1.3)
        return max(value, .07)           # 暗面留一点地照

    veil = _cloud([(66, 101, 9), (79, 95, 13), (93, 101, 10), (106, 103, 9)], 107, 1, .1)
    haze = _cloud([(6, 110, 8), (17, 106, 10), (30, 111, 8)], 114, .8, .08)
    image = _paint(_stack(_edge(veil), _edge(haze), moon))
    pen = ImageDraw.Draw(image)
    _stars(pen, [(12, 10), (31, 7), (92, 40), (101, 63), (75, 6), (6, 84), (45, 98), (86, 72)], [(99, 20), (9, 29)])
    _star(pen, 78, 24, 4)
    pen.rectangle((77, 23, 79, 25), fill=1)
    return image


FRONT = [(17, 82, 13), (34, 70, 20), (57, 62, 24), (78, 74, 18), (93, 84, 11), (46, 82, 16),
         (66, 84, 14)]


def _partly():
    front = _cloud(FRONT, 95)
    back = _cloud([(80, 98, 9), (92, 94, 12), (105, 99, 10)], 106, .75, .1)
    image = _paint(_stack(_edge(front), _edge(back), _sun(73, 38, 19, 46)))
    _stars(ImageDraw.Draw(image), [(9, 14), (22, 34), (12, 109), (40, 113)])
    return image


def _overcast():
    front = _cloud([(12, 88, 12), (29, 77, 18), (51, 71, 22), (73, 80, 17), (88, 90, 11),
                    (42, 90, 14), (62, 91, 13)], 101, 1.05)
    middle = _cloud([(48, 50, 13), (66, 43, 18), (86, 47, 18), (103, 57, 14), (76, 62, 18)],
                    74, .62, .1)
    back = _cloud([(2, 44, 12), (18, 35, 15), (36, 30, 15), (52, 38, 12), (28, 46, 14)],
                  54, .4, .07)
    image = _paint(_stack(_edge(front), _edge(middle), _edge(back)))
    pen = ImageDraw.Draw(image)
    for x0, x1, y in ((18, 84, 107), (32, 66, 112)):      # 云底的漫射光
        pen.point([(x, y) for x in range(x0, x1, 3)], fill=1)
    return image


def _rainy():
    image = _paint(_stack(_cloud([(x, y - 21, r) for x, y, r in FRONT], 63)))
    pen = ImageDraw.Draw(image)
    _streaks(pen, [(19, 68, 14), (32, 66, 22), (45, 70, 13), (57, 66, 27), (69, 69, 15),
                   (81, 66, 22), (94, 69, 14), (101, 85, 11), (40, 88, 13), (72, 91, 12),
                   (20, 89, 12), (88, 93, 9)], 66, 105)
    for x, y, rx, ry in ((26, 109, 14, 3), (26, 109, 6, 1), (74, 111, 20, 5), (74, 111, 11, 2)):
        _ripple(pen, x, y, rx, ry)
    _stars(pen, [(8, 115), (48, 118), (101, 105), (50, 105), (8, 12), (99, 16)])
    return image


def _storm():
    front = _cloud([(14, 55, 13), (31, 43, 19), (54, 35, 24), (77, 44, 19), (94, 56, 13),
                    (43, 55, 16), (66, 56, 16)], 67, .72, .1)
    bolt = [(58, 58), (41, 86), (52, 86), (43, 113), (72, 78), (59, 78), (70, 58)]

    def glow(px, py):                    # 闪电照亮云底和周围的雨幕
        near = min(math.hypot(px - x, (py - y) * .8) for x, y in ((58, 66), (54, 82), (50, 98)))
        return .34 * max(0, 1 - near / 30) ** 1.2 if py > 67 else 0

    def struck(px, py):
        value = front(px, py)
        if value is None:
            return None
        return min(1, value + .75 * max(0, 1 - math.hypot(px - 62, py - 68) / 22))

    image = _paint(_stack(struck, glow))
    pen = ImageDraw.Draw(image)
    _streaks(pen, [(15, 71, 16), (28, 70, 24), (87, 70, 22), (98, 73, 14), (24, 97, 12),
                   (83, 97, 13), (94, 93, 10), (12, 94, 9)], 70, 114)
    pen.polygon(bolt, fill=0)
    pen.line(bolt + bolt[:2], fill=0, width=5, joint="curve")
    pen.polygon(bolt, fill=1)
    return image


def _flake(pen, x, y, size):
    """六出雪花；45° 斜枝保持像素整齐。"""
    pen.line((x, y - size, x, y + size), fill=1)
    pen.line((x - size, y, x + size, y), fill=1)
    arm = round(size * .7)
    pen.line((x - arm, y - arm, x + arm, y + arm), fill=1)
    pen.line((x - arm, y + arm, x + arm, y - arm), fill=1)
    if size >= 6:
        tip = size - 2
        for a in (-1, 1):
            for b in (-1, 1):
                pen.point([(x + a, y + b * tip), (x + a * 2, y + b * (tip + 1)),
                           (x + b * tip, y + a), (x + b * (tip + 1), y + a * 2)], fill=1)
        pen.rectangle((x - 1, y - 1, x + 1, y + 1), fill=1)
        pen.point((x, y), fill=0)


def _snowy():
    cloud = _cloud([(19, 44, 12), (35, 33, 18), (57, 26, 22), (77, 36, 17), (91, 46, 10),
                    (47, 45, 14), (66, 47, 13)], 56)

    def drift(cx, cy, rx, ry, gain):
        def light(px, py):
            u, v = (px - cx) / rx, (py - cy) / ry
            if u * u + v * v >= 1:
                return None
            z = math.sqrt(1 - u * u - v * v)
            return min(1, .1 + gain * max(0, -.55 * u - .62 * v + .35 * z))
        return light

    image = _paint(_stack(cloud, _edge(drift(28, 130, 62, 24, 1.35)), drift(92, 126, 46, 26, .85)))
    pen = ImageDraw.Draw(image)
    for x, y, size in ((27, 76, 7), (60, 70, 5), (86, 78, 7), (51, 92, 4)):
        _flake(pen, x, y, size)
    for x, y in ((43, 65), (74, 90), (10, 92), (100, 64), (12, 65), (98, 95)):
        _star(pen, x, y, 1)
    pen.point([(44, 80), (71, 62), (36, 95), (66, 100), (8, 78), (102, 86), (73, 80)], fill=1)
    return image


def _foggy():
    ridges = [  # (基线, 各层起伏的幅度/频率/相位, 雾的浓度)，由近到远
        (101, ((7, .062, 2.4), (2, .15, 1)), .95),
        (80, ((8, .055, .3), (2.5, .17, 2)), 1),
        (62, ((6, .075, 4.2), (2, .19, .5)), .7),
    ]

    def light(px, py):
        ahead = 134                      # 前一道山脊的高度
        for base, waves, mist in ridges:
            crest = base - sum(a * math.sin(px * f + p) for a, f, p in waves)
            if py >= crest:
                # 山脊是黑的，越往山谷雾越亮，正好衬出前一道山脊。
                return mist * max(0, (py - crest - 3) / max(8, ahead - crest - 3)) ** 1.2
            ahead = min(ahead, crest)
        x, y = px - 70, py - 30
        d = math.hypot(x, y)
        if d < 18:                       # 雾中的太阳，被薄雾横向切开
            bands = 0 if 38 < py < 40 or 43 < py < 45 else 1
            return bands * (.95 - .35 * max(0, (x + y) / 26))
        return .24 * max(0, 1 - (d - 18) / 24) ** 1.4 if d > 21 else 0

    image = _paint(light)
    pen = ImageDraw.Draw(image)
    for x0, x1, y in ((6, 38, 24), (14, 30, 28), (78, 102, 52), (4, 20, 45)):
        pen.line((x0, y, x1, y), fill=1)
        pen.point([(x, y) for x in (x0 - 4, x0 - 2, x1 + 2, x1 + 4)], fill=1)
    return image


def _stroke(image, path, width):
    """沿路径由细虚到粗实的气流。path 是等距采样点。"""
    near = {}
    for i, (x, y) in enumerate(path):
        t = i / (len(path) - 1)
        for row in range(int(y) - 4, int(y) + 5):
            for col in range(int(x) - 4, int(x) + 5):
                d = math.hypot(col + .5 - x, row + .5 - y)
                if d <= .55 + (width - .55) * min(1, t * 2) and d < near.get((col, row), (9,))[0]:
                    near[col, row] = d, t
    for (x, y), (_, t) in near.items():
        if 0 <= x < ART_W and 0 <= y < ART_H:
            image.putpixel((x, y), int(_lit(.25 + t * 1.6, x, y)))


def _gust(x0, x1, y, radius, up=True):
    """一道略带起伏、末端回卷的气流。"""
    path = [(x, y + 2.2 * math.sin((x - x1) / 17) * min(1, (x1 - x) / 20))
            for x in (x0 + k * .5 for k in range(int((x1 - x0) * 2)))]
    side = -1 if up else 1
    for k in range(141):
        turn = k / 140
        angle = turn * math.tau * .86
        r = radius * (1 - .5 * turn)
        path.append((x1 + r * math.sin(angle), y + side * (radius - r * math.cos(angle))))
    return path


def _windy():
    back = _cloud([(11, 33, 9), (25, 26, 13), (41, 28, 12), (54, 35, 8)], 41, .75, .1)

    def ground(px, py):                  # 弧形地平线
        u, v = (px - 60) / 104, (py - 176) / 74
        flat = 1 - u * u - v * v
        if flat <= 0:
            return None
        return max(0, .95 - (1 - math.hypot(u, v)) * 7.5) * (.9 - .5 * max(0, px - 30) / 78)

    image = _paint(_stack(back, ground))
    pen = ImageDraw.Draw(image)
    for path, width in ((_gust(16, 73, 49, 13), 1.7), (_gust(4, 90, 63, 8), 1.7),
                        (_gust(14, 60, 75, 8, False), 1.6)):
        _stroke(image, path, width)
    for x, y in ((84, 84), (31, 86), (94, 32)):     # 被卷起的叶子，中间一道叶脉
        pen.polygon([(x, y + 4), (x + 1, y + 1), (x + 4, y - 1), (x + 8, y - 2),
                     (x + 7, y + 2), (x + 4, y + 4)], fill=1)
        pen.line((x - 2, y + 6, x + 5, y + 1), fill=0)
        pen.point([(x - 1, y + 5), (x - 2, y + 6)], fill=1)
    _stars(pen, [(8, 72), (101, 76), (84, 12), (68, 20), (68, 90), (18, 92), (12, 10)])
    return image


SCENES = {"晴": _clear, "多云": _partly, "阴": _overcast, "雨": _rainy, "雷雨": _storm,
          "雪": _snowy, "雾": _foggy, "大风": _windy, "晴夜": _night}


@lru_cache(maxsize=None)
def _art(condition):
    return SCENES[condition]()


# ---- 右侧文字 ----

def _degrees(value):
    """最多一位小数，去掉多余的 .0，用真正的负号。"""
    text = f"{value:.1f}".removesuffix(".0")
    return "0" if text == "-0" else text.replace("-", "−")


def _unit(size):
    """右上角 ℃ 的字号和圆圈直径。"""
    unit = max(16, round(size * .36))
    return unit, unit // 3 + 1


def _temperature_size(value, size):
    from boards import _width
    while True:
        unit, ring = _unit(size)
        if _width(_degrees(value), size, True) + ring + 4 + _width("C", unit, True) <= WIDTH:
            return size
        size -= 1


def _temperature(pen, y, value, size):
    """大数字，℃ 以小字挂在右上角。y 为基线。"""
    from boards import _text, _width
    text, (unit, ring) = _degrees(value), _unit(size)
    _text(pen, LEFT - 1, y, text, size, True)
    top, x = y - round(size * .716), LEFT + _width(text, size, True) + 2
    pen.ellipse((x, top, x + ring, top + ring), outline=0, width=2)
    _text(pen, x + ring + 2, top + round(unit * .716), "C", unit, True)


def _range(pen, y, low, high, now):
    """低温—高温刻度，圆点是当前温度。"""
    from boards import _text, _width
    low_text, high_text = _degrees(low) + "°", _degrees(high) + "°"
    _text(pen, LEFT, y, low_text, 13)
    _text(pen, RIGHT, y, high_text, 13, align="r")
    x0, x1 = LEFT + _width(low_text, 13) + 5, RIGHT - _width(high_text, 13) - 5
    share = min(1, max(0, (now - low) / (high - low))) if high > low else .5
    x, line = round(x0 + 3 + (x1 - x0 - 6) * share), y - 5
    pen.line((x0, line, x, line), fill=0)
    pen.line((x0, line + 1, x, line + 1), fill=0)
    pen.point([(col, line + (col // 2) % 2) for col in range(x, x1 + 1) if col % 2 == 0], fill=0)
    pen.ellipse((x - 4, line - 4, x + 4, line + 4), fill=1)
    pen.ellipse((x - 3, line - 3, x + 3, line + 3), fill=0)


def draw_weather(pen, data):
    """画满 250×122。data 已校验，只有 condition 和 temperature 必填。"""
    from boards import _put, _text, _width
    pen.rectangle((0, 0, ART_W - 1, ART_H - 1), fill=0)
    pen.bitmap((0, 0), _art(data["condition"]), fill=1)

    place, time = data.get("location"), data.get("time")
    humidity, low, high = data.get("humidity"), data.get("low"), data.get("high")
    top, bottom = 0, ART_H
    if place or time:
        room = WIDTH
        if place and time:
            _put(pen, RIGHT, 18, time, 56, 13, align="r")
            room -= min(56, _width(time, 13)) + 8
        _put(pen, LEFT, 18, place or time, room, 14)
        top = 22
    if low is not None and high is not None:
        _range(pen, 113, low, high, data["temperature"])
        bottom = 100

    # 温度与天气作为一组，在剩余高度里居中，空间越大字越大。
    space = bottom - top
    size, word = (66, 24) if space > 110 else (58, 22) if space > 90 else (52, 20)
    size = _temperature_size(data["temperature"], size)
    digits, glyph = round(size * .716), round(word * .88)
    gap = 14 if space > 110 else 11 if space > 90 else 9
    y = top + round((space - digits - gap - glyph) / 2) + digits
    _temperature(pen, y, data["temperature"], size)
    y += gap + glyph - 2
    _text(pen, LEFT, y, data["condition"], word, True)
    if humidity is not None:
        _text(pen, RIGHT, y - 1, f"湿度 {humidity}%", 13, align="r")


@lru_cache(maxsize=9)
def _mini_icon(condition):
    """Small solid silhouettes stay legible without the full scene's halftone."""
    mask = Image.new("1", (24, 21))
    d = ImageDraw.Draw(mask)
    if condition == "晴":
        d.ellipse((7,5,17,15), fill=1)
        for k in range(8):
            a = k * math.pi / 4
            d.line([(round(12+r*math.cos(a)), round(10+r*math.sin(a))) for r in (7,10)],
                   fill=1, width=2)
    elif condition == "晴夜":
        d.ellipse((2,1,20,19), fill=1)
        d.ellipse((8,-3,23,13), fill=0)
        d.line((18,2,18,8), fill=1)
        d.line((15,5,21,5), fill=1)
    elif condition == "大风":
        for x,y,start in [(13,4,4),(19,10,0),(12,16,5)]:
            direction = 1 if y == 16 else -1
            d.line((start,y,x,y), fill=1, width=2)
            cy = y + direction*3
            start_angle, end_angle = (270,160) if direction == 1 else (190,90)
            d.arc((x-3,cy-3,x+3,cy+3), start_angle, end_angle, fill=1, width=2)
    else:
        if condition == "多云":
            d.ellipse((11,3,20,12), fill=1)
            for ray in [(15,0,15,1),(21,1,20,2),(22,7,23,7),(9,1,10,2)]:
                d.line(ray, fill=1, width=2)
            d.ellipse((4,4,17,17), fill=0)
            d.ellipse((10,8,23,21), fill=0)
        y = 7 if condition == "多云" else 4 if condition == "阴" else 1
        for box in [(2,y+4,10,y+12),(6,y,16,y+10),(12,y+4,21,y+12)]:
            d.ellipse(box, fill=1)
        d.rectangle((6,y+7,17,y+12), fill=1)
        if condition == "雨":
            for x in (6,12,18):
                d.line((x,15,x-2,20), fill=1,width=2)
        elif condition == "雷雨":
            d.polygon([(12,6),(18,6),(15,11),(19,11),(8,20),(10,15),(6,15)], fill=0)
            d.polygon([(13,7),(16,7),(13,12),(17,12),(9,20),(12,14),(8,14)], fill=1)
        elif condition == "雪":
            for x in (5,12,19):
                d.line((x-2,17,x+2,17), fill=1)
                d.line((x,15,x,19), fill=1)
                d.point((x+1,18),fill=1)
        elif condition == "雾":
            d.line((1,15,19,15), fill=1,width=2)
            d.line((5,19,22,19), fill=1,width=2)
    return mask


def draw_mini_weather(pen, center, top, weather):
    from board_schema import weather_condition
    from boards import _put
    icon = _mini_icon(weather_condition(weather["condition"]))
    pen.bitmap((center-12,top), icon, fill=0)
    _put(pen, center, top+37, _degrees(weather["temperature"])+"°C", 58, 16, 11, True, "m")

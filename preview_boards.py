"""Rebuild a nine-screen contact sheet from bundled sample data. No BLE access."""
import json
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import boards

DATA = ROOT / "skill/epd-display/examples/data"


def sample(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def examples():
    limits = sample("limits")
    series = sample("series")
    sales = sample("sales")
    month = sales["daily"]
    week = month[20:27]
    today = [v for v in month if v is not None]
    total = sum(today)
    pct = lambda v: "—" if v is None else f"{v}%"
    yield "单项进度", dict(type="metric", title="本周剩余额度", badge="Codex", value="52%",
                       percent=52, caption="周一 09:00 重置")
    yield "多订阅对比", dict(type="progress", title="剩余额度", badge="本周",
                        items=[dict(label=k, percent=v[1]) for k,v in limits.items()])
    yield "双周期表格", dict(type="table", title="订阅剩余额度",
                        columns=["服务", "5 小时", "本周"], rows=[[k, pct(a), pct(b)] for k,(a,b) in limits.items()])
    yield "今日分时", dict(type="bars", title=series["title"], badge=series["unit"],
                       value=f'{sum(v for v in series["values"] if v is not None):,}',
                       labels=series["labels"], values=series["values"])
    yield "每周营业额", dict(type="bars", title="本周营业额", badge="12.21–27",
                         value=f"¥{sum(week):,}", labels=list("一二三四五六日"), values=week)
    yield "每月营业额", dict(type="bars", title="本月营业额", badge=sales["month"],
                        value=f"¥{total:,}", values=month,
                        labels=[str(i) if i in (1,6,11,16,21,26,31) else "" for i in range(1,32)])
    yield "经营简报", dict(type="report", title="本月营业额", badge=sales["month"],
                       value=f"¥{total:,}", values=month,
                       items=[dict(label="订单",value=f'{sales["orders"]:,}'),
                              dict(label="客单价",value=f'¥{total/sales["orders"]:.0f}'),
                              dict(label="单日最高",value=f"¥{max(today):,}")])
    yield "文字清单", dict(type="list", title="今日待办", badge="12.27",
                       items=["核对门店流水", "确认下周排班", "整理月度经营报告"])
    yield "时间进度", dict(type="metric", title="今日进度", badge="星期日", value="21:36",
                       percent=90, caption="距午夜还有 2 小时 24 分")


def compact_examples():
    limits = sample("limits")
    yield "双周期额度", dict(type="quotas", columns=["剩余额度", "5 小时", "本周"],
        items=[dict(label=k, values=v) for k,v in limits.items()])
    def tiles(*rows):
        return dict(type="tiles", items=[dict(label=k,value=v,values=trend) for k,v,trend in rows])
    yield "服务器状态", tiles(
        ("CPU 负载", "38%", [9,11,33,22,45,14,23,38]),
        ("内存占用", "72%", [50,55,53,65,63,73,71,72]),
        ("下行 MB/s", "14.8", [6,10,3,12,4,20,18,7,14.8]),
        ("延迟 ms", "23", [10,12,14,44,17,21,17,23]))
    def agenda(label, value, caption, rows):
        return dict(type="agenda", label=label,value=value,caption=caption,
                    items=[dict(label=k,value=v) for k,v in rows])
    yield "日程与会议", agenda("12 月", "27", "星期日",
        [("09:30","产品评审"),("11:00","客户回访"),("14:30","设计走查"),("17:00","周报截止")])
    yield "公交到站", agenda("下一班", "3", "分钟",
        [("28 路","火车东站"),("07 分","15 路 · 西站"),("12 分","28 路 · 东站"),("19 分","81 路 · 机场")])
    yield "天气与室内", tiles(
        ("室外 · 小雨", "16°C", [11,11,13,14,17,18,17,16]),
        ("湿度", "68%", [91,90,74,66,63,69,68]),
        ("室内温度", "22°C", [18,19,21,22,22,23,22]),
        ("空气 AQI", "32", [41,51,24,21,27,31,32]))
    yield "旅行时刻表", dict(type="table", columns=["车次","发车","到达","检票口"],
        rows=[["G7352","08:12","09:05","3A"],["G7586","08:27","09:21","8B"],
              ["G7310","08:42","09:38","5A"],["D3102","09:03","10:15","6B"],["G7516","09:18","10:07","2A"]])
    series = sample("series")
    yield "分时用量", dict(type="bars", value="501K", unit="K", values=series["values"], labels=series["labels"],
                          caption="今日 Token · 剩余 499K / 1M")
    days = sample("sales")["daily"]
    yield "月度经营", dict(type="report", value="¥127,640", values=days,
                         caption="12 月营业额  +18%", labels=[str(i) if i in (1,10,20,31) else "" for i in range(1,32)],
                         items=[dict(label=k,value=v) for k,v in [("订单","1,056"),("客单价","¥121"),("退款率","1.8%")]])
    yield "项目交付", dict(type="progress",items=[dict(label=k,percent=v) for k,v in
                         [("需求确认",100),("页面开发",84),("回归测试",57),("上线准备",22)]])


TOKEN_NAMES = ("今日用量与余量", "多订阅额度", "上下文窗口", "模型用量排行", "输入与缓存",
               "额度重置倒计时", "近七天用量", "本月费用", "项目用量占比")


def token_examples():
    for index, name in enumerate(TOKEN_NAMES, 1):
        path = ROOT / "docs/tokens" / f"{index:02}.json"
        yield name, json.loads(path.read_text(encoding="utf-8"))


def weather_examples():
    for spec in json.loads((ROOT / "docs/weather/examples.json").read_text(encoding="utf-8")):
        yield spec["condition"], spec


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_mutually_exclusive_group()
    galleries = {
        "boards": ("墨水屏看板", examples),
        "compact": ("无标题栏看板", compact_examples),
        "tokens": ("Token 看板", token_examples),
        "weather": ("天气看板", weather_examples),
    }
    for name in ("compact", "tokens", "weather"):
        choices.add_argument("--" + name, dest="gallery", action="store_const", const=name)
    gallery = parser.parse_args().gallery or "boards"
    title, samples = galleries[gallery]
    out = ROOT / "local" / gallery
    out.mkdir(parents=True, exist_ok=True)
    paper, ink, accent = "#f2f1ec", "#172329", "#b54026"
    canvas = Image.new("RGB", (2496, 1664), paper)
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, size, fill=ink, latin=False, anchor="lm"):
        path = "Supplemental/Arial Bold.ttf" if latin else "STHeiti Medium.ttc"
        font = ImageFont.truetype("/System/Library/Fonts/" + path, size)
        draw.text((x, y), text, font=font, fill=fill, anchor=anchor)

    label(64, 84, "EPD", 66, latin=True)
    label(213, 84, "213", 66, accent, True)
    label(374, 84, title, 52)
    label(2432, 86, "250 × 122 px    /    黑白原图放大 3 倍    /    示例数据", 32, anchor="rm")
    draw.line((66, 150, 2430, 150), fill=ink, width=3)
    for i, (name, spec) in enumerate(samples()):
        screen = boards.render(spec)
        assert screen.mode == "1" and screen.size == (250,122)
        stem = f"{i+1:02}-{spec['type']}"
        screen.save(out / (stem + ".png"))
        (out / (stem + ".json")).write_text(json.dumps(spec, ensure_ascii=False, indent=2)+"\n")
        x, y = 66 + (i%3)*807, 214 + (i//3)*492
        label(x, y, f"{i+1:02}", 34, accent, True)
        label(x+60, y, name, 34)
        label(x+750, y, spec["type"].upper(), 24, "#5e6868", True, "rm")
        draw.rectangle((x-2,y+43,x+751,y+412),outline="#bec2bb",width=2)
        canvas.paste(screen.resize((750,366),Image.Resampling.NEAREST), (x,y+45))
    canvas.save(out / "gallery.png")
    print(out / "gallery.png")


if __name__ == "__main__":
    main()

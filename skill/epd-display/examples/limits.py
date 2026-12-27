"""Combine the latest remaining quota percentages from a bot's data directory."""
from pathlib import Path
import json

def pct(value):
    if value is None:
        return "—"
    if type(value) not in (int, float) or not 0 <= value <= 100:
        raise ValueError("Invalid percentage")
    return f"{value:.0f}%"

data = json.loads((Path(DATA_DIR)/"limits.json").read_text(encoding="utf-8"))
items = []
for name in ["Claude Code", "AGY", "Codex"]:
    short, week = data.get(name, [None, None])
    items.append([name, pct(short), pct(week)])
print(json.dumps({"type": "table", "title": "订阅剩余额度", "columns": ["服务", "5 小时", "本周"], "rows": items}))

"""Display weekly remaining percentages from the same data source as limits.py."""
import json
from pathlib import Path

data = json.loads((Path(DATA_DIR) / "limits.json").read_text(encoding="utf-8"))
items = [{"label": name, "percent": pair[1]} for name, pair in data.items()]
print(json.dumps({"type": "progress", "title": "剩余额度", "badge": "本周", "items": items}))

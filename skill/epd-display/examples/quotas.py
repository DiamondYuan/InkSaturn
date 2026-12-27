"""One row per subscription, two independent quotas, no title strip."""
import json
from pathlib import Path

data = json.loads((Path(DATA_DIR) / "limits.json").read_text(encoding="utf-8"))
print(json.dumps({"type": "quotas", "columns": ["剩余额度", "5 小时", "本周"],
                  "items": [{"label": name, "values": pair} for name, pair in data.items()]}))

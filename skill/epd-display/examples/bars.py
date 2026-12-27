"""Read one series from a bot. Use null for periods that have not started."""
from pathlib import Path
import json

data = json.loads((Path(DATA_DIR) / "series.json").read_text(encoding="utf-8"))
values = data["values"]
total = sum(v for v in values if v is not None)
value = f"{total:,}" if any(v is not None for v in values) else "—"
print(json.dumps({"type": "bars", "title": data["title"], "badge": data["unit"],
                  "value": value, "values": values, "labels": data["labels"]}))

"""Time-based board without a data directory or a second scheduler."""
from datetime import datetime
import json

now = datetime.now()
print(json.dumps({"type": "metric", "title": now.strftime("%Y-%m-%d"),
                  "value": now.strftime("%H:%M"),
                  "percent": (now.hour * 60 + now.minute) / 14.4,
                  "caption": "今日进度"}))

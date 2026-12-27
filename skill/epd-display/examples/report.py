"""Mix revenue, a time series and order statistics from an approved directory."""
import json
from pathlib import Path

data = json.loads((Path(DATA_DIR) / "sales.json").read_text(encoding="utf-8"))
days, orders = data["daily"], data["orders"]
total = sum(v for v in days if v is not None)
items = [{"label": "订单", "value": f"{orders:,}"},
         {"label": "客单价", "value": f"¥{total/orders:,.0f}" if orders else "—"},
         {"label": "单日最高", "value": f"¥{max((v for v in days if v is not None), default=0):,}"}]
print(json.dumps({"type": "report", "title": "本月营业额", "badge": data["month"],
                  "value": f"¥{total:,}", "values": days, "items": items}))

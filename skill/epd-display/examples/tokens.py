"""Sum local Codex token events in the approved sessions directory."""
from datetime import datetime
import json
from pathlib import Path

now = datetime.now().astimezone()
start = now.replace(hour=0, minute=0, second=0, microsecond=0)
total = 0
seen = set()
for path in Path(DATA_DIR).rglob("*.jsonl"):
    if path.stat().st_mtime < start.timestamp():
        continue
    with path.open("rb") as stream:
        for line in stream:
            if b'"token_count"' not in line:
                continue
            try:
                event = json.loads(line)
                payload = event["payload"]
                if event["type"] != "event_msg" or payload["type"] != "token_count":
                    continue
                stamp = datetime.fromisoformat(event["timestamp"]).astimezone()
                row = payload["info"]["last_token_usage"]
                n = row["input_tokens"] + row["output_tokens"]
            except (ValueError, TypeError, KeyError):
                continue
            if start <= stamp <= now and (stamp, n) not in seen:
                total += n
                seen.add((stamp, n))
target = 1_000_000
print(json.dumps({"type": "metric", "title": "今日 Codex Token",
                  "value": f"{total:,}" if seen else "—",
                  "percent": min(100, total*100/target),
                  "caption": f"目标 {target:,} · 含缓存" if seen else "暂无本地记录"}))

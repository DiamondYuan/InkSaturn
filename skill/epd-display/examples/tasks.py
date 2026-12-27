"""Replace the list with the bot's current tasks."""
import json

items = ["整理需求", "检查测试结果", "提交周报"]
print(json.dumps({"type": "list", "title": "今日任务", "items": items[:4]}))

"""Demo producer. Replace the values below with your own data."""
import json
print(json.dumps({"type":"metric", "title":"本月阅读进度", "value":"12 / 20",
                  "percent":60, "caption":"距离目标还差 8 本"}))

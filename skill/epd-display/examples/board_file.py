"""Read one board from the job's dedicated read-only data directory."""
import json
from pathlib import Path

with (Path(DATA_DIR) / "board.json").open("rb") as stream:
    raw = stream.read(65536)
if len(raw) >= 65536:
    raise ValueError("board.json must be smaller than 64 KiB")
board = json.loads(raw.decode("utf-8"))
if not isinstance(board, dict):
    raise ValueError("Expected one board object")
print(json.dumps(board, ensure_ascii=False, allow_nan=False, separators=(",", ":")))

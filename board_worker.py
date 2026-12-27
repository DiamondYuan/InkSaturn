"""Run the reviewed source with the current user's normal permissions."""
from pathlib import Path
import sys


if __name__ == '__main__':
    source = sys.stdin.buffer.read(65537)
    if len(source) > 65536:
        raise SystemExit(1)
    _, script, directory = sys.argv
    sys.argv = [script]
    sys.path[0] = str(Path(script).parent)
    namespace = {'__name__': '__main__', '__file__': script, 'DATA_DIR': directory or None}
    exec(compile(source.decode('utf-8'), script, 'exec'), namespace)

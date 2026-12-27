"""Register one scheduled board using the ID and password on the screen."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import jobs

if __name__ == "__main__":
    jobs.main(registration_only=True)

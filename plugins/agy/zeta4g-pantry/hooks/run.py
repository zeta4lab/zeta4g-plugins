"""Antigravity CLI entry point. Always answer with JSON and deny memory calls on any error."""
import json
from pathlib import Path
import signal
import sys

if __name__ == "__main__":
    # The host permits a call after its own 10 second limit. Stop first so gate.sh denies it.
    signal.alarm(7)
    event = sys.argv[1]
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from lifecycle import main
    print(json.dumps(main(event, sys.stdin.buffer), ensure_ascii=False, separators=(",", ":")))

"""Capture exact installed distributions without URLs, credentials or local paths."""
import importlib.metadata
import json
import platform
import sys
from pathlib import Path

target = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/local-environment.json")
target.parent.mkdir(parents=True, exist_ok=True)
payload = {
    "python": platform.python_version(),
    "platform": platform.platform(),
    "packages": sorted(
        [{"name": d.metadata["Name"], "version": d.version}
         for d in importlib.metadata.distributions() if d.metadata["Name"]],
        key=lambda d: d["name"].lower(),
    ),
}
with target.open("x", encoding="utf-8") as stream:
    json.dump(payload, stream, indent=2)
    stream.write("\n")
print(target)

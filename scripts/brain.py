"""Run from a checkout without installing packages: python scripts/brain.py demo."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brain_reporting.cli import main

raise SystemExit(main())

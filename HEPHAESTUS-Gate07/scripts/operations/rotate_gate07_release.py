#!/usr/bin/env python3
"""Reuse Gate 06's human-only rotation with a separate local backup directory."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.operations.rotate_gate06_release import main
if __name__=="__main__":
    sys.exit(main(work=ROOT/".heph/gate07"))

#!/usr/bin/env python3
"""Rotate exact release object, preserving the Gate 09 policy boundaries."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate09_release import inspect_release
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate10",inspector=inspect_release))

#!/usr/bin/python3
"""Fixed Checkov invocation; no caller options, no API, no online policy download."""
import sys
from pathlib import Path
import warnings
ROOT=Path(__file__).resolve().parents[2]
if len(sys.argv)!=1:raise SystemExit(2)
sys.path.insert(0,str(ROOT/"policy-vendor"))
# Never use the agent's dependencies, site packages, custom checks or config.
from importlib.metadata import version
if version("checkov")!="3.2.495":raise SystemExit(2)
sys.argv=["checkov","--file","gate14-plan.json","--framework","terraform_plan",
          "--check","CKV_AWS_8,CKV_AWS_79,CKV_AWS_88,CKV_AWS_126",
          "--config-file",str(ROOT/"security/gate14/checkov.yml"),
          "--skip-download","--skip-results-upload","--download-external-modules","false",
          "--output","json","--compact"]
from checkov.main import Checkov
with warnings.catch_warnings():
    warnings.simplefilter("ignore", category=SyntaxWarning)
    raise SystemExit(Checkov(argv=sys.argv[1:]).run())

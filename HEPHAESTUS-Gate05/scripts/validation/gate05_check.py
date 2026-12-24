#!/usr/bin/env python3
"""Gate 05 offline acceptance, strict intent validation and schema export."""
import argparse
import json
from pathlib import Path
import sys
import unittest
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from pydantic import ValidationError
from core.contract_io import ContractRejected, MAX_BYTES, parse_contract
from schemas.request import IntentProposal, InfrastructureRequest
from schemas.inventory import InventorySnapshot
from schemas.desired_state import EC2Design, DesiredState
from schemas.module_selection import ModuleSelection
from schemas.plan import PlanArtifact, PlanSummary
from schemas.evidence import EvidenceEvent
from schemas.workflow_state import WorkflowState
from scripts.validation.gate05_demo import run_demo

MODELS=(IntentProposal,InfrastructureRequest,InventorySnapshot,EC2Design,DesiredState,
        ModuleSelection,PlanArtifact,PlanSummary,EvidenceEvent,WorkflowState)

def schemas(write=False):
    dest=ROOT/"docs/schemas"
    if write:
        dest.mkdir(parents=True,exist_ok=True)
    for m in MODELS:
        text=json.dumps(m.model_json_schema(mode="validation"),indent=2,sort_keys=True)+"\n"
        p=dest/(m.__name__+".schema.json")
        if write:
            p.write_text(text,encoding="utf-8")
        elif not p.is_file() or p.read_text(encoding="utf-8")!=text:
            raise ContractRejected("SCHEMA_DRIFT")
    print(json.dumps({"schemas":len(MODELS),"status":"EXPORTED" if write else "VERIFIED"}))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action")
    sub.add_parser("check")
    sub.add_parser("demo")
    validation=sub.add_parser("validate-intent")
    validation.add_argument("file",help="trusted operator path, or - to read stdin")
    export=sub.add_parser("schemas")
    export.add_argument("--write",action="store_true")
    args=parser.parse_args()
    try:
        if args.action=="validate-intent":
            if args.file=="-":
                raw=sys.stdin.buffer.read(MAX_BYTES+1)
            else:
                path=Path(args.file)
                if not path.is_file():
                    raise ContractRejected("NOT_REGULAR_FILE")
                with path.open("rb") as file:
                    raw=file.read(MAX_BYTES+1)
            p=parse_contract(IntentProposal,raw)
            print(json.dumps({"status":"SCHEMA_VALID","resource_type":p.resource_type,
                              "deployment_authorized":False}))
        elif args.action=="demo":
            print(json.dumps(run_demo(),indent=2))
        elif args.action=="schemas":
            schemas(args.write)
        else:
            schemas()
            suite=unittest.TestSuite()
            for dirname,pattern in (("unit","test_gate05*.py"),("security","test_gate05*.py")):
                suite.addTests(unittest.TestLoader().discover(str(ROOT/"tests"/dirname),pattern=pattern))
            result=unittest.TextTestRunner(verbosity=2).run(suite)
            if not result.wasSuccessful() or result.testsRun==0:
                return 1
            demo=run_demo()
            if demo["status"]!="AWAITING_APPROVAL" or demo["deployment_authorized"]:
                raise ContractRejected("UNEXPECTED_DEMO")
            print(json.dumps({"status":"GATE05_OFFLINE_PASS","tests":result.testsRun,
                              "schemas":len(MODELS),"demo":demo["status"],"deployment_authorized":False}))
        return 0
    except ContractRejected as e:
        print(json.dumps({"status":"REJECTED","code":str(e),"deployment_authorized":False}),file=sys.stderr)
        return 2
    except (OSError,ValidationError,ValueError):
        print(json.dumps({"status":"REJECTED","code":"VALIDATION_FAILED","deployment_authorized":False}),file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())

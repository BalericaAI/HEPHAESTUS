#!/usr/bin/env python3
"""HEPHAESTUS Gate 04 CLI skeleton. No autonomous planning or apply yet."""
import argparse
import json
import sys
from core.settings import load
from core.session import session, client
from integrations.bedrock.client import heartbeat
from botocore.exceptions import ClientError

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["identity","heartbeat"])
    args=parser.parse_args()
    try:
        settings=load()
        s=session(settings)
        if args.command=="identity":
            print(json.dumps({"status":"IDENTITY_VERIFIED","role":"heph-dev-runtime","region":settings.region}))
        else:
            print(json.dumps(heartbeat(client(s,"bedrock-runtime",settings),settings.model)))
        return 0
    except ClientError as exc:
        print("HEPH OFFLINE: AWS "+exc.response.get("Error",{}).get("Code","Unknown"),file=sys.stderr)
    except Exception as exc:
        print("HEPH OFFLINE: "+type(exc).__name__,file=sys.stderr)
    return 1
if __name__=="__main__":
    sys.exit(main())

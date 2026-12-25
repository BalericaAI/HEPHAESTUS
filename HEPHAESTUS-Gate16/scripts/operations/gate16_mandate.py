#!/usr/bin/env python3
"""Off-host approval CLI. Only plan handoff is authorized; no deploy path."""
import argparse
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import gate16_authority as a, gate15_ledger as g15
from security.gate15 import wire as w
from schemas.approval import ApprovalTrust,ReviewSnapshot,SignedMandate,SignedRevocation,MAX_MANDATE_TTL
from core.contract_io import digest

def emit(obj):sys.stdout.buffer.write(w.canon(obj)+b"\n");sys.stdout.flush()
def output(path,obj):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    with os.fdopen(fd,"wb") as f:f.write(a.dump(obj));f.flush();os.fsync(f.fileno())
    parent=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:os.fsync(parent)
    finally:os.close(parent)

def trust_args(p):
    p.add_argument("--trust",required=True,type=Path)
    p.add_argument("--trust-sha256",required=True)
    p.add_argument("--evidence-public-key",required=True,type=Path)
    p.add_argument("--approval-public-key",required=True,type=Path)
def evidence_args(p,*,review=True):
    p.add_argument("--evidence-ledger",required=True,type=Path)
    p.add_argument("--evidence-head",required=True)
    if review:p.add_argument("--review",required=True,type=Path)
def journal_args(p):
    p.add_argument("--journal",required=True,type=Path)
    p.add_argument("--journal-head",required=True)
def sign_args(p):
    p.add_argument("--private-key",required=True,type=Path)
    p.add_argument("--confirm",required=True)
    p.add_argument("--output",required=True,type=Path)
def summary(trust,rev,binding):
    return {"status":"REVIEW_VERIFIED_NO_APPROVAL","approver_id":trust.approver_id,
            "review_snapshot_sha256":a.review_hash(rev),"binding":binding.model_dump(mode="json"),
            "selection":rev.metadata.selection.model_dump(mode="json"),
            "counts":rev.metadata.summary.counts.model_dump(mode="json"),
            "approval_granted":False,"deployment_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    pin=sub.add_parser("trust-pin");pin.add_argument("--trust",required=True,type=Path)
    for name in ("preview","sign","register","status","sign-revoke","revoke","consume"):
        q=sub.add_parser(name);trust_args(q)
        if name in ("preview","sign","register","consume"):evidence_args(q)
        if name in ("register","status","revoke","consume"):journal_args(q)
        if name in ("sign","sign-revoke"):sign_args(q)
        if name=="sign":
            q.add_argument("--decision",required=True,choices=["APPROVE","DENY"])
            q.add_argument("--ttl",type=int,default=MAX_MANDATE_TTL)
        if name in ("register","sign-revoke"):q.add_argument("--mandate",required=True,type=Path)
        if name=="sign-revoke":q.add_argument("--reason",required=True,choices=["WITHDRAWN","DRIFT","INCIDENT"])
        if name=="revoke":q.add_argument("--revocation",required=True,type=Path)
        if name=="consume":q.add_argument("--mandate-id",required=True)
    args=p.parse_args()
    try:
        trust=a.read_model(ApprovalTrust,args.trust)
        if args.action=="trust-pin":print(digest(trust));return 0
        w.eq(digest(trust),args.trust_sha256)
        evidence_der=g15.key_der(args.evidence_public_key);approval_der=g15.key_der(args.approval_public_key)
        a.pinned(trust,evidence_der,approval_der)
        action=args.action
        if action=="sign-revoke":
            signed=a.read_model(SignedMandate,args.mandate)
            rev=a.sign_revoke(signed,trust,approval_der,args.reason,args.confirm,args.private_key)
            output(args.output,rev);emit({"status":"REVOCATION_SIGNED_NOT_REGISTERED","mandate_id":rev.payload.mandate_id,"deployment_authorized":False})
            return 0
        if action in ("status","revoke"):
            with g15.ledger(args.journal) as jfd:
                if action=="status":
                    hist,n,h=a.history(jfd,trust,approval_der,args.journal_head);t=a.nowstr(a.clock)
                    items=[{"mandate_id":mid,"state":"EXPIRED" if s=="ACTIVE" and t>=m.payload.expires_at else s,
                            "decision":m.payload.decision,"plan_sha256":m.payload.binding.plan_sha256,
                            "expires_at":m.payload.expires_at} for mid,(m,s) in sorted(hist.records.items())]
                    emit({"status":"JOURNAL_VERIFIED","sequence":n,"head_sha256":h,"mandates":items,"deployment_authorized":False})
                else:
                    rev=a.read_model(SignedRevocation,args.revocation);head,n=a.revoke(jfd,trust,approval_der,args.journal_head,rev)
                    emit({"status":"MANDATE_REVOKED","sequence":n,"head_sha256":head,"mandate_id":rev.payload.mandate_id,
                          "approval_granted":False,"deployment_authorized":False})
            return 0
        # Order all locks evidence -> journal. Independent anchor inputs required.
        with g15.ledger(args.evidence_ledger) as efd:
            payload,seq=a.verified_evidence(efd,evidence_der,trust,args.evidence_head)
            review=a.read_model(ReviewSnapshot,args.review,aliases=True)
            binding=a.bind(review,payload,seq,args.evidence_head,trust)
            if action=="preview":emit(summary(trust,review,binding));return 0
            if action=="sign":
                w.need(not args.private_key.resolve().is_relative_to(args.evidence_ledger.resolve()),"KEY_IN_EVIDENCE_LEDGER")
                signed=a.sign(trust,approval_der,review,binding,args.decision,args.confirm,args.private_key,ttl=args.ttl)
                output(args.output,signed)
                emit({"status":"MANDATE_SIGNED_NOT_REGISTERED","mandate_id":signed.payload.mandate_id,
                      "decision":signed.payload.decision,"expires_at":signed.payload.expires_at,
                      "mandate_sha256":a.file_digest(signed),"deployment_authorized":False})
                return 0
            w.need(args.journal.resolve()!=args.evidence_ledger.resolve(),"SEPARATE_JOURNAL")
            with g15.ledger(args.journal) as jfd:
                if action=="register":
                    signed=a.read_model(SignedMandate,args.mandate)
                    head,n=a.register(jfd,trust,approval_der,args.journal_head,signed,review,binding)
                    emit({"status":"MANDATE_REGISTERED" if signed.payload.decision=="APPROVE" else "MANDATE_DENIED",
                          "sequence":n,"head_sha256":head,"mandate_id":signed.payload.mandate_id,
                          "approval_granted":signed.payload.decision=="APPROVE","deployment_authorized":False})
                else:
                    from scripts.operations.gate16_live import live_check
                    head,n,h=a.consume(jfd,trust,approval_der,args.journal_head,args.mandate_id,review,binding,live_check)
                    emit({"status":"HANDOFF_CONSUMED_NO_DEPLOYMENT","sequence":n,"head_sha256":head,
                          "handoff":h.model_dump(mode="json"),"deployment_authorized":False})
            return 0
    except Exception:
        # Never echo private plan metadata, cloud state, credential or raw exceptions.
        print("GATE16_BLOCKED; inspect trusted prerequisites and independent anchors",file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())

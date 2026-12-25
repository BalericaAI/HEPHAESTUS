#!/usr/bin/env python3
"""OFF-HOST ONLY. One signed exact-plan attempt; no agent, destroy or replan path."""
import argparse,contextlib,os,select,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from core.contract_io import digest
from schemas.approval import ApprovalTrust,ReviewSnapshot
from schemas.execution import ExecutionTrust,SignedExecution,SignedCancellation
from schemas.common import parse_time
from scripts.operations import gate15_ledger as l,gate16_authority as a,gate17_authority as auth,gate17_role as role
from scripts.operations import gate17_toolchain as tc,gate17_live as live
from scripts.operations.gate16_mandate import output,emit
from security.gate15 import wire as w

def common(q):
    for name in ("approval-trust","execution-trust","evidence-public-key","approval-public-key"):
        q.add_argument("--"+name,required=True,type=Path)
    for name in ("approval-trust-sha256","execution-trust-sha256"):
        q.add_argument("--"+name,required=True)
def evidence(q):
    for name in ("evidence-ledger","authority-journal","review"):q.add_argument("--"+name,required=True,type=Path)
    for name in ("evidence-head","authority-head","mandate-id"):q.add_argument("--"+name,required=True)
def journal(q):
    q.add_argument("--execution-journal",required=True,type=Path);q.add_argument("--execution-head",required=True)
def sign_params(q):
    q.add_argument("--private-key",required=True,type=Path);q.add_argument("--confirm",required=True);q.add_argument("--output",required=True,type=Path)
def read_trust(args):
    approval=a.read_model(ApprovalTrust,args.approval_trust);w.eq(digest(approval),args.approval_trust_sha256)
    trust=a.read_model(ExecutionTrust,args.execution_trust);w.eq(digest(trust),args.execution_trust_sha256)
    role.check_trust(trust,approval)
    ed=l.key_der(args.evidence_public_key);ad=l.key_der(args.approval_public_key);a.pinned(approval,ed,ad)
    return approval,trust,ed,ad

def ack(head,n):
    # Deliberate operator pause: independent anchor must be recorded before
    # any AWS mutation credential is obtained. No noninteractive bypass.
    emit({"status":"ATTEMPT_RECORDED_AWAITING_INDEPENDENT_ANCHOR","sequence":n,"head_sha256":head,"apply_invoked":False})
    if not sys.stdin.isatty():return False
    print("Record the exact ATTEMPTED head independently. Type ACK "+head+" within 30 seconds:",file=sys.stderr,flush=True)
    r,_,_=select.select([sys.stdin],[],[],30)
    return bool(r) and sys.stdin.readline().rstrip("\n")=="ACK "+head

def remaining(ticket,review):
    from datetime import timedelta
    end=min(parse_time(ticket.payload.expires_at),parse_time(review.captured_at)+timedelta(seconds=120))
    remain=(end-a.clock()).total_seconds();w.need(remain>0,"EXECUTION_DEADLINE");return remain

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="action",required=True)
    q=s.add_parser("role-bundle");q.add_argument("--approval-trust",required=True,type=Path);q.add_argument("--approval-trust-sha256",required=True)
    q.add_argument("--executor-role-arn",required=True);q.add_argument("--window-starts-at",required=True);q.add_argument("--window-expires-at",required=True)
    q=s.add_parser("trust-pin");q.add_argument("--execution-trust",required=True,type=Path)
    for action in ("preview","authorize","execute","sign-cancel","cancel","status"):
        q=s.add_parser(action);common(q)
        if action in ("preview","authorize","execute"):evidence(q)
        if action in ("preview","authorize","execute","cancel","status"):journal(q)
        if action in ("authorize","sign-cancel"):sign_params(q)
        if action in ("execute","sign-cancel","cancel"):q.add_argument("--ticket",type=Path,required=True)
        if action=="sign-cancel":q.add_argument("--reason",choices=["WITHDRAWN","DRIFT","INCIDENT"],required=True)
        if action=="cancel":q.add_argument("--cancellation",required=True,type=Path)
        if action=="execute":
            for arg in ("encrypted-plan","recipient-cert","recipient-private-key","work-parent"):q.add_argument("--"+arg,required=True,type=Path)
            q.add_argument("--confirm",required=True)
    x=p.parse_args()
    try:
        if x.action=="role-bundle":
            ap=a.read_model(ApprovalTrust,x.approval_trust);w.eq(digest(ap),x.approval_trust_sha256)
            b=role.bundle(ap,x.executor_role_arn,x.window_starts_at,x.window_expires_at);emit({"bundle":b,"bundle_sha256":role.bundle_pin(b)})
            return 0
        if x.action=="trust-pin":print(digest(a.read_model(ExecutionTrust,x.execution_trust)));return 0
        ap,tr,ed,ad=read_trust(x)
        if x.action=="sign-cancel":
            ticket=a.read_model(SignedExecution,x.ticket)
            output(x.output,auth.sign_cancel(ticket,ap,tr,ad,x.reason,x.confirm,x.private_key))
            emit({"status":"CANCELLATION_SIGNED_NOT_REGISTERED","execution_id":ticket.payload.execution_id});return 0
        if x.action in ("status","cancel"):
            with l.ledger(x.execution_journal) as fd:
                if x.action=="status":
                    h,n=auth.history(fd,ap,tr,ad,x.execution_head)
                    emit({"status":"EXECUTION_JOURNAL_VERIFIED","sequence":n,"head_sha256":x.execution_head,
                        "records":[{"execution_id":k,"state":v[1],"plan_sha256":v[0].payload.binding.plan_sha256}
                         for k,v in sorted(h.records.items())]})
                else:
                    t=a.read_model(SignedExecution,x.ticket);c=a.read_model(SignedCancellation,x.cancellation)
                    h,n=auth.append(fd,ap,tr,ad,x.execution_head,t,"CANCELLED",cancel=c)
                    emit({"status":"EXECUTION_CANCELLED","sequence":n,"head_sha256":h})
            return 0
        # All commands acquire locks in evidence -> approval -> execution order.
        w.need(len({x.evidence_ledger.resolve(),x.authority_journal.resolve(),x.execution_journal.resolve()})==3,"SEPARATE_LEDGERS")
        with l.ledger(x.evidence_ledger) as efd,l.ledger(x.authority_journal) as afd,l.ledger(x.execution_journal) as xfd:
            review=a.read_model(ReviewSnapshot,x.review,aliases=True)
            m,h,b=auth.context(efd,afd,ap,ed,ad,x.evidence_head,x.authority_head,review,x.mandate_id)
            hist,n=auth.history(xfd,ap,tr,ad,x.execution_head)
            w.need(not hist.used&{m.payload.mandate_id,b.plan_id,b.plan_sha256,b.thread_id,b.request_id,b.trace_id},"EXECUTION_ALREADY_CLOSED")
            if x.action=="preview":
                emit({"status":"EXECUTION_REVIEW_ONLY","mandate_id":m.payload.mandate_id,
                    "binding":b.model_dump(mode="json"),"selection":review.metadata.selection.model_dump(mode="json"),
                    "handoff_sha256":a.file_digest(h),"execution_head":x.execution_head,"deployment_authorized":False})
                return 0
            if x.action=="authorize":
                for path in (x.evidence_ledger,x.authority_journal,x.execution_journal):
                    w.need(not x.private_key.resolve().is_relative_to(path.resolve()),"KEY_IN_LEDGER")
                t=auth.sign(ap,tr,ad,m,h,b,review,x.authority_head,x.execution_head,x.confirm,x.private_key)
                output(x.output,t);emit({"status":"EXECUTION_TICKET_SIGNED_NOT_ATTEMPTED","execution_id":t.payload.execution_id,
                    "expires_at":t.payload.expires_at,"ticket_sha256":a.file_digest(t),"apply_invoked":False});return 0
            t=a.read_model(SignedExecution,x.ticket)
            auth.bind_ticket(t,ap,tr,ad,m,h,b,review,x.authority_head,x.execution_head)
            w.eq(x.confirm,"EXECUTE "+b.plan_sha256+" "+m.payload.mandate_id)
            w.need(sys.stdin.isatty() and os.geteuid()!=0 and not Path("/etc/heph/settings.json").exists(),"INDEPENDENT_INTERACTIVE_OPERATOR_REQUIRED")
            # Work parent is dedicated private encrypted storage, not a runtime directory.
            from agents.validation_agent import private_dir
            private_dir(x.work_parent);raw=tc.decrypt(x.encrypted_plan,x.recipient_cert,x.recipient_private_key)
            w.eq(w.sha(raw),b.plan_sha256)
            # Persistent restricted work directory, especially for any ambiguous
            # local recovery state emitted by Terraform. Never auto-delete.
            work=Path(tempfile.mkdtemp(prefix="gate17-"+t.payload.execution_id+"-",dir=x.work_parent))
            tw=tc.Work(work,tc.TOOLCHAIN,review,ap,tr,raw);aws=live.Live(ap,tr,review,b)
            try:
                def prepare():
                    tw.prepare(limit=remaining(t,review));aws.prepare(tw.lineage)
                def pre_apply():
                    creds=aws.assume(t.payload.execution_id)
                    tw.init_backend(creds,remaining(t,review))
                    aws.check_current(tw.lineage);tw.recheck()
                new,n,result=auth.attempt(xfd,ap,tr,ad,x.execution_head,t,m,review,prepare=prepare,acknowledge=ack,
                    pre_apply=pre_apply,apply=tw.apply,postcheck=lambda:aws.post(tw.lineage))
                emit({"status":result.status,"sequence":n,"head_sha256":new,"execution_id":t.payload.execution_id,
                    "result":result.model_dump(mode="json"),"private_work_directory":str(work)})
                return 0 if result.status=="APPLIED_VERIFIED" else 3
            finally:tw.clear();aws.close()
    except Exception:
        print("GATE17_BLOCKED_OR_UNCERTAIN; check independent journal and protected work directory; NEVER RETRY APPLY",file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())

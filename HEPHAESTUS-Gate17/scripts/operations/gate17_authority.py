"""Independent execution decision and anchored one-attempt journal."""
from datetime import timedelta
from uuid import uuid4
from schemas.common import parse_time,stamp
from schemas.approval import JournalEvent,MAX_SNAPSHOT_AGE
from schemas.execution import *
from core.contract_io import digest
from scripts.operations import gate15_ledger as ledger, gate16_authority as a,gate17_role as role
from security.gate15 import wire as w
TICKET_DOMAIN=b"HEPHAESTUS\0GATE17\0EXECUTION\0V1\0"
CANCEL_DOMAIN=b"HEPHAESTUS\0GATE17\0CANCELLATION\0V1\0"

def context(efd,afd,approval,eder,ader,ehead,ahead,review,mandate_id,*,now=a.clock):
    payload,seq=a.verified_evidence(efd,eder,approval,ehead)
    b=a.bind(review,payload,seq,ehead,approval,now=now)
    hist,n,head=a.history(afd,approval,ader,ahead)
    m,state=hist.records[mandate_id]
    w.eq(state,"CONSUMED");p=m.payload;a.current_mandate(p,a.nowstr(now))
    w.eq(b,p.binding)
    # Require exact latest journal event; unrelated advancement forces stop.
    raw=ledger.read_file(f"{n:08d}.json",dirfd=afd,private=True)
    ev=a.strict(JournalEvent,raw);w.eq(w.sha(raw),head);w.eq(ev.event,"CONSUMED")
    h=ev.handoff;w.eq(h.mandate_id,mandate_id);w.eq(h.binding,b)
    w.eq(h.mandate_sha256,a.file_digest(m))
    w.need(review.captured_at>h.consumed_at,"POST_HANDOFF_REVIEW_REQUIRED")
    return m,h,b

def sign(approval,trust,der,m,h,b,review,ahead,xhead,confirm,private,*,now=a.clock):
    role.check_trust(trust,approval);w.eq(w.sha(der),approval.approval_key_sha256)
    w.eq(confirm,"EXECUTE "+b.plan_sha256+" "+m.payload.mandate_id)
    issue=parse_time(a.nowstr(now));w.need(stamp(issue)>=trust.window_starts_at,"WINDOW_NOT_OPEN");end=min(issue+timedelta(seconds=MAX_TICKET_AGE),
        parse_time(m.payload.expires_at),parse_time(trust.window_expires_at))
    a.age(stamp(issue),review.captured_at,MAX_SNAPSHOT_AGE)
    p=ExecutionTicket(schema_version="HEPH-GATE17-TICKET-1",execution_id="exec-"+uuid4().hex,
       execution_trust_sha256=digest(trust),approval_trust_sha256=digest(approval),execution_journal_id=trust.execution_journal_id,
       prior_execution_head=xhead,authority_head=ahead,mandate_id=m.payload.mandate_id,mandate_sha256=a.file_digest(m),
       handoff_sha256=a.file_digest(h),binding=b,review_snapshot_sha256=a.review_hash(review),
       issued_at=stamp(issue),expires_at=stamp(end),purpose="APPLY_EXACT_SAVED_PLAN_ONCE",change_window_confirmed=True)
    return SignedExecution(payload=p,signature_hex=a.crypto(p,der,TICKET_DOMAIN,private=private))

def verify(ticket,approval,trust,der):
    p=ticket.payload;role.check_trust(trust,approval)
    w.eq(w.sha(der),approval.approval_key_sha256)
    w.eq(p.execution_trust_sha256,digest(trust));w.eq(p.approval_trust_sha256,digest(approval))
    w.eq(p.execution_journal_id,trust.execution_journal_id)
    w.eq(p.binding.scope,approval.target.scope)
    w.eq(p.binding.release_sha256,approval.release_sha256);w.eq(p.binding.host_sha256,approval.host_sha256)
    w.eq(p.binding.policy_bundle_sha256,approval.policy_bundle_sha256)
    w.need(trust.window_starts_at<=p.issued_at<p.expires_at<=trust.window_expires_at,"WINDOW_CLOSED")
    a.crypto(p,der,TICKET_DOMAIN,signature=bytes.fromhex(ticket.signature_hex));return p

def current(ticket,mandate,now):
    t=a.nowstr(now);p=ticket.payload
    w.need(p.issued_at<=t<p.expires_at and p.expires_at<=mandate.payload.expires_at,"TICKET_EXPIRED")
    a.current_mandate(mandate.payload,t)

def bind_ticket(ticket,approval,trust,der,m,h,b,review,ahead,xhead,*,now=a.clock):
    p=verify(ticket,approval,trust,der)
    for actual,expected in ((p.authority_head,ahead),(p.prior_execution_head,xhead),(p.mandate_id,m.payload.mandate_id),
      (p.mandate_sha256,a.file_digest(m)),(p.handoff_sha256,a.file_digest(h)),(p.binding,b),
      (p.review_snapshot_sha256,a.review_hash(review))):w.eq(actual,expected)
    w.need(h.consumed_at<=p.issued_at and review.captured_at<=p.issued_at,"TICKET_CLOCK")
    current(ticket,m,now);a.age(a.nowstr(now),review.captured_at,MAX_SNAPSHOT_AGE)
    return p

def sign_cancel(ticket,approval,trust,der,reason,confirm,private,*,now=a.clock):
    p=verify(ticket,approval,trust,der);w.eq(confirm,"CANCEL "+p.execution_id)
    t=a.nowstr(now);w.need(t>=p.issued_at,"CANCEL_CLOCK")
    r=Cancellation(schema_version="HEPH-GATE17-CANCEL-1",ticket_sha256=a.file_digest(ticket),execution_id=p.execution_id,
        trust_sha256=digest(trust),cancelled_at=t,reason=reason)
    return SignedCancellation(payload=r,signature_hex=a.crypto(r,der,CANCEL_DOMAIN,private=private))

def verify_cancel(cancel,ticket,trust,der):
    p=cancel.payload;w.eq(p.ticket_sha256,a.file_digest(ticket));w.eq(p.execution_id,ticket.payload.execution_id)
    w.eq(p.trust_sha256,digest(trust));w.need(p.cancelled_at>=ticket.payload.issued_at,"CANCEL_CLOCK")
    a.crypto(p,der,CANCEL_DOMAIN,signature=bytes.fromhex(cancel.signature_hex))

class History:
    def __init__(self):self.records={};self.used=set();self.last=None
    def add(self,ev,approval,trust,der,previous):
        w.eq(ev.journal_id,trust.execution_journal_id);w.eq(ev.trust_sha256,digest(trust))
        p=verify(ev.ticket,approval,trust,der)
        w.need(self.last is None or self.last<=ev.recorded_at,"JOURNAL_CLOCK");self.last=ev.recorded_at
        ids={p.execution_id,p.mandate_id,p.binding.plan_id,p.binding.plan_sha256,p.binding.thread_id,p.binding.request_id,p.binding.trace_id}
        if ev.event in ("ATTEMPTED","CANCELLED"):
            if ev.event=="ATTEMPTED":
                w.eq(p.prior_execution_head,previous)
                w.need(p.issued_at<=ev.recorded_at<p.expires_at,"ATTEMPT_CLOCK")
            w.need(not self.used&ids,"EXECUTION_ALREADY_CLOSED")
            if ev.event=="CANCELLED":
                verify_cancel(ev.cancellation,ev.ticket,trust,der)
                w.need(ev.cancellation.payload.cancelled_at<=ev.recorded_at,"CANCEL_FUTURE")
            self.used|=ids;self.records[p.execution_id]=(ev.ticket,ev.event)
        else:
            prev,state=self.records[p.execution_id];w.eq(state,"ATTEMPTED");w.eq(prev,ev.ticket)
            w.eq(ev.result.finished_at,ev.recorded_at)
            self.records[p.execution_id]=(prev,ev.result.status)

def history(fd,approval,trust,der,head):
    w.match(head,w.HEX);names=sorted(set(__import__("os").listdir(fd))- {".lock"})
    w.need(len(names)<=10000,"EXECUTION_JOURNAL_LIMIT")
    previous=w.ZERO;hist=History()
    for i,name in enumerate(names,1):
        w.eq(name,f"{i:08d}.json");raw=ledger.read_file(name,dirfd=fd,private=True)
        ev=a.strict(ExecutionEvent,raw);w.eq(ev.sequence,i);w.eq(ev.previous_sha256,previous)
        hist.add(ev,approval,trust,der,previous);previous=w.sha(raw)
    w.eq(previous,head);return hist,len(names)

def append(fd,approval,trust,der,head,ticket,event,*,cancel=None,result=None,now=a.clock):
    hist,n=history(fd,approval,trust,der,head);w.need(n<10000,"JOURNAL_LIMIT")
    t=result.finished_at if event=="RESULT" else a.nowstr(now)
    ev=ExecutionEvent(schema_version="HEPH-GATE17-JOURNAL-1",journal_id=trust.execution_journal_id,
        trust_sha256=digest(trust),sequence=n+1,previous_sha256=head,recorded_at=t,event=event,ticket=ticket,cancellation=cancel,result=result)
    hist.add(ev,approval,trust,der,head)
    a.age(a.nowstr(now),t,5)
    if event=="ATTEMPTED":w.need(a.nowstr(now)<ticket.payload.expires_at,"TICKET_EXPIRED")
    raw=a.dump(ev);ledger.write_record(fd,f"{n+1:08d}.json",raw)
    new=w.sha(raw);history(fd,approval,trust,der,new);return new,n+1

def attempt(fd,approval,trust,der,head,ticket,m,review,*,prepare,acknowledge,pre_apply,apply,postcheck,now=a.clock):
    """Caller holds all three ledger locks; trusted functions/no arbitrary command."""
    current(ticket,m,now)
    # Preflight before start may use read-only reviewer, never mutation credentials.
    prepare()
    current(ticket,m,now);a.age(a.nowstr(now),review.captured_at,MAX_SNAPSHOT_AGE)
    started,n=append(fd,approval,trust,der,head,ticket,"ATTEMPTED",now=now)
    invoking=False
    try:
        # A human records this head independently before any deployment credential.
        w.need(acknowledge(started,n),"ANCHOR_NOT_ACKNOWLEDGED")
        current(ticket,m,now)
        a.age(a.nowstr(now),review.captured_at,MAX_SNAPSHOT_AGE)
        pre_apply()
        current(ticket,m,now);a.age(a.nowstr(now),review.captured_at,MAX_SNAPSHOT_AGE)
        invoking=True
        apply()
        state,instance=postcheck()
        status="APPLIED_VERIFIED"
    except Exception:
        status="APPLY_UNCERTAIN" if invoking else "ABORTED_BEFORE_APPLY"
        state=instance=None
    # On a kill or journal failure, ATTEMPTED alone is uncertain. Never retry.
    result=ApplyResult(status=status,finished_at=a.nowstr(now),apply_invoked=invoking,state_sha256=state,instance_sha256=instance)
    new,n=append(fd,approval,trust,der,started,ticket,"RESULT",result=result,now=now)
    return new,n,result

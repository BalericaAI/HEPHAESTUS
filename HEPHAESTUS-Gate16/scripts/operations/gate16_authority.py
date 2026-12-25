"""Off-host decision, signature, binding and durable single-use broker primitives."""
import datetime as dt
from pathlib import Path
import os
import tempfile
from uuid import uuid4
from core.contract_io import canonical_bytes,parse_contract,digest
from core.request_boundary import assert_create_only
from core.planner_toolchain import PROVIDER_SHA
from schemas.common import parse_time,stamp
from schemas.approval import *
from security.gate15 import wire as w
from scripts.operations import gate15_ledger as g15

D_MANDATE=b"HEPHAESTUS\0GATE16\0HUMAN-MANDATE\0V1\0"
D_REVOKE=b"HEPHAESTUS\0GATE16\0REVOCATION\0V1\0"

def clock():return dt.datetime.now(dt.timezone.utc)
def nowstr(now):return stamp(now())
def age(current,earlier,limit):
    w.need(0<=(parse_time(current)-parse_time(earlier)).total_seconds()<=limit,"STALE_OR_FUTURE")
def strict(model,raw,*,aliases=False):
    obj=w.load(raw,canonical=True)
    val=parse_contract(model,raw)
    w.eq(obj,val.model_dump(mode="json",by_alias=aliases))
    return val
def read_model(model,path,*,aliases=False):
    return strict(model,g15.read_file(path,private=True),aliases=aliases)
def dump(model):return canonical_bytes(model)+b"\n"
def file_digest(model):return w.sha(dump(model))
def review_obj(review):return review.model_dump(mode="json",by_alias=True)
def review_hash(review):return w.sha(w.canon(review_obj(review))+b"\n")

def crypto(payload,der,domain,*,signature=None,private=None):
    msg=domain+canonical_bytes(payload)
    with tempfile.TemporaryDirectory(prefix="heph16-crypto-") as tmp:
        d=Path(tmp);(d/"message").write_bytes(msg);(d/"public.der").write_bytes(der)
        if private is not None:
            g15.read_file(private,65536,private=True)
            signature=g15.command(["pkeyutl","-sign","-rawin","-inkey",str(private),"-in",str(d/"message")])
        w.need(type(signature) is bytes and len(signature)==64,"SIGNATURE_SIZE")
        (d/"signature").write_bytes(signature)
        g15.command(["pkeyutl","-verify","-rawin","-pubin","-keyform","DER","-inkey",str(d/"public.der"),
                     "-in",str(d/"message"),"-sigfile",str(d/"signature")])
        return signature.hex()

def pinned(trust,evidence_der,approval_der):
    w.eq(w.sha(evidence_der),trust.evidence_key_sha256);w.eq(w.sha(approval_der),trust.approval_key_sha256)
    w.need(evidence_der!=approval_der,"SEPARATE_KEYS")

def verified_evidence(fd,der,trust,head):
    seq,actual,_,_=g15.verify(fd,der,trust.evidence_key_sha256,trust.evidence_chain_id,head)
    w.need(seq>0,"EVIDENCE_REQUIRED")
    raw=g15.read_file(f"{seq:08d}.json",dirfd=fd,private=True)
    w.eq(w.sha(raw),actual)
    payload=w.record_payload(w.load(raw,canonical=True)["payload"])
    return payload,seq

def bind(review,ledger_payload,seq,head,trust,*,now=clock):
    """Verify typed exact metadata against full, pinned latest Gate15 record."""
    current=nowstr(now)
    r=review_obj(review);ev=w.evidence(ledger_payload["evidence"]);rec=ev["review"];claims=rec["claims"]
    w.eq(ledger_payload["chain_id"],trust.evidence_chain_id);w.eq(ledger_payload["key_sha256"],trust.evidence_key_sha256)
    w.eq(ledger_payload["sequence"],seq)
    w.eq(review.evidence_sha256,w.sha(w.canon(ev)+b"\n"))
    for k in ("host_sha256","release_sha256","settings_sha256"):w.eq(r[k],rec[k])
    w.eq(r["thread_id"],claims["thread_id"])
    w.eq(review.host_sha256,trust.host_sha256);w.eq(review.release_sha256,trust.release_sha256)
    w.eq(rec["claims"]["policy_bundle_sha256"],trust.policy_bundle_sha256)
    age(current,review.captured_at,MAX_SNAPSHOT_AGE)
    age(current,ledger_payload["sealed_at"],MAX_PLAN_AGE)
    age(current,rec["observed_at"],MAX_PLAN_AGE)
    w.need(rec["observed_at"]<=review.captured_at,"REVIEW_BEFORE_OBSERVATION")
    for name,value in r["metadata"].items():w.eq(w.sha(w.canon(value)),rec["files"][name])
    m=review.metadata;art,s,p,sel,manifest=(m.artifact,m.summary,m.receipt,m.selection,m.manifest)
    for obj in (art,s,p,sel):
        w.eq(obj.scope.model_dump(mode="json"),trust.target.scope.model_dump(mode="json"))
        w.eq(obj.request_id,claims["request_id"]);w.eq(obj.trace_id,claims["trace_id"])
    for obj in (art,s,p):w.eq(obj.plan_id,claims["plan_id"])
    w.eq(art.plan_sha256,claims["plan_sha256"]);w.eq(art.config_sha256,claims["config_sha256"])
    w.eq(digest(p),claims["receipt_sha256"]);w.eq(digest(p.policy),claims["policy_receipt_sha256"])
    w.eq(digest(manifest),art.config_sha256);w.eq(digest(sel),manifest.module_selection_sha256)
    w.eq(digest(sel),art.module_selection_sha256);w.eq(digest(s),art.summary_sha256)
    w.eq(p.artifact_sha256,digest(art));w.eq(p.created_at,art.created_at)
    w.eq(p.release_sha256,trust.release_sha256);w.eq(p.bound_config_sha256,art.config_sha256)
    w.eq(p.provider_zip_sha256,PROVIDER_SHA)
    w.eq(p.policy.plan_sha256,art.plan_sha256);w.eq(p.policy.selection_sha256,digest(sel))
    w.eq(p.policy.policy_bundle_sha256,trust.policy_bundle_sha256)
    w.eq(p.empty_state_identity_sha256,rec["state_identity_sha256"])
    w.eq(art.source_commit,trust.catalog_pin.revision);w.eq(p.catalog_revision,trust.catalog_pin.revision)
    w.eq(sel.catalog_revision,trust.catalog_pin.revision);w.eq(sel.catalog_sha256,trust.catalog_pin.catalog_sha256)
    w.eq(sel.module_sha256,trust.catalog_pin.module_sha256)
    x=sel.parameters;t=trust.target
    w.need(x.vpc_id==t.workload_vpc_id and x.subnet_id in t.subnet_ids and
           x.security_group_id in t.security_group_ids and x.ami_id in t.ami_ids,"UNAPPROVED_TARGET")
    assert_create_only(s)
    age(current,art.created_at,MAX_PLAN_AGE);w.need(art.created_at<=rec["observed_at"],"PLAN_CLOCK")
    stable={k:v for k,v in r.items() if k!="captured_at"}
    return PlanBinding(scope=art.scope,thread_id=review.thread_id,plan_id=art.plan_id,request_id=art.request_id,
        trace_id=art.trace_id,created_at=art.created_at,plan_sha256=art.plan_sha256,config_sha256=art.config_sha256,
        receipt_sha256=digest(p),policy_receipt_sha256=digest(p.policy),policy_bundle_sha256=p.policy.policy_bundle_sha256,
        selection_sha256=digest(sel),state_identity_sha256=p.empty_state_identity_sha256,release_sha256=review.release_sha256,
        host_sha256=review.host_sha256,settings_sha256=review.settings_sha256,evidence_sha256=review.evidence_sha256,
        evidence_head_sha256=head,evidence_sequence=seq,review_content_sha256=w.sha(w.canon(stable)))

def sign(trust,der,review,binding,decision,confirm,private,*,ttl=MAX_MANDATE_TTL,now=clock):
    w.eq(w.sha(der),trust.approval_key_sha256)
    w.need(decision in ("APPROVE","DENY"),"DECISION")
    w.eq(confirm,decision+" "+binding.plan_sha256)
    w.integer(ttl,1,MAX_MANDATE_TTL)
    issue=parse_time(nowstr(now));end=min(issue+dt.timedelta(seconds=ttl),parse_time(binding.created_at)+dt.timedelta(seconds=MAX_PLAN_AGE))
    p=Mandate(schema_version="HEPH-GATE16-MANDATE-1",mandate_id="mandate-"+uuid4().hex,trust_sha256=digest(trust),
        approver_id=trust.approver_id,key_sha256=trust.approval_key_sha256,binding=binding,
        review_snapshot_sha256=review_hash(review),review_captured_at=review.captured_at,
        issued_at=stamp(issue),expires_at=stamp(end),decision=decision,purpose="PLAN_HANDOFF_ONLY",deployment_authorized=False)
    return SignedMandate(payload=p,signature_hex=crypto(p,der,D_MANDATE,private=private))

def verify_mandate(signed,trust,der):
    p=signed.payload
    w.eq(p.trust_sha256,digest(trust));w.eq(p.approver_id,trust.approver_id)
    w.eq(p.key_sha256,trust.approval_key_sha256);w.eq(w.sha(der),trust.approval_key_sha256)
    w.eq(p.binding.release_sha256,trust.release_sha256);w.eq(p.binding.host_sha256,trust.host_sha256)
    w.eq(p.binding.policy_bundle_sha256,trust.policy_bundle_sha256)
    w.eq(p.binding.scope.model_dump(mode="json"),trust.target.scope.model_dump(mode="json"))
    crypto(p,der,D_MANDATE,signature=bytes.fromhex(signed.signature_hex))
    return p

def current_mandate(p,t):
    w.need(p.issued_at<=t<p.expires_at,"MANDATE_EXPIRED_OR_FUTURE")

def sign_revoke(signed,trust,der,reason,confirm,private,*,now=clock):
    p=verify_mandate(signed,trust,der)
    w.eq(p.decision,"APPROVE");w.eq(confirm,"REVOKE "+p.mandate_id)
    when=nowstr(now);w.need(p.issued_at<=when,"REVOKE_CLOCK")
    r=Revocation(schema_version="HEPH-GATE16-REVOKE-1",mandate_id=p.mandate_id,mandate_sha256=file_digest(signed),
        trust_sha256=digest(trust),approver_id=trust.approver_id,key_sha256=trust.approval_key_sha256,
        revoked_at=when,reason=reason)
    return SignedRevocation(payload=r,signature_hex=crypto(r,der,D_REVOKE,private=private))

def verify_revocation(signed,mandate,trust,der):
    p=signed.payload
    w.eq(p.trust_sha256,digest(trust));w.eq(p.approver_id,trust.approver_id)
    w.eq(p.key_sha256,trust.approval_key_sha256);w.eq(p.mandate_id,mandate.payload.mandate_id)
    w.eq(p.mandate_sha256,file_digest(mandate));w.need(mandate.payload.issued_at<=p.revoked_at,"REVOKE_CLOCK")
    crypto(p,der,D_REVOKE,signature=bytes.fromhex(signed.signature_hex))
    return p

class History:
    def __init__(self):self.records={};self.seen=set();self.last=None
    def process(self,ev,trust,der):
        if self.last is not None:w.need(self.last<=ev.recorded_at,"JOURNAL_CLOCK")
        self.last=ev.recorded_at
        w.eq(ev.journal_id,trust.journal_id);w.eq(ev.trust_sha256,digest(trust))
        if ev.event=="REGISTERED":
            m=ev.mandate;p=verify_mandate(m,trust,der);current_mandate(p,ev.recorded_at)
            b=p.binding;ids={p.mandate_id,b.thread_id,b.plan_id,b.request_id,b.trace_id,b.plan_sha256}
            w.need(not self.seen&ids,"DECISION_REPLAY")
            self.seen|=ids;self.records[p.mandate_id]=(m,"ACTIVE" if p.decision=="APPROVE" else "DENIED")
        elif ev.event=="REVOKED":
            r=ev.revocation;m,state=self.records[r.payload.mandate_id]
            w.eq(state,"ACTIVE");p=verify_revocation(r,m,trust,der)
            w.need(p.revoked_at<=ev.recorded_at,"REVOKE_FUTURE")
            self.records[p.mandate_id]=(m,"REVOKED")
        else:
            h=ev.handoff;m,state=self.records[h.mandate_id];p=m.payload
            w.eq(state,"ACTIVE");w.eq(p.decision,"APPROVE");current_mandate(p,ev.recorded_at)
            w.eq(h.consumed_at,ev.recorded_at);w.eq(h.mandate_sha256,file_digest(m))
            w.eq(h.binding.model_dump(mode="json"),p.binding.model_dump(mode="json"))
            w.eq(h.live.scope.model_dump(mode="json"),p.binding.scope.model_dump(mode="json"))
            w.eq(h.live.state_identity_sha256,p.binding.state_identity_sha256)
            w.need(h.fresh_review_captured_at>p.review_captured_at and h.fresh_review_captured_at>=p.issued_at,"OLD_REVIEW")
            self.records[h.mandate_id]=(m,"CONSUMED")

def history(fd,trust,der,head):
    w.match(head,w.HEX);w.eq(w.sha(der),trust.approval_key_sha256)
    names=sorted(set(os.listdir(fd))-{".lock"});w.need(len(names)<=10000,"JOURNAL_LIMIT")
    hist=History();previous=w.ZERO
    for i,name in enumerate(names,1):
        w.eq(name,f"{i:08d}.json")
        raw=g15.read_file(name,dirfd=fd,private=True);ev=strict(JournalEvent,raw)
        w.eq(ev.sequence,i);w.eq(ev.previous_sha256,previous)
        hist.process(ev,trust,der);previous=w.sha(raw)
    w.eq(head,previous)
    return hist,len(names),previous

def append_event(fd,trust,der,head,event,*,when,mandate=None,revocation=None,handoff=None,now=clock):
    hist,n,previous=history(fd,trust,der,head)
    w.need(n<10000,"JOURNAL_LIMIT")
    ev=JournalEvent(schema_version="HEPH-GATE16-JOURNAL-1",journal_id=trust.journal_id,trust_sha256=digest(trust),
        sequence=n+1,previous_sha256=previous,recorded_at=when,event=event,
        mandate=mandate,revocation=revocation,handoff=handoff)
    hist.process(ev,trust,der)
    raw=dump(ev);w.need(len(raw)<=w.MAX_WIRE,"JOURNAL_RECORD_LIMIT")
    actual=nowstr(now);age(actual,when,5)
    if event=="REGISTERED":current_mandate(mandate.payload,actual);age(actual,mandate.payload.review_captured_at,MAX_SNAPSHOT_AGE)
    if event=="CONSUMED":
        current_mandate(hist.records[handoff.mandate_id][0].payload,actual)
        age(actual,handoff.fresh_review_captured_at,MAX_SNAPSHOT_AGE);age(actual,handoff.live.checked_at,MAX_LIVE_AGE)
    g15.write_record(fd,f"{n+1:08d}.json",raw);new=w.sha(raw)
    history(fd,trust,der,new)
    return new,n+1

def register(fd,trust,der,head,signed,review,binding,*,now=clock):
    p=verify_mandate(signed,trust,der);t=nowstr(now);current_mandate(p,t)
    w.eq(p.binding.model_dump(mode="json"),binding.model_dump(mode="json"))
    w.eq(p.review_snapshot_sha256,review_hash(review));w.eq(p.review_captured_at,review.captured_at)
    age(t,review.captured_at,MAX_SNAPSHOT_AGE)
    return append_event(fd,trust,der,head,"REGISTERED",when=t,mandate=signed,now=now)

def revoke(fd,trust,der,head,signed,*,now=clock):
    return append_event(fd,trust,der,head,"REVOKED",when=nowstr(now),revocation=signed,now=now)

def consume(fd,trust,der,head,mandate_id,review,binding,live_check,*,now=clock):
    # Caller holds journal and evidence ledger locks across revalidation and append.
    hist,_,_=history(fd,trust,der,head)
    m,state=hist.records[mandate_id];p=m.payload
    w.eq(state,"ACTIVE");current_mandate(p,nowstr(now));w.eq(p.decision,"APPROVE")
    w.eq(p.binding.model_dump(mode="json"),binding.model_dump(mode="json"))
    w.need(review.captured_at>p.review_captured_at and review.captured_at>=p.issued_at,"FRESH_REVIEW_REQUIRED")
    age(nowstr(now),review.captured_at,MAX_SNAPSHOT_AGE)
    check=live_check(review,binding,trust)
    t=nowstr(now);current_mandate(p,t);age(t,binding.created_at,MAX_PLAN_AGE)
    h=Handoff(schema_version="HEPH-GATE16-HANDOFF-1",mandate_id=mandate_id,mandate_sha256=file_digest(m),binding=binding,
        consumed_at=t,fresh_review_snapshot_sha256=review_hash(review),fresh_review_captured_at=review.captured_at,
        live=check,approval_granted=True,handoff_consumed=True,deployment_authorized=False,apply_permitted=False)
    # Durable consumption before any success response; crash never retries effect.
    new,n=append_event(fd,trust,der,head,"CONSUMED",when=t,handoff=h,now=now)
    return new,n,h

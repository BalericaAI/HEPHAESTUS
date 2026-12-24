"""Fail-closed reference-case plan parser. Raw plan JSON never leaves planner."""
import json
from core.contract_io import ContractRejected
from schemas.plan import PlanSummary,ChangeCounts,ResourceChange

ADDRESS="module.workload.aws_instance.this"
PROVIDER="registry.terraform.io/hashicorp/aws"

def reject(code="UNSUPPORTED_PLAN"):raise ContractRejected(code)

def decode(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=16*1024*1024:reject("PLAN_JSON_SIZE")
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:reject("PLAN_DUPLICATE_KEY")
            d[k]=v
        return d
    def constant(_):reject("PLAN_NONFINITE")
    try:obj=json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)
    except (ValueError,RecursionError):reject("PLAN_JSON_INVALID")
    if not isinstance(obj,dict):reject()
    return obj

def same(actual,expected):
    return type(actual) is type(expected) and actual==expected

def has_unknown(v):
    if v is False or v is None:return False
    if isinstance(v,dict):return any(has_unknown(x) for x in v.values())
    if isinstance(v,list):return any(has_unknown(x) for x in v)
    return True

def known(after,unknown,path,expected):
    a,u=after,unknown
    for k in path:
        if u is True:reject("PLAN_CRITICAL_UNKNOWN")
        if isinstance(k,int):
            if not isinstance(a,list) or len(a)!=1:reject("PLAN_CRITICAL_VALUE")
            a=a[k];u=(u[k] if isinstance(u,list) and len(u)>k else False)
        else:
            if not isinstance(a,dict) or k not in a:reject("PLAN_CRITICAL_VALUE")
            a=a[k];u=(u.get(k,False) if isinstance(u,dict) else False)
    if has_unknown(u) or not same(a,expected):
        reject("PLAN_CRITICAL_VALUE")

def resource_addresses(root):
    if not isinstance(root,dict):reject()
    r=root.get("resources",[]);c=root.get("child_modules",[])
    if not isinstance(r,list) or not isinstance(c,list):reject()
    addresses=[]
    for x in r:
        if not isinstance(x,dict) or x.get("mode")!="managed":reject()
        addresses.append(x.get("address"))
    for m in c:addresses.extend(resource_addresses(m))
    return addresses

def validate_plan(raw,selection,plan_id):
    d=decode(raw)
    if (d.get("format_version") not in {"1.0","1.1","1.2"} or d.get("terraform_version")!="1.14.8"
        or d.get("applyable") is not True or d.get("complete") is not True or d.get("errored") is not False):
        reject("PLAN_STATUS_OR_VERSION")
    for key in ("resource_drift","deferred_changes","output_changes","action_invocations"):
        if d.get(key) not in (None,[],{}):reject("PLAN_EXTRA_CHANGES")
    checks=d.get("checks",[])
    if not isinstance(checks,list):reject("PLAN_CHECKS")
    for check in checks:
        if not isinstance(check,dict) or check.get("status")!="pass" or not isinstance(check.get("instances"),list):
            reject("PLAN_CHECKS")
        if any(not isinstance(x,dict) or x.get("status")!="pass" for x in check["instances"]):reject("PLAN_CHECKS")
    prior=((d.get("prior_state") or {}).get("values") or {}).get("root_module") or {}
    if resource_addresses(prior):reject("PLAN_PRIOR_RESOURCES")
    if resource_addresses(d.get("planned_values",{}).get("root_module",{}))!=[ADDRESS]:
        reject("PLAN_RESOURCE_SET")
    changes=d.get("resource_changes")
    if not isinstance(changes,list) or len(changes)!=1:reject()
    r=changes[0]
    if not isinstance(r,dict) or any(r.get(k)!=v for k,v in {
        "address":ADDRESS,"module_address":"module.workload","mode":"managed",
        "type":"aws_instance","name":"this","provider_name":PROVIDER}.items()):reject()
    if any(k in r for k in ("index","deposed","previous_address","action_reason")):reject()
    c=r.get("change")
    if not isinstance(c,dict) or c.get("actions")!=["create"] or "before" not in c or c["before"] is not None:
        reject()
    if any(c.get(k) not in (None,[],{}) for k in ("importing","generated_config","replace_paths")):reject()
    a,u=c.get("after"),c.get("after_unknown")
    if not isinstance(a,dict) or not isinstance(u,dict):reject()
    p=selection.parameters;q=p.requested
    fields={"ami":p.ami_id,"instance_type":q.instance_type,"subnet_id":p.subnet_id,
        "vpc_security_group_ids":[p.security_group_id],"associate_public_ip_address":False,
        "monitoring":True,"source_dest_check":True,"tags":{"Name":q.name,"Project":"HEPHAESTUS",
        "Environment":"dev","ManagedBy":"Terraform","Module":"aws.ec2.private"}}
    fields["volume_tags"]=fields["tags"]
    for k,v in fields.items():known(a,u,[k],v)
    for key,items in {"root_block_device":{"encrypted":True,"volume_type":"gp3",
          "volume_size":q.ebs_size_gb,"delete_on_termination":True},
        "metadata_options":{"http_endpoint":"enabled","http_tokens":"required","http_put_response_hop_limit":1,
          "http_protocol_ipv6":"disabled","instance_metadata_tags":"disabled"},
        "credit_specification":{"cpu_credits":"standard"}}.items():
        for k,v in items.items():known(a,u,[key,0,k],v)
    for k in ("iam_instance_profile","key_name","user_data","user_data_base64"):
        if a.get(k) not in (None,""):reject("PLAN_FORBIDDEN_FIELD")
    # The only returned change is fixed; no values, IDs, names, addresses or raw JSON.
    return PlanSummary(schema_version="1.0",request_id=selection.request_id,
        trace_id=selection.trace_id,scope=selection.scope,plan_id=plan_id,
        counts=ChangeCounts(create=1,update=0,delete=0,replace=0,read=0,no_op=0),
        changes=(ResourceChange(resource_type="aws_instance",action="create"),),redaction_status="REDACTED")

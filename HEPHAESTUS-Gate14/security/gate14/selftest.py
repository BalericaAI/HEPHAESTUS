"""Synthetic native engine challenge; fixed safe fixtures, no AWS or state."""
import copy
import json
from pathlib import Path
from core.policy_gate import scan,PolicyEngineError,R

def fixture():
    address="module.workload.aws_instance.this"
    expected={"ami":"ami-"+"1"*17,"subnet_id":"subnet-"+"2"*17,
              "security_group_id":"sg-"+"3"*17,"instance_type":"t3.micro","ebs_size_gb":30,
              "tags":{"Name":"heph-fixture","Project":"HEPHAESTUS","Environment":"dev",
                      "ManagedBy":"Terraform","Module":"aws.ec2.private"}}
    after={"ami":expected["ami"],"subnet_id":expected["subnet_id"],"vpc_security_group_ids":[expected["security_group_id"]],
           "instance_type":"t3.micro","associate_public_ip_address":False,"source_dest_check":True,"monitoring":True,
           "root_block_device":[{"encrypted":True,"volume_type":"gp3","volume_size":30,"delete_on_termination":True}],
           "metadata_options":[{"http_endpoint":"enabled","http_tokens":"required","http_put_response_hop_limit":1,
                                "http_protocol_ipv6":"disabled","instance_metadata_tags":"disabled"}],
           "tags":expected["tags"],"volume_tags":dict(expected["tags"]),
           "iam_instance_profile":None,"key_name":None,"user_data":None,"user_data_base64":None}
    r={"address":address,"mode":"managed","type":"aws_instance","name":"this","provider_name":"registry.terraform.io/hashicorp/aws"}
    plan={"format_version":"1.2","terraform_version":"1.14.8","applyable":True,"complete":True,"errored":False,
        "planned_values":{"root_module":{"child_modules":[{"address":"module.workload","resources":[{**r,
            "schema_version":1,"values":copy.deepcopy(after),"sensitive_values":{}}]}]}},
        "resource_changes":[{**r,"module_address":"module.workload","change":{"actions":["create"],"before":None,
                       "after":after,"after_unknown":{"id":True,"root_block_device":[{"device_name":True}]}}}]}
    return plan,expected

def cases():
    plan,expected=fixture()
    yield "approved",plan,expected,(True,True,())
    public=copy.deepcopy(plan)
    public["resource_changes"][0]["change"]["after"]["associate_public_ip_address"]=True
    public["planned_values"]["root_module"]["child_modules"][0]["resources"][0]["values"]["associate_public_ip_address"]=True
    yield "public_ip",public,expected,(False,False,("HEPH-003-NETWORK",))
    wrong=copy.deepcopy(plan)
    wrong["resource_changes"][0]["change"]["after"]["subnet_id"]="subnet-"+"9"*17
    wrong["planned_values"]["root_module"]["child_modules"][0]["resources"][0]["values"]["subnet_id"]="subnet-"+"9"*17
    yield "unapproved_subnet",wrong,expected,(True,False,("HEPH-002-TARGET",))

def run(work,*,root=R,require_root=True,runner=None):
    results=[];pin=None
    for name,plan,expected,want in cases():
        kw={} if runner is None else {"runner":runner}
        clean,allow,codes,actual,*_=scan(json.dumps(plan,separators=(",",":")).encode(),expected,work,
                                        root=root,require_root=require_root,**kw)
        if (clean,allow,codes)!=want or (pin is not None and pin!=actual):
            raise PolicyEngineError("POLICY_ENGINE_FAILURE")
        pin=actual
        results.append({"case":name,"checkov_allow":clean,"opa_allow":allow,"opa_codes":list(codes)})
    return {"status":"GATE14_NATIVE_POLICY_PASS","policy_bundle_sha256":pin,
            "cases":results,"deployment_authorized":False,"approval_granted":False}

"""Deterministic Terraform renderer; no subprocess, network, filesystem writes or model."""
from dataclasses import dataclass
import json
import re
from core.catalog import MODULE,TF_FILES,LOCK,descriptor,verify_files
from core.contract_io import canonical_bytes,digest,ContractRejected
from core.request_boundary import bind_design,select_module
from schemas.catalog import RenderManifest
from schemas.desired_state import DesiredState
from schemas.module_selection import ModuleSelection
from schemas.request import InfrastructureRequest
from schemas.inventory import InventorySnapshot

@dataclass(frozen=True)
class RenderedConfig:
    selection: ModuleSelection
    manifest: RenderManifest
    files: tuple[tuple[str,bytes],...]

    @property
    def config_sha256(self):return digest(self.manifest)

def render(request,inventory,desired,*,target,catalog,now):
    # Revalidate complete history even if the caller is an internal specialist.
    request=InfrastructureRequest.model_validate(request,strict=True)
    inventory=InventorySnapshot.model_validate(inventory,strict=True)
    desired=DesiredState.model_validate(desired,strict=True)
    rebound=bind_design(canonical_bytes(desired.design),request=request,inventory=inventory,target=target,now=now)
    if rebound!=desired:raise ContractRejected("DESIRED_STATE_MISMATCH")
    if not re.fullmatch(r"heph-[a-z0-9][a-z0-9-]{0,33}",desired.parameters.name):
        raise ContractRejected("MODULE_NAME_CONSTRAINT")
    catalog=verify_files(dict(catalog.files),catalog.pin)
    selected=select_module(desired,pin=catalog.pin)
    p=selected.parameters
    # Fixed backend type but intentionally no account-specific backend binding.
    # Gate 09 binds the exact state bucket and key through trusted code.
    root={
        "terraform":{"required_version":"= 1.14.8","required_providers":{
            "aws":{"source":"hashicorp/aws","version":"= 6.66.0"}},"backend":{"s3":{}}},
        "provider":{"aws":{"region":selected.scope.region,
            "allowed_account_ids":[selected.scope.account_id]}},
        "module":{"workload":{"source":"./module","name":p.requested.name,
            "instance_type":p.requested.instance_type,"ebs_size_gb":p.requested.ebs_size_gb,
            "ami_id":p.ami_id,"subnet_id":p.subnet_id,"security_group_id":p.security_group_id}}
    }
    root_bytes=(json.dumps(root,sort_keys=True,indent=2,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
    files={ "main.tf.json":root_bytes, LOCK:catalog.bytes_for(LOCK),
        **{"module/"+f:catalog.bytes_for(MODULE+f) for f in TF_FILES}}
    entries=tuple(descriptor(k,v) for k,v in sorted(files.items()))
    manifest=RenderManifest(schema_version="1.0",module_selection_sha256=digest(selected),files=entries)
    return RenderedConfig(selected,manifest,tuple(sorted(files.items())))

def verify_render(rendered,request,inventory,desired,*,target,catalog,now):
    # Gate 09 must regenerate and compare, not accept a digest supplied by an agent.
    expected=render(request,inventory,desired,target=target,catalog=catalog,now=now)
    if rendered!=expected:raise ContractRejected("CONFIG_MISMATCH")
    return expected

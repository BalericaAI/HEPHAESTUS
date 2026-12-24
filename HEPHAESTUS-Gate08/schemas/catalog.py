"""Gate 08's bounded manifest and immutable reference contracts."""
from typing import Annotated, Literal
from pydantic import Field, StringConstraints
from schemas.common import Contract, Envelope, Digest
from core.request_boundary import CatalogPin

CatalogPath = Annotated[str, StringConstraints(min_length=1, max_length=140,
    pattern=r"^[A-Za-z0-9._/-]+$")]

class FileDigest(Contract):
    path: CatalogPath
    sha256: Digest
    size: Annotated[int, Field(ge=1, le=65536)]

class CatalogManifest(Envelope):
    module_id: Literal["aws.ec2.private"]
    module_version: Literal["0.1.0"]
    module_sha256: Digest
    files: Annotated[tuple[FileDigest,...], Field(min_length=1,max_length=20)]

class ModuleMetadata(Envelope):
    module_id: Literal["aws.ec2.private"]
    version: Literal["0.1.0"]
    resource_type: Literal["ec2"]
    environment: Literal["dev"]
    terraform_version: Literal["1.14.8"]
    provider_source: Literal["hashicorp/aws"]
    provider_version: Literal["6.66.0"]

class ModuleConstraints(Envelope):
    instance_types: tuple[Literal["t3.micro"],Literal["t3.small"],Literal["t3.medium"]]
    operating_system: Literal["ubuntu-24.04"]
    subnet_type: Literal["private"]
    public_ip: Literal[False]
    ebs_encrypted: Literal[True]
    ebs_volume_type: Literal["gp3"]
    ebs_min_gib: Literal[20]
    ebs_max_gib: Literal[50]
    imds_tokens: Literal["required"]
    monitoring: Literal[True]
    resource_count: Literal[1]
    requires_approved_references: Literal[True]

class RenderManifest(Envelope):
    module_selection_sha256: Digest
    files: Annotated[tuple[FileDigest,...],Field(min_length=6,max_length=6)]

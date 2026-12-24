"""Gate 05 wire contract primitives. Shapes are not authorization."""
from datetime import datetime, timezone
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

def clean(value: str) -> str:
    if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("empty or control character")
    return value

def utc(value: str) -> str:
    datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return value

def account_id(value: str) -> str:
    if value == "000000000000":
        raise ValueError("placeholder account")
    return value

AccountId = Annotated[str, StringConstraints(pattern=r"^[0-9]{12}$"), AfterValidator(account_id)]
Region = Annotated[str, StringConstraints(pattern=r"^(us|eu|ap|sa|ca|me|af|il|mx)-[a-z]+-[1-9][0-9]?$")]
Timestamp = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"), AfterValidator(utc)]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Commit = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{1,39}$")]
Reference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=512), AfterValidator(clean)]
RequestId = Annotated[str, StringConstraints(pattern=r"^req-[0-9a-f]{32}$")]
InventoryId = Annotated[str, StringConstraints(pattern=r"^inv-[0-9a-f]{32}$")]
PlanId = Annotated[str, StringConstraints(pattern=r"^plan-[0-9a-f]{32}$")]
EventId = Annotated[str, StringConstraints(pattern=r"^evt-[0-9a-f]{32}$")]
TraceId = Annotated[str, StringConstraints(pattern=r"^trace-[0-9a-f]{32}$")]
VpcId = Annotated[str, StringConstraints(pattern=r"^vpc-([0-9a-f]{8}|[0-9a-f]{17})$")]
SubnetId = Annotated[str, StringConstraints(pattern=r"^subnet-([0-9a-f]{8}|[0-9a-f]{17})$")]
GroupId = Annotated[str, StringConstraints(pattern=r"^sg-([0-9a-f]{8}|[0-9a-f]{17})$")]
AmiId = Annotated[str, StringConstraints(pattern=r"^ami-([0-9a-f]{8}|[0-9a-f]{17})$")]
InstanceId = Annotated[str, StringConstraints(pattern=r"^i-([0-9a-f]{8}|[0-9a-f]{17})$")]
VolumeId = Annotated[str, StringConstraints(pattern=r"^vol-([0-9a-f]{8}|[0-9a-f]{17})$")]
RouteTableId = Annotated[str, StringConstraints(pattern=r"^rtb-([0-9a-f]{8}|[0-9a-f]{17})$")]
ResourceId = VpcId | SubnetId | GroupId | AmiId | InstanceId | VolumeId | RouteTableId
Count = Annotated[int, Field(ge=0, le=1000)]

class Contract(BaseModel):
    # Every contained object is itself frozen; use tuples rather than mutable lists/dicts.
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True,
                              validate_default=True, revalidate_instances="always",
                              hide_input_in_errors=True, allow_inf_nan=False)

class Envelope(Contract):
    schema_version: Literal["1.0"]

class Scope(Contract):
    account_id: AccountId
    region: Region
    environment: Literal["dev"]

class Correlated(Envelope):
    request_id: RequestId
    trace_id: TraceId
    scope: Scope

def parse_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

def stamp(now: datetime) -> str:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("clock must be timezone aware")
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

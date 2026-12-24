package heph.gate14

import rego.v1

# The input is produced by the deterministic planner, not an LLM or CLI user.
p := input.plan
expected := input.expected
address := "module.workload.aws_instance.this"
change := p.resource_changes[0].change
after := change.after
unknown := change.after_unknown

valid_plan if {
    p.format_version in {"1.0", "1.1", "1.2"}
    p.terraform_version == "1.14.8"
    p.applyable == true
    p.complete == true
    p.errored == false
    # Independently require the planned managed resource set to match the change.
    resources := [v | walk(p.planned_values.root_module, [_, v]); is_object(v); v.mode == "managed"; is_string(v.address)]
    count(resources) == 1
    resources[0].address == address
    resources[0].type == "aws_instance"
    count(p.resource_changes) == 1
    r := p.resource_changes[0]
    r.address == address
    r.module_address == "module.workload"
    r.mode == "managed"
    r.type == "aws_instance"
    r.name == "this"
    r.provider_name == "registry.terraform.io/hashicorp/aws"
    change.actions == ["create"]
    change.before == null
    object.get(change, "importing", null) == null
    object.get(change, "replace_paths", []) in [[], null]
    object.get(p, "resource_drift", []) in [[], null, {}]
    object.get(p, "deferred_changes", []) in [[], null, {}]
    object.get(p, "output_changes", {}) in [{}, null, []]
    object.get(p, "action_invocations", []) in [[], null, {}]
}

valid_target if {
    after.ami == expected.ami
    after.subnet_id == expected.subnet_id
    after.vpc_security_group_ids == [expected.security_group_id]
    after.instance_type == expected.instance_type
    after.instance_type in {"t3.micro", "t3.small", "t3.medium"}
    is_object(unknown)
    not any_unknown(object.get(unknown, "ami", false))
    not any_unknown(object.get(unknown, "subnet_id", false))
    not any_unknown(object.get(unknown, "vpc_security_group_ids", false))
    not any_unknown(object.get(unknown, "instance_type", false))
}

# Walk nested unknown flags. Absent entries mean known; malformed entries deny.
any_unknown(x) if {
    walk(x, [_, v])
    not is_array(v)
    not is_object(v)
    v != false
    v != null
}

valid_network if {
    after.associate_public_ip_address == false
    after.source_dest_check == true
    not any_unknown(object.get(unknown, "associate_public_ip_address", false))
    not any_unknown(object.get(unknown, "source_dest_check", false))
}

valid_storage if {
    count(after.root_block_device) == 1
    d := after.root_block_device[0]
    d.encrypted == true
    d.volume_type == "gp3"
    d.volume_size == expected.ebs_size_gb
    d.volume_size >= 20
    d.volume_size <= 50
    d.delete_on_termination == true
    not block_unknown("root_block_device", {"encrypted", "volume_type", "volume_size", "delete_on_termination"})
}

block_unknown(name, _) if {
    x := object.get(unknown, name, false)
    x != false
    x != null
    not is_array(x)
}

block_unknown(name, _) if {
    x := object.get(unknown, name, [])
    is_array(x)
    some b in x
    not is_object(b)
    b != false
    b != null
}

block_unknown(name, _) if {
    x := object.get(unknown, name, [])
    is_array(x)
    count(x) > 1
}

block_unknown(name, keys) if {
    x := object.get(unknown, name, [])
    is_array(x)
    some b in x
    is_object(b)
    some k in keys
    any_unknown(object.get(b, k, false))
}

valid_metadata if {
    count(after.metadata_options) == 1
    m := after.metadata_options[0]
    m.http_endpoint == "enabled"
    m.http_tokens == "required"
    m.http_put_response_hop_limit == 1
    m.http_protocol_ipv6 == "disabled"
    m.instance_metadata_tags == "disabled"
    not block_unknown("metadata_options", {"http_endpoint", "http_tokens", "http_put_response_hop_limit", "http_protocol_ipv6", "instance_metadata_tags"})
}

valid_monitoring if {
    after.monitoring == true
    not any_unknown(object.get(unknown, "monitoring", false))
}

forbidden_field if {
    some k in {"iam_instance_profile","key_name","user_data","user_data_base64"}
    not object.get(after, k, null) in [null, ""]
}

forbidden_field if {
    some k in {"iam_instance_profile","key_name","user_data","user_data_base64"}
    any_unknown(object.get(unknown, k, false))
}

valid_tags if {
    after.tags == expected.tags
    after.volume_tags == expected.tags
    not any_unknown(object.get(unknown, "tags", false))
    not any_unknown(object.get(unknown, "volume_tags", false))
}

deny contains "HEPH-001-PLAN-SCOPE" if { not valid_plan }
deny contains "HEPH-002-TARGET" if { not valid_target }
deny contains "HEPH-003-NETWORK" if { not valid_network }
deny contains "HEPH-004-STORAGE" if { not valid_storage }
deny contains "HEPH-005-IMDS" if { not valid_metadata }
deny contains "HEPH-006-MONITORING" if { not valid_monitoring }
deny contains "HEPH-007-FORBIDDEN-FIELD" if { forbidden_field }
deny contains "HEPH-008-TAGS" if { not valid_tags }

decision := {"policy_version":"heph-gate14-v1", "allow":count(deny)==0, "deny":sort(deny)}

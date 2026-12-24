# Gate 02 foundation network

Creates one IPv4-only VPC, explicit private subnet associations, a local-only
route table and an adopted default security group with zero rules.
Only the environment roots select CIDRs and AZ IDs. There is no agent access,
compute, internet access, or VPC-to-VPC data-plane path. Route/SG isolation is
not equivalent to a complete firewall: local service endpoints, DNS, IAM,
future custom SGs and later egress paths require separate controls.

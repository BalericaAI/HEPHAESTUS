resource "aws_vpc" "this" {
  cidr_block                       = var.cidr_block
  enable_dns_support               = true
  enable_dns_hostnames             = true
  assign_generated_ipv6_cidr_block = false

  tags = { Name = var.name }
}

# Adopt the AWS-created default SG and remove all inbound/outbound rules.
# Later gates must explicitly create purpose-specific security groups.
resource "aws_default_security_group" "deny" {
  vpc_id  = aws_vpc.this.id
  ingress = []
  egress  = []
  tags    = { Name = "${var.name}-default-deny" }
}

resource "aws_subnet" "private" {
  for_each                        = var.subnets
  vpc_id                          = aws_vpc.this.id
  cidr_block                      = each.value.cidr_block
  availability_zone_id            = each.value.availability_zone_id
  map_public_ip_on_launch         = false
  assign_ipv6_address_on_creation = false
  tags                            = { Name = "${var.name}-${each.key}" }
}

# No IGW, NAT, peering, VPN, transit gateway or endpoint routes.
# AWS supplies the local VPC route automatically.
resource "aws_route_table" "private" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = "${var.name}-isolated" }
}

resource "aws_route_table_association" "private" {
  for_each       = aws_subnet.private
  subnet_id      = each.value.id
  route_table_id = aws_route_table.private.id
}

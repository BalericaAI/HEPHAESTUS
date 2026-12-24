output "vpc_id" {
  value = aws_vpc.this.id
}
output "subnet_ids" {
  value = { for name, subnet in aws_subnet.private : name => subnet.id }
}
output "route_table_id" {
  value = aws_route_table.private.id
}
output "default_security_group_id" {
  value = aws_default_security_group.deny.id
}

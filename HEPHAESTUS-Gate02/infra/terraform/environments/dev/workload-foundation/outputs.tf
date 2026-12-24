output "vpc_id" {
  value = module.network.vpc_id
}
output "subnet_ids" {
  value = module.network.subnet_ids
}
output "route_table_id" {
  value = module.network.route_table_id
}
output "default_security_group_id" {
  value = module.network.default_security_group_id
}

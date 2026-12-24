output "instance_id" {
  description = "Instance ID for later independent verification."
  value       = aws_instance.this.id
}

output "private_ip" {
  description = "Private IPv4 address, not a reachability test."
  value       = aws_instance.this.private_ip
}

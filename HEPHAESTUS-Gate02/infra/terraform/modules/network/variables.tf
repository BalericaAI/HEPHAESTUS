variable "name" {
  type = string
  validation {
    condition     = contains(["heph-dev-management", "heph-dev-workload"], var.name)
    error_message = "Only the two approved Gate 02 VPC names are supported."
  }
}
variable "cidr_block" {
  type = string
  validation {
    condition     = contains(["10.40.0.0/16", "10.50.0.0/16"], var.cidr_block)
    error_message = "Use the approved HEPH dev CIDRs."
  }
}
variable "subnets" {
  type = map(object({
    cidr_block           = string
    availability_zone_id = string
  }))
}

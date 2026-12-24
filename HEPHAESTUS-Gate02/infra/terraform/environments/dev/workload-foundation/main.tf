module "network" {
  source     = "../../../modules/network"
  name       = "heph-dev-workload"
  cidr_block = "10.50.0.0/16"
  subnets = {
    private-a = {
      cidr_block           = "10.50.10.0/24"
      availability_zone_id = var.az_a_id
    }
    private-b = {
      cidr_block           = "10.50.20.0/24"
      availability_zone_id = var.az_b_id
    }
  }
}

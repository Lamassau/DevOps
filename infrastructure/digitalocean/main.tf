terraform {
  required_version = ">= 1.9.0"
  required_providers {
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.50"
    }
  }
  backend "s3" {
    key                         = "groma/production.tfstate"
    skip_credentials_validation = true
    skip_region_validation      = true
    skip_metadata_api_check     = true
    skip_requesting_account_id  = true
    skip_s3_checksum            = true
  }
}
variable "region" {
  type    = string
  default = "nyc3"
}
variable "key_id" { type = string }
variable "admin_cidr" {
  type = string
  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && endswith(var.admin_cidr, "/32")
    error_message = "Supply a trusted gateway or runner IPv4 /32."
  }
}
variable "backup_bucket" { type = string }
variable "cluster" {
  type    = bool
  default = false
}
variable "k8s_version" {
  type    = string
  default = ""
}
resource "digitalocean_vpc" "production" {
  name   = "groma-production"
  region = var.region
}
resource "digitalocean_droplet" "host" {
  for_each = { apps = "s-8vcpu-16gb", data = "s-2vcpu-4gb" }
  name     = "groma-production-${each.key}"
  size     = each.value
  region   = var.region
  image    = "ubuntu-24-04-x64"
  vpc_uuid = digitalocean_vpc.production.id
  ssh_keys = [var.key_id]
  lifecycle { prevent_destroy = true }
}
resource "digitalocean_spaces_bucket" "backup" {
  name   = var.backup_bucket
  region = var.region
  acl    = "private"
  lifecycle { prevent_destroy = true }
}
resource "digitalocean_kubernetes_cluster" "apps" {
  count    = var.cluster ? 1 : 0
  name     = "groma-production"
  region   = var.region
  version  = var.k8s_version
  vpc_uuid = digitalocean_vpc.production.id
  node_pool {
    name       = "apps"
    size       = "s-4vcpu-8gb"
    node_count = 2
  }
  lifecycle { prevent_destroy = true }
}
resource "digitalocean_firewall" "host" {
  for_each    = digitalocean_droplet.host
  name        = "groma-production-${each.key}"
  droplet_ids = [each.value.id]
  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = [var.admin_cidr]
  }
  dynamic "inbound_rule" {
    for_each = each.key == "apps" ? toset(["80", "443"]) : toset([])
    content {
      protocol         = "tcp"
      port_range       = inbound_rule.value
      source_addresses = ["0.0.0.0/0", "::/0"]
    }
  }
  dynamic "inbound_rule" {
    for_each = each.key == "data" ? toset(["3306", "5432"]) : toset([])
    content {
      protocol              = "tcp"
      port_range            = inbound_rule.value
      source_addresses      = ["${digitalocean_droplet.host["apps"].ipv4_address_private}/32"]
      source_kubernetes_ids = digitalocean_kubernetes_cluster.apps[*].id
    }
  }
  dynamic "outbound_rule" {
    for_each = toset(["tcp", "udp"])
    content {
      protocol              = outbound_rule.value
      port_range            = "1-65535"
      destination_addresses = ["0.0.0.0/0", "::/0"]
    }
  }
}
output "private_data_address" { value = digitalocean_droplet.host["data"].ipv4_address_private }
output "app_address" { value = digitalocean_droplet.host["apps"].ipv4_address }

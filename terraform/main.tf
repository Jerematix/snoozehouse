# Everything Snoozehouse needs on Google Cloud. gcp/up.sh makes the ssh keys and applies this; virtax and the programs come after (gcp/prep.sh, gcp/deploy.sh)
terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }
}

provider "google" {
  project = var.project
  region  = local.region
  zone    = var.zone
}

locals {
  region   = join("-", slice(split("-", var.zone), 0, 2))
  controls = { for i in range(3) : "c${i}" => "10.10.0.1${i}" }
  workers  = { for i in range(var.workers) : "w${i}" => "10.10.0.2${i}" }
  metadata = {
    enable-oslogin         = "FALSE"
    block-project-ssh-keys = "TRUE"
    ssh-keys               = join("\n", [for k in var.ssh_public_keys : "ubuntu:${k}"])
  }
}

resource "google_project_service" "api" {
  for_each           = toset(["compute.googleapis.com", "iam.googleapis.com", "storage.googleapis.com", "cloudresourcemanager.googleapis.com"])
  service            = each.key
  disable_on_destroy = false
}

data "google_compute_image" "ubuntu" {
  family  = "ubuntu-2604-lts-amd64"
  project = "ubuntu-os-cloud"
}

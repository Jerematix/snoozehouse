# All of Snoozehouse on Google Cloud: terraform apply makes the resources, and at its first start c0 installs virtax and the programs (setup.tf)
terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
    virtaxinstall = {
      source  = "boxd-sh/virtaxinstall"
      version = "~> 0.1.19"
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
  ssh_key  = trimspace(file(pathexpand(var.ssh_key_file)))
  gate     = "10.10.0.5"
  metadata = {
    enable-oslogin         = "FALSE"
    block-project-ssh-keys = "TRUE"
    ssh-keys               = "ubuntu:${local.ssh_key}"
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

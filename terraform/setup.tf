# What runs on the machines. Terraform lays it into a bucket; c0 takes it from there at its first start and does the rest (boot/cluster.sh)
data "virtaxinstall_cluster_config" "house" {
  release = { version = var.virtax }
  cluster = {
    name_servers = ["1.1.1.1", "8.8.8.8"]
    dead_after   = 10
    worker = {
      outside    = "ens5"
      overcommit = 4
      storage = {
        pools = {
          data = { store = "gcs", bucket = "${var.project}-pool", prefix = "c2/data", size = "1TiB" }
        }
      }
    }
  }
  control = [for n, ip in local.controls : { name = n, ssh = "ubuntu@${ip}", at = ip }]
  worker  = [for n, ip in local.workers : { name = n, ssh = "ubuntu@${ip}", at = ip }]
}

locals {
  root = "${path.module}/.."
  programs = merge(
    { for f in setunion(fileset(local.root, "src/*.{py,xml}"), fileset(local.root, "ingester/Cargo.*"), fileset(local.root, "ingester/src/*.rs")) : f => file("${local.root}/${f}") },
    { "boot/virtax-version" = var.virtax },
    { for f in ["boot/node-setup.sh", "boot/log-disk.py"] : f => file("${path.module}/${f}") },
  )
}

# no secrets in it: c0 makes the keys itself and hands them on by ssh
resource "google_storage_bucket" "setup" {
  name                        = "${var.project}-setup"
  location                    = local.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  soft_delete_policy {
    retention_duration_seconds = 0
  }
  depends_on = [google_project_service.api]
}

resource "google_storage_bucket_object" "house" {
  bucket       = google_storage_bucket.setup.name
  name         = "house.json"
  content_type = "application/json"
  content      = jsonencode(merge(local.programs, { "cluster.toml" = data.virtaxinstall_cluster_config.house.rendered }))
}

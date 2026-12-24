# virtax's pool: a zonal bucket next to the workers
resource "google_storage_bucket" "pool" {
  name                        = "${var.project}-pool"
  location                    = local.region
  storage_class               = "RAPID"
  uniform_bucket_level_access = true
  force_destroy               = true
  custom_placement_config {
    data_locations = [upper(var.zone)]
  }
  hierarchical_namespace {
    enabled = true
  }
  depends_on = [google_project_service.api]
}

# a place for each customer, encrypted with the customer's own key
resource "google_storage_bucket" "customers" {
  name                        = "${var.project}-customers"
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

# the gate's log. Regional: it can be taken from a dead machine by force, and it is there twice.
# The keepers attach it, not Terraform. c0 gives it a file system once, while it is new (boot/log-disk.py)
resource "google_compute_region_disk" "log" {
  name          = "log"
  region        = local.region
  replica_zones = [var.zone, var.second_zone]
  type          = "pd-balanced"
  size          = 20
  depends_on    = [google_project_service.api]
}

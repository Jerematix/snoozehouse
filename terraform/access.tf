# two accounts: the workers may use the buckets and nothing else, the control VMs may do what the keeper does and nothing else
resource "google_service_account" "node" {
  account_id = "vx-node"
  depends_on = [google_project_service.api]
}

resource "google_service_account" "control" {
  account_id = "vx-ctl"
  depends_on = [google_project_service.api]
}

resource "google_storage_bucket_iam_member" "node" {
  for_each = { for p in setproduct(["pool", "customers"], ["objectUser", "legacyBucketReader"]) : join("-", p) => { bucket = p[0], role = p[1] } }
  bucket   = each.value.bucket == "pool" ? google_storage_bucket.pool.name : google_storage_bucket.customers.name
  role     = "roles/storage.${each.value.role}"
  member   = google_service_account.node.member
}

# what c0 sets the cluster up from: the workers only read it
resource "google_storage_bucket_iam_member" "setup" {
  for_each = { objectViewer = google_service_account.node.member, objectUser = google_service_account.control.member }
  bucket   = google_storage_bucket.setup.name
  role     = "roles/storage.${each.key}"
  member   = each.value
}

# start and stop the workers, and take the log's disk over
resource "google_project_iam_custom_role" "keeper" {
  role_id = "snoozehouseKeeper"
  title   = "Snoozehouse keeper"
  permissions = [
    "compute.disks.get",
    "compute.disks.use",
    "compute.instances.attachDisk",
    "compute.instances.detachDisk",
    "compute.instances.get",
    "compute.instances.list",
    "compute.instances.start",
    "compute.instances.stop",
    "compute.zoneOperations.get",
  ]
  depends_on = [google_project_service.api]
}

resource "google_project_iam_member" "keeper" {
  project = var.project
  role    = google_project_iam_custom_role.keeper.id
  member  = google_service_account.control.member
}

# attaching to and starting a machine needs leave to use the machine's own account: of these two only
resource "google_service_account_iam_member" "control_uses" {
  for_each           = { node = google_service_account.node.name, control = google_service_account.control.name }
  service_account_id = each.value
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.control.member
}

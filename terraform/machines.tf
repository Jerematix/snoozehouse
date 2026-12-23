resource "google_compute_instance" "control" {
  for_each       = local.controls
  name           = each.key
  zone           = var.zone
  machine_type   = "e2-medium"
  can_ip_forward = true
  metadata       = local.metadata
  boot_disk {
    initialize_params {
      image = data.google_compute_image.ubuntu.self_link
      size  = 30
      type  = "pd-balanced"
    }
  }
  network_interface {
    subnetwork = google_compute_subnetwork.vx.id
    network_ip = each.value
    access_config {}
  }
  service_account {
    email  = google_service_account.control.email
    scopes = ["cloud-platform"]
  }
  lifecycle {
    ignore_changes = [attached_disk, boot_disk[0].initialize_params[0].image] # the log's disk wanders; a newer Ubuntu is no reason to start over
  }
}

resource "google_compute_instance" "worker" {
  for_each         = local.workers
  name             = each.key
  zone             = var.zone
  machine_type     = "n2-highmem-8"
  min_cpu_platform = "Intel Ice Lake"
  can_ip_forward   = true
  metadata         = merge(local.metadata, { startup-script = file("${path.module}/../gcp/worker-start.sh") })
  advanced_machine_features {
    enable_nested_virtualization = true
  }
  boot_disk {
    initialize_params {
      image = data.google_compute_image.ubuntu.self_link
      size  = 30
      type  = "pd-balanced"
    }
  }
  # a cache only, empty again after every stop
  scratch_disk {
    interface = "NVME"
  }
  network_interface {
    subnetwork = google_compute_subnetwork.vx.id
    network_ip = each.value
    access_config {}
  }
  service_account {
    email  = google_service_account.node.email
    scopes = ["storage-rw"]
  }
  scheduling {
    provisioning_model          = "SPOT"
    preemptible                 = true
    automatic_restart           = false
    on_host_maintenance         = "TERMINATE"
    instance_termination_action = "STOP"
    max_run_duration {
      seconds = 8 * 3600
    }
    on_instance_stop_action {
      discard_local_ssd = true
    }
  }
  lifecycle {
    ignore_changes = [boot_disk[0].initialize_params[0].image]
  }
}

# a customer's machine, outside the cluster: the tests ask from here. It has no account at all
resource "google_compute_instance" "client" {
  name         = "x0"
  zone         = var.zone
  machine_type = "e2-standard-4"
  metadata     = local.metadata
  boot_disk {
    initialize_params {
      image = data.google_compute_image.ubuntu.self_link
      size  = 10
      type  = "pd-standard"
    }
  }
  network_interface {
    subnetwork = google_compute_subnetwork.vx.id
    network_ip = "10.10.0.30"
    access_config {}
  }
  scheduling {
    provisioning_model          = "SPOT"
    preemptible                 = true
    automatic_restart           = false
    on_host_maintenance         = "TERMINATE"
    instance_termination_action = "STOP"
    max_run_duration {
      seconds = 8 * 3600
    }
  }
  lifecycle {
    ignore_changes = [boot_disk[0].initialize_params[0].image]
  }
}

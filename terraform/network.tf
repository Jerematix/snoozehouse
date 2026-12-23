resource "google_compute_network" "vx" {
  name                    = "vx"
  auto_create_subnetworks = false
  depends_on              = [google_project_service.api]
}

resource "google_compute_subnetwork" "vx" {
  name                     = "vx"
  network                  = google_compute_network.vx.id
  region                   = local.region
  ip_cidr_range            = "10.10.0.0/24"
  private_ip_google_access = true
}

resource "google_compute_firewall" "inside" {
  name          = "vx-in"
  network       = google_compute_network.vx.id
  source_ranges = ["10.10.0.0/24"]
  dynamic "allow" {
    for_each = ["tcp", "udp", "icmp"]
    content {
      protocol = allow.value
    }
  }
}

resource "google_compute_firewall" "ssh" {
  name          = "vx-me"
  network       = google_compute_network.vx.id
  source_ranges = var.ssh_from
  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# the two ranges are those Google's health checks come from
resource "google_compute_firewall" "health" {
  name          = "vx-health"
  network       = google_compute_network.vx.id
  source_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  allow {
    protocol = "tcp"
    ports    = ["8901"]
  }
}

# one address for the gate, whichever of the three control VMs it runs on: only the one that answers gets anything
resource "google_compute_region_health_check" "gate" {
  name                = "gate"
  region              = local.region
  check_interval_sec  = 1
  timeout_sec         = 1
  healthy_threshold   = 1
  unhealthy_threshold = 2
  http_health_check {
    port         = 8901
    request_path = "/health"
  }
  depends_on = [google_project_service.api]
}

resource "google_compute_instance_group" "gate" {
  name      = "gate"
  zone      = var.zone
  network   = google_compute_network.vx.id
  instances = [for c in google_compute_instance.control : c.self_link]
}

resource "google_compute_region_backend_service" "gate" {
  name                            = "gate"
  region                          = local.region
  network                         = google_compute_network.vx.id
  load_balancing_scheme           = "INTERNAL"
  protocol                        = "TCP"
  health_checks                   = [google_compute_region_health_check.gate.id]
  connection_draining_timeout_sec = 0
  backend {
    group          = google_compute_instance_group.gate.id
    balancing_mode = "CONNECTION"
  }
}

# costs money without machines too: gcp/stop.sh removes it, gcp/start.sh or the next apply puts it back
resource "google_compute_forwarding_rule" "gate" {
  name                  = "gate"
  region                = local.region
  load_balancing_scheme = "INTERNAL"
  network               = google_compute_network.vx.id
  subnetwork            = google_compute_subnetwork.vx.id
  ip_address            = "10.10.0.5"
  ip_protocol           = "TCP"
  ports                 = ["8901"]
  backend_service       = google_compute_region_backend_service.gate.id
}

# terraform test: plans everything with the real provider, without an account and without creating anything
provider "google" {
  project      = "plan-only"
  region       = "europe-west1"
  zone         = "europe-west1-b"
  access_token = "none"
}

override_data {
  target = data.google_compute_image.ubuntu
  values = {
    self_link = "https://www.googleapis.com/compute/v1/projects/ubuntu-os-cloud/global/images/ubuntu"
  }
}

variables {
  project      = "plan-only"
  workers      = 4
  ssh_from     = ["203.0.113.7/32"]
  ssh_key_file = "tests/key.pub"
}

run "the_cluster" {
  command = plan

  assert {
    condition     = [for n, v in google_compute_instance.control : v.network_interface[0].network_ip] == ["10.10.0.10", "10.10.0.11", "10.10.0.12"]
    error_message = "the keeper expects the control VMs at 10.10.0.10 to 12"
  }
  assert {
    condition     = [for n, v in google_compute_instance.worker : v.network_interface[0].network_ip] == ["10.10.0.20", "10.10.0.21", "10.10.0.22", "10.10.0.23"]
    error_message = "the keeper expects the workers at 10.10.0.20 to 23"
  }
  assert {
    condition     = alltrue([for v in google_compute_instance.worker : v.scheduling[0].provisioning_model == "SPOT" && v.scheduling[0].max_run_duration[0].seconds == 28800])
    error_message = "workers must be spot VMs that stop by themselves"
  }
  assert {
    condition     = google_compute_forwarding_rule.gate.ip_address == "10.10.0.5" && google_compute_forwarding_rule.gate.load_balancing_scheme == "INTERNAL"
    error_message = "the gate is at 10.10.0.5, inside only"
  }
  assert {
    condition     = google_compute_firewall.ssh.source_ranges == toset(["203.0.113.7/32"])
    error_message = "ssh is open to more than ssh_from"
  }
  assert {
    condition     = google_storage_bucket.pool.storage_class == "RAPID" && google_storage_bucket.customers.public_access_prevention == "enforced"
    error_message = "the pool is a zonal bucket, the customers' bucket is never public"
  }
  assert {
    condition     = length(google_compute_instance.client.service_account) == 0
    error_message = "the client has no account"
  }
  assert {
    condition     = strcontains(google_compute_instance.control["c0"].metadata["startup-script"], "virtax-install up") && !strcontains(google_compute_instance.control["c1"].metadata["startup-script"], "virtax-install up")
    error_message = "c0 and nobody else sets the cluster up"
  }
  assert {
    condition     = alltrue([for f in ["cluster.toml", "src/node.py", "src/keeper.py", "src/build.py", "src/ch.xml", "ingester/Cargo.lock", "ingester/src/main.rs", "boot/node-setup.sh", "boot/virtax-version", "boot/log-disk.py"] : contains(keys(jsondecode(nonsensitive(google_storage_bucket_object.house.content))), f)])
    error_message = "a program is missing in what c0 gets"
  }
}

run "not_open_to_everybody" {
  command = plan
  variables {
    ssh_from = ["0.0.0.0/0"]
  }
  expect_failures = [var.ssh_from]
}


run "scale_demo" {
  command = plan
  variables {
    workers = 2
  }
  assert {
    condition     = tolist(keys(google_compute_instance.worker)) == tolist(["w0", "w1"]) && length(google_compute_instance.control) == 3
    error_message = "the scale test needs two spot workers and three control machines"
  }
  assert {
    condition     = jsondecode(nonsensitive(google_storage_bucket_object.house.content))["boot/virtax-version"] == var.virtax
    error_message = "install the vx client for this version of virtax"
  }
}

output "project" {
  value = var.project
}

output "zone" {
  value = var.zone
}

output "gate" {
  description = "Where customers send rows and questions, inside the network"
  value       = "http://${local.gate}:8901"
}

output "watch" {
  description = "Shows how far the setup on c0 is; it ends with: Snoozehouse is ready"
  value       = "ssh ubuntu@${google_compute_instance.control["c0"].network_interface[0].access_config[0].nat_ip} tail -n +1 -F /var/log/snoozehouse.log"
}

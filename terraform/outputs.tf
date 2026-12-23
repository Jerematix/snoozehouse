output "gate" {
  description = "Where customers send rows and questions, inside the network"
  value       = "http://${google_compute_forwarding_rule.gate.ip_address}:8901"
}

output "c0" {
  description = "The way in by ssh. Another one after each stop"
  value       = google_compute_instance.control["c0"].network_interface[0].access_config[0].nat_ip
}

output "buckets" {
  value = { pool = google_storage_bucket.pool.name, customers = google_storage_bucket.customers.name }
}

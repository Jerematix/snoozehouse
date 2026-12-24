variable "project" {
  description = "An existing Google Cloud project with billing on, best one of its own"
  type        = string
}

variable "zone" {
  description = "Must offer zonal (RAPID) buckets and n2 machines"
  type        = string
  default     = "europe-west1-b"
}

variable "second_zone" {
  description = "Where the second copy of the log's disk lies: another zone of the same region"
  type        = string
  default     = "europe-west1-c"
}

variable "ssh_from" {
  description = "The only addresses that reach port 22, as CIDR"
  type        = list(string)
  validation {
    condition     = !contains(var.ssh_from, "0.0.0.0/0")
    error_message = "Not open to the whole internet, please."
  }
}

variable "ssh_key_file" {
  description = "Your public ssh key. The private half never comes near Terraform"
  type        = string
  default     = "~/.ssh/id_ed25519.pub"
}

variable "virtax" {
  description = "The virtax release to install"
  type        = string
  default     = "0.1.19"
}

variable "workers" {
  description = "Spot workers that exist. How many of them run is up to the keeper. The keeper knows four"
  type        = number
  default     = 4
  validation {
    condition     = var.workers >= 1 && var.workers <= 4
    error_message = "One to four: the keeper knows w0 to w3."
  }
}

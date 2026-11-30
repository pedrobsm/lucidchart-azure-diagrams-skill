variable "location" {
  description = "Azure region for the AI landing zone."
  type        = string
  default     = "swedencentral"
}

variable "workload" {
  description = "Short workload name used in resource names."
  type        = string
  default     = "ragchat"
}

variable "environment" {
  description = "Deployment environment."
  type        = string
  default     = "prod"
}

variable "vnet_address_space" {
  type    = list(string)
  default = ["10.20.0.0/16"]
}

variable "aca_subnet_prefix" {
  type    = string
  default = "10.20.0.0/23"
}

variable "pe_subnet_prefix" {
  type    = string
  default = "10.20.2.0/24"
}

variable "chat_model" {
  type    = string
  default = "gpt-4o"
}

locals {
  prefix = "${var.workload}-${var.environment}"
  tags = {
    workload    = var.workload
    environment = var.environment
    managed_by  = "terraform"
  }
}

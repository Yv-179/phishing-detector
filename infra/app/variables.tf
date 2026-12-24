variable "image_tag" {
  description = "Image version to run. scripts/push_image.sh writes it to image.auto.tfvars"
  type        = string
}

variable "instance_type" {
  description = "ARM instance type, because the image is built for ARM"
  type        = string
  default     = "t4g.micro"
}

variable "min_servers" {
  description = "Servers that always run, spread over two Availability Zones"
  type        = number
  default     = 2
}

variable "max_servers" {
  description = "Upper limit for automatic scaling, which also limits the cost"
  type        = number
  default     = 3
}

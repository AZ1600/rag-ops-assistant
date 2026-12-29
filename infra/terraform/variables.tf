variable "aws_region" {
  description = "AWS region for the deployment"
  type        = string
  default     = "eu-west-2"
}

variable "aws_profile" {
  description = "Local AWS CLI profile. Leave unset to use the standard AWS credential sources."
  type        = string
  default     = null
}

variable "project_name" {
  description = "Project name used for AWS resource naming and tags"
  type        = string
  default     = "rag-ops-assistant"
}

variable "image_tag" {
  description = "ECR image tag deployed to ECS"
  type        = string
  default     = "v3-arm64-cpu"
}

variable "task_cpu" {
  description = "Fargate task CPU units"
  type        = number
  default     = 1024
}

variable "task_memory" {
  description = "Fargate task memory in MiB"
  type        = number
  default     = 2048
}

variable "container_port" {
  description = "Port exposed by the FastAPI container"
  type        = number
  default     = 8000
}

variable "alb_allowed_cidr" {
  description = "CIDR allowed to reach the personal-project ALB"
  type        = string
}

variable "subnet_ids" {
  description = "Public subnets in the default VPC, in at least two zones. Uses every default VPC subnet when unset."
  type        = list(string)
  default     = null

  validation {
    condition     = var.subnet_ids == null ? true : length(distinct(var.subnet_ids)) >= 2
    error_message = "Provide at least two different subnets. The load balancer needs two availability zones."
  }
}

variable "certificate_arn" {
  description = "ACM certificate for HTTPS. When set, HTTP requests are redirected to HTTPS."
  type        = string
  default     = null
}

variable "log_retention_days" {
  description = "Days to keep application logs"
  type        = number
  default     = 14
}

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.50, < 7.0"
    }
  }
}

variable "target" {
  description = "Existing Fargate task, private network and Scheduler execution role. Null creates no resources."
  type = object({
    cluster_arn         = string
    task_definition_arn = string
    container_name      = string
    scheduler_role_arn  = string
    subnet_ids          = set(string)
    security_group_ids  = set(string)
  })
  default = null

  validation {
    condition = var.target == null ? true : (
      length(var.target.subnet_ids) > 0 && length(var.target.security_group_ids) > 0 &&
      can(regex(":task-definition/[^:]+:[0-9]+$", var.target.task_definition_arn))
    )
    error_message = "Supply a task definition ARN with a revision and at least one private subnet and security group."
  }
}

variable "enabled" {
  description = "Start scheduled invocations only after reviewing the existing task, permissions and costs."
  type        = bool
  default     = false
  nullable    = false
}

variable "hour_jst" {
  description = "Daily start hour in Japan, matching SYNC_HOUR_JST."
  type        = number
  default     = 5
  nullable    = false

  validation {
    condition     = var.hour_jst == floor(var.hour_jst) && var.hour_jst >= 0 && var.hour_jst <= 23
    error_message = "Use an integer between 0 and 23."
  }
}

resource "aws_scheduler_schedule" "daily" {
  count                        = var.target == null ? 0 : 1
  name                         = "tensyokuman-daily"
  state                        = var.enabled ? "ENABLED" : "DISABLED"
  schedule_expression          = "cron(0 ${var.hour_jst} * * ? *)"
  schedule_expression_timezone = "Asia/Tokyo"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = var.target.cluster_arn
    role_arn = var.target.scheduler_role_arn

    ecs_parameters {
      launch_type         = "FARGATE"
      task_count          = 1
      task_definition_arn = var.target.task_definition_arn

      network_configuration {
        assign_public_ip = false
        security_groups  = var.target.security_group_ids
        subnets          = var.target.subnet_ids
      }
    }

    input = jsonencode({
      containerOverrides = [{
        name    = var.target.container_name
        command = ["python", "-m", "app.worker", "--once"]
      }]
    })

    retry_policy {
      maximum_event_age_in_seconds = 3600
      maximum_retry_attempts       = 2
    }
  }
}

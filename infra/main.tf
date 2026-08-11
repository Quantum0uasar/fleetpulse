terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "us-east-2"
}

data "aws_caller_identity" "current" {}

# -------------------------
# KINESIS
# -------------------------

resource "aws_kinesis_stream" "telemetry" {
  name        = "fleetpulse-telemetry"
  shard_count = 1

  stream_mode_details {
    stream_mode = "PROVISIONED"
  }
}

# -------------------------
# DYNAMODB - LIVE VEHICLES
# -------------------------

resource "aws_dynamodb_table" "vehicles_live" {
  name           = "fleetpulse-vehicles-live"
  billing_mode   = "PROVISIONED"
  read_capacity  = 5
  write_capacity = 5
  hash_key       = "vehicle_id"

  attribute {
    name = "vehicle_id"
    type = "S"
  }
}

# -------------------------
# DYNAMODB - ALERTS
# -------------------------

resource "aws_dynamodb_table" "alerts" {
  name           = "fleetpulse-alerts"
  billing_mode   = "PROVISIONED"
  read_capacity  = 5
  write_capacity = 5

  hash_key  = "vehicle_id"
  range_key = "ts"

  attribute {
    name = "vehicle_id"
    type = "S"
  }

  attribute {
    name = "ts"
    type = "S"
  }
}

# -------------------------
# S3 HISTORICAL TELEMETRY
# -------------------------

resource "aws_s3_bucket" "telemetry_data" {
  bucket = "fleetpulse-telemetry-${data.aws_caller_identity.current.account_id}"

  force_destroy = true
}

output "kinesis_stream_name" {
  value = aws_kinesis_stream.telemetry.name
}

output "telemetry_bucket" {
  value = aws_s3_bucket.telemetry_data.bucket
}

# -------------------------
# COST GUARDRAIL
# -------------------------

variable "budget_email" {
  type        = string
  description = "Email address for FleetPulse AWS cost alerts"
}

resource "aws_budgets_budget" "fleetpulse" {
  name         = "fleetpulse-monthly-budget"
  budget_type  = "COST"
  limit_amount = "25"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }
}
# -------------------------
# FAILED EVENT QUEUE
# -------------------------

resource "aws_sqs_queue" "lambda_dlq" {
  name = "fleetpulse-lambda-dlq"
}

# -------------------------
# LAMBDA IAM ROLE
# -------------------------

resource "aws_iam_role" "lambda_role" {
  name = "fleetpulse-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"

    Statement = [{
      Effect = "Allow"

      Principal = {
        Service = "lambda.amazonaws.com"
      }

      Action = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "lambda_policy" {
  name = "fleetpulse-lambda-policy"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"

    Statement = [
      {
        Effect = "Allow"

        Action = [
          "kinesis:GetRecords",
          "kinesis:GetShardIterator",
          "kinesis:DescribeStream",
          "kinesis:DescribeStreamSummary",
          "kinesis:ListShards"
        ]

        Resource = aws_kinesis_stream.telemetry.arn
      },

      {
        Effect = "Allow"

        Action = [
          "dynamodb:PutItem"
        ]

        Resource = [
          aws_dynamodb_table.vehicles_live.arn,
          aws_dynamodb_table.alerts.arn
        ]
      },

      {
        Effect = "Allow"

        Action = [
          "s3:PutObject"
        ]

        Resource = "${aws_s3_bucket.telemetry_data.arn}/*"
      },

      {
        Effect = "Allow"

        Action = [
          "sqs:SendMessage"
        ]

        Resource = aws_sqs_queue.lambda_dlq.arn
      },

      {
        Effect = "Allow"

        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]

        Resource = "*"
      }
    ]
  })
}

# -------------------------
# STREAM PROCESSOR LAMBDA
# -------------------------

resource "aws_lambda_function" "stream_processor" {
  function_name = "fleetpulse-stream-processor"

  filename         = "${path.module}/../lambda/processor.zip"
  source_code_hash = filebase64sha256("${path.module}/../lambda/processor.zip")

  role    = aws_iam_role.lambda_role.arn
  handler = "processor.lambda_handler"
  runtime = "python3.12"

  memory_size = 128
  timeout     = 30

  environment {
    variables = {
      VEHICLES_TABLE   = aws_dynamodb_table.vehicles_live.name
      ALERTS_TABLE     = aws_dynamodb_table.alerts.name
      TELEMETRY_BUCKET = aws_s3_bucket.telemetry_data.bucket
    }
  }
}

# -------------------------
# KINESIS → LAMBDA
# -------------------------

resource "aws_lambda_event_source_mapping" "kinesis_to_lambda" {
  event_source_arn = aws_kinesis_stream.telemetry.arn
  function_name    = aws_lambda_function.stream_processor.arn

  starting_position = "LATEST"

  batch_size                         = 100
  maximum_batching_window_in_seconds = 1

  bisect_batch_on_function_error = true
  maximum_retry_attempts         = 2

  destination_config {
    on_failure {
      destination_arn = aws_sqs_queue.lambda_dlq.arn
    }
  }

  depends_on = [
    aws_iam_role_policy.lambda_policy
  ]
}

# -------------------------
# ECR - BACKEND IMAGE
# -------------------------

resource "aws_ecr_repository" "backend" {
  name         = "fleetpulse-backend"
  force_delete = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "backend" {
  repository = aws_ecr_repository.backend.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep only 3 newest images"

        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 3
        }

        action = {
          type = "expire"
        }
      }
    ]
  })
}

output "backend_ecr_url" {
  value = aws_ecr_repository.backend.repository_url
}
# =========================================================
# ECS FARGATE BACKEND
# =========================================================

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# -------------------------
# ECS CLUSTER
# -------------------------

resource "aws_ecs_cluster" "fleetpulse" {
  name = "fleetpulse-cluster"
}

# -------------------------
# CLOUDWATCH LOGS
# -------------------------

resource "aws_cloudwatch_log_group" "backend" {
  name              = "/ecs/fleetpulse-backend"
  retention_in_days = 7
}

# -------------------------
# TASK EXECUTION ROLE
# ECS uses this role to:
# - pull image from ECR
# - write logs to CloudWatch
# -------------------------

resource "aws_iam_role" "ecs_execution_role" {
  name = "fleetpulse-ecs-execution-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"

    Statement = [
      {
        Effect = "Allow"

        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }

        Action = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_execution_policy" {
  role = aws_iam_role.ecs_execution_role.name

  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# -------------------------
# TASK ROLE
# FastAPI uses this role to
# read DynamoDB
# -------------------------

resource "aws_iam_role" "ecs_task_role" {
  name = "fleetpulse-ecs-task-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"

    Statement = [
      {
        Effect = "Allow"

        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }

        Action = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy" "ecs_task_policy" {
  name = "fleetpulse-backend-dynamodb"
  role = aws_iam_role.ecs_task_role.id

  policy = jsonencode({
    Version = "2012-10-17"

    Statement = [
      {
        Effect = "Allow"

        Action = [
          "dynamodb:GetItem",
          "dynamodb:Scan",
          "dynamodb:Query"
        ]

        Resource = [
          aws_dynamodb_table.vehicles_live.arn,
          aws_dynamodb_table.alerts.arn
        ]
      }
    ]
  })
}

# -------------------------
# SECURITY GROUP
# -------------------------

resource "aws_security_group" "backend" {
  name        = "fleetpulse-backend-sg"
  description = "FleetPulse FastAPI backend"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "FleetPulse API"
    from_port   = 8000
    to_port     = 8000
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# -------------------------
# ECS TASK DEFINITION
# -------------------------

resource "aws_ecs_task_definition" "backend" {
  family                   = "fleetpulse-backend"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"

  cpu    = "256"
  memory = "512"

  execution_role_arn = aws_iam_role.ecs_execution_role.arn
  task_role_arn      = aws_iam_role.ecs_task_role.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([
    {
      name = "fleetpulse-backend"

      image = "${aws_ecr_repository.backend.repository_url}:latest"

      essential = true

      portMappings = [
        {
          containerPort = 8000
          hostPort      = 8000
          protocol      = "tcp"
        }
      ]

      environment = [
        {
          name  = "AWS_REGION"
          value = "us-east-2"
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"

        options = {
          awslogs-group         = aws_cloudwatch_log_group.backend.name
          awslogs-region        = "us-east-2"
          awslogs-stream-prefix = "backend"
        }
      }
    }
  ])
}

# -------------------------
# ECS SERVICE
# -------------------------

resource "aws_ecs_service" "backend" {
  name            = "fleetpulse-backend"
  cluster         = aws_ecs_cluster.fleetpulse.id
  task_definition = aws_ecs_task_definition.backend.arn

  desired_count = 1
  launch_type   = "FARGATE"

  network_configuration {
    subnets = data.aws_subnets.default.ids

    security_groups = [
      aws_security_group.backend.id
    ]

    assign_public_ip = true
  }

  depends_on = [
    aws_iam_role_policy_attachment.ecs_execution_policy
  ]
}

output "ecs_cluster_name" {
  value = aws_ecs_cluster.fleetpulse.name
}
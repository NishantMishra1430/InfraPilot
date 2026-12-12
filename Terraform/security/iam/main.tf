variable "role_name" {
  type = string
}

variable "environment" {
  type = string
}

resource "aws_iam_role" "this" {
  name = var.role_name

  assume_role_policy = jsonencode({
    Version = "2012-10-17",
    Statement = [
      {
        Effect = "Allow",
        Principal = {
          Service = "ec2.amazonaws.com"
        },
        Action = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Name        = var.role_name
    Environment = var.environment
    ManagedBy   = "InfraPilot"
  }

  # max_session_duration = 3600
  # permissions_boundary = "arn:aws:iam::123456789012:policy/BoundaryPolicy"
}

# Optional: Attach a policy
# resource "aws_iam_role_policy_attachment" "this" {
#   role       = aws_iam_role.this.name
#   policy_arn = "arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess"
# }

output "role_arn" {
  value = aws_iam_role.this.arn
}

output "role_name" {
  value = aws_iam_role.this.name
}

variable "instance_name" {
  type        = string
  description = "Unique Name tag for the EC2 instance"
}

variable "instance_type" {
  type        = string
  description = "EC2 instance size (e.g., t3.micro, t3.small)"
  default     = "t3.micro"
}

data "aws_ami" "latest" {
  most_recent = true

  filter {
    name   = "state"
    values = ["available"]
  }
}

variable "ami_id" {
  type        = string
  description = "Custom AMI ID (leave blank to auto-fetch latest available AMI)"
  default     = ""
}

variable "root_volume_size" {
  type        = number
  description = "Root EBS volume size in GiB"
  default     = 20
}

resource "aws_security_group" "this" {
  name        = "${var.instance_name}-${terraform.workspace}-sg"
  description = "Managed security group for ${var.instance_name}"

  egress {
    description = "Allow outbound traffic for package updates and APIs"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name      = "${var.instance_name}-sg"
    ManagedBy = "InfraPilot"
    Workspace = terraform.workspace
  }
}

resource "aws_instance" "this" {
  ami = var.ami_id != "" ? var.ami_id : data.aws_ami.latest.id
  instance_type          = var.instance_type
  vpc_security_group_ids = [aws_security_group.this.id]

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_size
    encrypted             = true
    delete_on_termination = true
  }

  # Optional production arguments (uncomment when moving to real AWS VPC)
  # subnet_id                   = var.subnet_id
  # iam_instance_profile        = var.iam_instance_profile
  # associate_public_ip_address = false
  # key_name                    = var.key_name

  tags = {
    Name      = var.instance_name
    ManagedBy = "InfraPilot"
    Workspace = terraform.workspace
  }
}

output "instance_id" {
  description = "ID of the EC2 instance"
  value       = aws_instance.this.id
}

output "private_ip" {
  description = "Private IP address of the instance"
  value       = aws_instance.this.private_ip
}

output "public_ip" {
  description = "Public IP address of the instance (if assigned)"
  value       = aws_instance.this.public_ip
}

output "security_group_id" {
  description = "ID of the attached Security Group"
  value       = aws_security_group.this.id
}
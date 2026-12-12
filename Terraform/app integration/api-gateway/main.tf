variable "name" {
  type = string
}

variable "description" {
  type = string
}

variable "environment" {
  type = string
}

variable "stage_name" {
  type    = string
  default = "prod"
}

data "aws_region" "current" {}

resource "aws_api_gateway_rest_api" "this" {
  name        = var.name
  description = var.description
  # endpoint_configuration {
  #   types = ["REGIONAL"]
  # }
  # policy = <<POLICY
  # {
  #   "Version": "2012-10-17",
  #
}
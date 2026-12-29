mock_provider "aws" {
  mock_data "aws_subnets" {
    defaults = { ids = ["subnet-b", "subnet-a", "subnet-c"] }
  }
  mock_resource "aws_iam_openid_connect_provider" { defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/x" } }
  mock_resource "aws_iam_role" { defaults = { arn = "arn:aws:iam::123456789012:role/x" } }
  mock_resource "aws_lb" { defaults = { arn = "arn:aws:elasticloadbalancing:eu-west-2:123456789012:loadbalancer/app/x/1" } }
  mock_resource "aws_lb_target_group" { defaults = { arn = "arn:aws:elasticloadbalancing:eu-west-2:123456789012:targetgroup/x/1" } }
}
variables { alb_allowed_cidr = "203.0.113.10/32" }

run "http_only_by_default" {
  assert {
    condition     = length(aws_lb_listener.https) == 0 && aws_lb_listener.http.default_action[0].type == "forward"
    error_message = "Without a certificate, HTTP should reach the app."
  }
  assert {
    condition     = length(aws_lb.rag_ops.subnets) == 3
    error_message = "All default subnets should be used."
  }
}
run "certificate_enables_https_and_redirects_http" {
  variables { certificate_arn = "arn:aws:acm:eu-west-2:123456789012:certificate/11111111-2222-3333-4444-555555555555" }
  assert {
    condition     = length(aws_lb_listener.https) == 1 && aws_lb_listener.http.default_action[0].type == "redirect"
    error_message = "With a certificate, HTTP should redirect to HTTPS."
  }
  assert {
    condition     = length(aws_security_group.alb.ingress) == 2
    error_message = "Port 443 should be open to the allowed address."
  }
}
run "rejects_a_single_subnet" {
  command = plan
  variables { subnet_ids = ["subnet-a"] }
  expect_failures = [var.subnet_ids]
}

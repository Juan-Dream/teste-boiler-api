
locals {
  region = "us-east-1"
  name   = var.project_name

  tags = {
    app        = "${local.name}-agentic"
    managed_by = "terraform"
  }
}

module "iam-github-oidc-provider" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-github-oidc-provider"
  version = "5.59.0"
}

module "iam_github_oidc_role" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-github-oidc-role"
  version = "5.59.0"

  name = "github-actions-oidc"

  # Substitua os valores pela organização e nome do repositório (também pode ser "repo:<GITHUB_ORG>/*" )
  subjects = ["repo:<GITHUB_ORG>/<REPO_NAME>:*"]

  policies = {
    AmazonEC2ContainerRegistryFullAccess = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryFullAccess"
    AmazonECS_FullAccess                 = "arn:aws:iam::aws:policy/AmazonECS_FullAccess"

    # 👇 2. Para os módulos Serverless gerados pelo Plop (Lambda, S3, SSM, API GW)
    AWSLambda_FullAccess                 = "arn:aws:iam::aws:policy/AWSLambda_FullAccess"
    AmazonS3FullAccess                   = "arn:aws:iam::aws:policy/AmazonS3FullAccess"
    AmazonSSMFullAccess                  = "arn:aws:iam::aws:policy/AmazonSSMFullAccess"
    AmazonAPIGatewayAdministrator        = "arn:aws:iam::aws:policy/AmazonAPIGatewayAdministrator"
    
    # 👇 3. Essencial: O Terraform precisa de IAMFullAccess para criar as roles de execução das suas Lambdas
    IAMFullAccess                        = "arn:aws:iam::aws:policy/IAMFullAccess"
  }
  tags = local.tags
}

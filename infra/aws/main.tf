resource "random_string" "suffix" {
  length  = 6
  special = false
  upper   = false
}

# Private S3 Bucket for uploaded photos
resource "aws_s3_bucket" "uploads" {
  bucket        = "snapnote-uploads-${random_string.suffix.result}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "uploads" {
  bucket                  = aws_s3_bucket.uploads.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_cors_configuration" "uploads" {
  bucket = aws_s3_bucket.uploads.id

  cors_rule {
    allowed_headers = ["*"]
    allowed_methods = ["GET", "PUT", "HEAD"]
    allowed_origins = ["*"]
    expose_headers  = ["ETag"]
    max_age_seconds = 3600
  }
}

# Least-privilege IAM User for Azure Backend to generate presigned URLs
resource "aws_iam_user" "presigner" {
  name = "snapnote-s3-presigner-${random_string.suffix.result}"
}

resource "aws_iam_user_policy" "presigner_policy" {
  name = "SnapNoteS3PresignPolicy"
  user = aws_iam_user.presigner.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject"]
        Resource = "${aws_s3_bucket.uploads.arn}/*"
      }
    ]
  })
}

resource "aws_iam_access_key" "presigner" {
  user = aws_iam_user.presigner.name
}

# AWS Secrets Manager for cross-cloud callback config
resource "aws_secretsmanager_secret" "bridge_config" {
  name                    = "snapnote/azure-bridge-${random_string.suffix.result}"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "bridge_config" {
  secret_id = aws_secretsmanager_secret.bridge_config.id
  secret_string = jsonencode({
    azure_api_url  = var.azure_api_url
    webhook_secret = var.webhook_secret
  })
}

# IAM Role for AWS Lambda
resource "aws_iam_role" "lambda_role" {
  name = "snapnote-lambda-role-${random_string.suffix.result}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_secret_read" {
  name = "ReadBridgeSecret"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.bridge_config.arn
      }
    ]
  })
}

# Event-driven Lambda Function triggered by S3 upload
resource "aws_lambda_function" "on_upload" {
  filename         = "${path.module}/lambda_placeholder.zip"
  function_name    = "snapnote-on-upload-${random_string.suffix.result}"
  role             = aws_iam_role.lambda_role.arn
  handler          = "handler.handler"
  runtime          = "python3.12"
  timeout          = 15
  source_code_hash = filebase64sha256("${path.module}/lambda_placeholder.zip")

  environment {
    variables = {
      SECRET_ARN = aws_secretsmanager_secret.bridge_config.arn
    }
  }
}

resource "aws_lambda_permission" "allow_s3" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.on_upload.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.uploads.arn
}

resource "aws_s3_bucket_notification" "bucket_notification" {
  bucket = aws_s3_bucket.uploads.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.on_upload.arn
    events              = ["s3:ObjectCreated:*"]
  }

  depends_on = [aws_lambda_permission.allow_s3]
}

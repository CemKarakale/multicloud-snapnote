output "s3_bucket_name" {
  value = aws_s3_bucket.uploads.bucket
}

output "presigner_access_key_id" {
  value     = aws_iam_access_key.presigner.id
  sensitive = true
}

output "presigner_secret_access_key" {
  value     = aws_iam_access_key.presigner.secret
  sensitive = true
}

output "lambda_function_name" {
  value = aws_lambda_function.on_upload.function_name
}

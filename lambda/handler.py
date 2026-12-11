import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
import boto3

secrets_client = boto3.client("secretsmanager")
_cached_secret = None


def get_bridge_secret():
    global _cached_secret
    if _cached_secret is None:
        secret_arn = os.environ["SECRET_ARN"]
        resp = secrets_client.get_secret_value(SecretId=secret_arn)
        _cached_secret = json.loads(resp["SecretString"])
    return _cached_secret


def handler(event, context):
    print("Received S3 event:", json.dumps(event))
    config = get_bridge_secret()
    azure_api_url = config["azure_api_url"].rstrip("/")
    webhook_secret = config["webhook_secret"]

    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        raw_key = record["s3"]["object"]["key"]
        key = urllib.parse.unquote_plus(raw_key)
        size_bytes = record["s3"]["object"].get("size", 0)
        etag = record["s3"]["object"].get("eTag", "")
        aws_region = record.get("awsRegion", "eu-north-1")

        payload = {
            "bucket": bucket,
            "key": key,
            "sizeBytes": size_bytes,
            "eTag": etag,
            "awsRegion": aws_region,
            "processedAt": datetime.now(timezone.utc).isoformat(),
        }

        req = urllib.request.Request(
            url=f"{azure_api_url}/api/webhook/s3-processed",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Secret": webhook_secret,
            },
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            print(f"Azure API callback succeeded ({resp.status}): {body}")
            results.append({"key": key, "status": resp.status})

    return {"statusCode": 200, "processed": results}
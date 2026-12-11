import os
import uuid
import hmac
from datetime import datetime, timezone
from typing import Optional

import boto3
from botocore.config import Config
import jwt
from jwt import PyJWKClient
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from azure.cosmos import CosmosClient

app = FastAPI(title="SnapNote Multi-Cloud API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

COSMOS_ENDPOINT = os.environ.get("COSMOS_ENDPOINT", "")
COSMOS_KEY = os.environ.get("COSMOS_KEY", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", "")
AWS_REGION = os.environ.get("AWS_REGION", "eu-north-1")
AWS_S3_BUCKET = os.environ.get("AWS_S3_BUCKET", "")
ENTRA_CLIENT_ID = os.environ.get("ENTRA_CLIENT_ID", "")

JWKS_URL = "https://login.microsoftonline.com/common/discovery/v2.0/keys"
jwks_client = PyJWKClient(JWKS_URL)


def get_cosmos_container():
    client = CosmosClient(COSMOS_ENDPOINT, credential=COSMOS_KEY)
    db = client.get_database_client("snapnote-db")
    return db.get_container_client("notes")


def get_s3_client():
    return boto3.client(
        "s3",
        region_name=AWS_REGION,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        config=Config(signature_version="s3v4"),
    )


def verify_entra_token(authorization: Optional[str] = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        unverified = jwt.decode(token, options={"verify_signature": False})
        tid = unverified.get("tid", "")
        expected_issuer = f"https://login.microsoftonline.com/{tid}/v2.0"
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=ENTRA_CLIENT_ID,
            issuer=expected_issuer,
        )
        return payload
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid Entra ID token: {exc}")


class CreateNoteRequest(BaseModel):
    title: str
    content: str
    fileName: Optional[str] = None
    contentType: Optional[str] = None


class WebhookPayload(BaseModel):
    bucket: str
    key: str
    sizeBytes: int
    eTag: str = ""
    awsRegion: str = "eu-north-1"
    processedAt: str


@app.get("/health")
def health():
    return {
        "status": "ok",
        "cloud": "Azure Container Apps",
        "storageCloud": "AWS S3",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/notes")
def list_notes(user: dict = Depends(verify_entra_token)):
    user_id = user.get("oid") or user.get("sub")
    container = get_cosmos_container()
    query = "SELECT * FROM c WHERE c.userId = @uid ORDER BY c.createdAt DESC"
    items = list(
        container.query_items(
            query=query,
            parameters=[{"name": "@uid", "value": user_id}],
            enable_cross_partition_query=False,
        )
    )
    s3 = get_s3_client()
    for item in items:
        if item.get("photoKey") and AWS_S3_BUCKET and AWS_S3_BUCKET != "placeholder-bucket":
            item["photoUrl"] = s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": AWS_S3_BUCKET, "Key": item["photoKey"]},
                ExpiresIn=3600,
            )
    return {"notes": items}


@app.post("/api/notes")
def create_note(body: CreateNoteRequest, user: dict = Depends(verify_entra_token)):
    user_id = user.get("oid") or user.get("sub")
    user_email = user.get("preferred_username") or user.get("email") or "user"
    note_id = str(uuid.uuid4())
    photo_key = None
    upload_url = None

    if body.fileName and body.contentType:
        safe_name = os.path.basename(body.fileName).replace(" ", "_")
        photo_key = f"{user_id}/{note_id}/{safe_name}"
        s3 = get_s3_client()
        upload_url = s3.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": AWS_S3_BUCKET,
                "Key": photo_key,
                "ContentType": body.contentType,
            },
            ExpiresIn=600,
        )

    item = {
        "id": note_id,
        "userId": user_id,
        "userEmail": user_email,
        "title": body.title.strip() or "Untitled Note",
        "content": body.content.strip(),
        "photoKey": photo_key,
        "photoStatus": "PENDING_UPLOAD" if photo_key else "NO_PHOTO",
        "lambdaMetadata": None,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }

    container = get_cosmos_container()
    container.create_item(body=item)
    return {"note": item, "uploadUrl": upload_url}


@app.post("/api/webhook/s3-processed")
def s3_processed_webhook(
    payload: WebhookPayload,
    x_webhook_secret: Optional[str] = Header(None),
):
    if not WEBHOOK_SECRET or not x_webhook_secret or not hmac.compare_digest(x_webhook_secret, WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    parts = payload.key.split("/")
    if len(parts) < 2:
        raise HTTPException(status_code=400, detail="Unexpected S3 object key format")

    user_id, note_id = parts[0], parts[1]
    container = get_cosmos_container()
    try:
        item = container.read_item(item=note_id, partition_key=user_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Matching note not found in Cosmos DB")

    item["photoStatus"] = "PROCESSED_BY_AWS_LAMBDA"
    item["lambdaMetadata"] = {
        "bucket": payload.bucket,
        "sizeBytes": payload.sizeBytes,
        "eTag": payload.eTag,
        "awsRegion": payload.awsRegion,
        "processedAt": payload.processedAt,
    }
    container.upsert_item(body=item)
    return {"status": "updated", "noteId": note_id}


@app.delete("/api/notes/{note_id}")
def delete_note(note_id: str, user: dict = Depends(verify_entra_token)):
    user_id = user.get("oid") or user.get("sub")
    container = get_cosmos_container()
    try:
        container.delete_item(item=note_id, partition_key=user_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"deleted": note_id}
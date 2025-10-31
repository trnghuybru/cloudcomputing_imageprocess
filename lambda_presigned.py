import json, os, time, base64, re
import boto3
from urllib.parse import quote_plus

s3 = boto3.client('s3')
BUCKET = os.environ['S3_BUCKET']
URL_EXPIRES = int(os.environ.get('URL_EXPIRES', '900'))  # 15 phút
ALLOWED_MIME = os.environ.get('ALLOWED_MIME', 'image/jpeg,image/png,image/webp').split(',')
MAX_SIZE_MB = int(os.environ.get('MAX_SIZE_MB', '10'))

def _validate(filename: str, content_type: str):
    if content_type not in ALLOWED_MIME:
        return False, f"content_type not allowed: {content_type}"
    # chặn đuôi lạ
    if not re.search(r'\.(jpe?g|png|webp)$', filename.lower()):
        return False, "file extension not allowed"
    return True, None

def handler(event, context):
    try:
        body = event.get('body', '{}')
        if event.get('isBase64Encoded'):
            body = base64.b64decode(body).decode()
        payload = json.loads(body or '{}')

        filename = payload.get('filename') or f"upload-{int(time.time())}.jpg"
        content_type = payload.get('content_type') or "image/jpeg"
        folder = payload.get('folder', 'uploads')
        key = f"{folder}/{int(time.time())}-{quote_plus(filename)}"

        ok, reason = _validate(filename, content_type)
        if not ok:
            return _resp(400, {"error": reason})

        # optional: ràng buộc kích thước bằng x-amz-meta-max-size
        # (client tự tuân thủ; nếu cần enforce tuyệt đối → dùng S3 Bucket Policy điều kiện content-length-range cho POST)
        url = s3.generate_presigned_url(
            ClientMethod='put_object',
            Params={
                'Bucket': BUCKET,
                'Key': key,
                'ContentType': content_type,
                # 'Metadata': {'max-size-mb': str(MAX_SIZE_MB)}
            },
            ExpiresIn=URL_EXPIRES
        )

        return _resp(200, {
            "upload_url": url,
            "key": key,
            "content_type": content_type,
            "expires_in": URL_EXPIRES,
            "cdn_url_hint": f"s3://{BUCKET}/{key}"
        })
    except Exception as e:
        return _resp(500, {"error": str(e)})

def _resp(code, obj):
    return {
        "statusCode": code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "POST,OPTIONS"
        },
        "body": json.dumps(obj, ensure_ascii=False)
    }

import os
import json
import boto3
import cv2
import numpy as np
from urllib.parse import unquote_plus

s3 = boto3.client("s3")
lambda_client = boto3.client("lambda")

# ========= Các hàm bạn đã có (chuyển nguyên, chỉ sửa I/O nếu cần) =========
def order_points(pts):
    rect = np.zeros((4, 2), dtype="float32")
    pts = np.array(pts)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect

def four_point_transform(image, pts):
    rect = order_points(pts)
    (tl, tr, br, bl) = rect
    widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
    widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
    maxWidth = max(int(widthA), int(widthB))
    heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
    heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
    maxHeight = max(int(heightA), int(heightB))
    dst = np.array([
        [0, 0],
        [maxWidth - 1, 0],
        [maxWidth - 1, maxHeight - 1],
        [0, maxHeight - 1]
    ], dtype="float32")
    M = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, M, (maxWidth, maxHeight))

def preprocess_image(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    kernel = np.ones((5, 5), np.uint8)
    return cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel, iterations=3)

def apply_grabcut(image_color, image_gray):
    if len(image_color.shape) != 3:
        return image_gray
    mask = np.zeros(image_color.shape[:2], np.uint8)
    bgd_model = np.zeros((1, 65), np.float64)
    fgd_model = np.zeros((1, 65), np.float64)
    rect = (20, 20, image_color.shape[1] - 40, image_color.shape[0] - 40)
    try:
        cv2.grabCut(image_color, mask, rect, bgd_model, fgd_model, 5, cv2.GC_INIT_WITH_RECT)
        mask2 = np.where((mask == 2) | (mask == 0), 0, 1).astype('uint8')
        return image_gray * mask2
    except Exception:
        return image_gray

def detect_edges(image):
    blurred = cv2.GaussianBlur(image, (11, 11), 0)
    v = np.median(blurred)
    lower = int(max(0, (1.0 - 0.33) * v))
    upper = int(min(255, (1.0 + 0.33) * v))
    edged = cv2.Canny(blurred, lower, upper)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    return cv2.dilate(edged, kernel)

def find_document_contour(edged):
    contours, _ = cv2.findContours(edged, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    for contour in contours:
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        if len(approx) == 4 and cv2.contourArea(approx) > 1000:
            return approx
    return None

# ========= Helpers I/O với S3 =========
def cv2_imdecode_from_bytes(b: bytes):
    arr = np.frombuffer(b, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return img

def cv2_imencode_to_jpg_bytes(img, quality=90):
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Failed to encode image to JPEG")
    return buf.tobytes()

def process_np_image(image_np, use_grabcut=True, resize_limit=1080):
    image = image_np
    if image is None:
        return None

    orig = image.copy()
    max_dim = max(image.shape[:2])
    if max_dim > resize_limit:
        scale_factor = resize_limit / max_dim
        image = cv2.resize(image, None, fx=scale_factor, fy=scale_factor)
    else:
        scale_factor = 1.0

    processed = preprocess_image(image)
    if use_grabcut:
        processed = apply_grabcut(image, processed)
    edged = detect_edges(processed)
    document_contour = find_document_contour(edged)
    if document_contour is None:
        return None
    if scale_factor != 1.0:
        document_contour = document_contour / scale_factor
    pts = document_contour.reshape(4, 2)
    warped = four_point_transform(orig, pts)
    return warped

# ========= Lambda handler =========
def handler(event, context):
    # Biến môi trường
    OUTPUT_BUCKET = os.getenv("OUTPUT_BUCKET")            # nếu không set, mặc định dùng bucket input
    OUTPUT_PREFIX = os.getenv("OUTPUT_PREFIX", "processed/")
    OCR_FUNCTION = os.getenv("OCR_FUNCTION_NAME")         # optional

    # S3 event có thể chứa nhiều record
    for rec in event.get("Records", []):
        if rec.get("eventSource") == "aws:s3":
            bucket = rec["s3"]["bucket"]["name"]
            key = unquote_plus(rec["s3"]["object"]["key"])

            # Bỏ qua "thư mục"
            if key.endswith("/"):
                continue

            # Tải ảnh
            obj = s3.get_object(Bucket=bucket, Key=key)
            img_bytes = obj["Body"].read()
            image = cv2_imdecode_from_bytes(img_bytes)
            if image is None:
                print(f"Cannot decode image: s3://{bucket}/{key}")
                continue

            # Xử lý
            warped = process_np_image(image, use_grabcut=True, resize_limit=1080)
            if warped is None:
                print(f"No document contour found for: {key}")
                continue

            # Encode & upload
            out_jpg = cv2_imencode_to_jpg_bytes(warped, quality=92)
            out_bucket = OUTPUT_BUCKET or bucket
            base_name = key.split("/")[-1]
            out_key = f"{OUTPUT_PREFIX}{os.path.splitext(base_name)[0]}_warped.jpg"

            s3.put_object(Bucket=out_bucket, Key=out_key, Body=out_jpg, ContentType="image/jpeg")
            print(f"Saved processed image to s3://{out_bucket}/{out_key}")

            # (Tuỳ chọn) Gọi tiếp Lambda OCR dạng async (Event)
            if OCR_FUNCTION:
                payload = {
                    "bucket": out_bucket,
                    "key": out_key,
                    "source": "preprocess-lambda"
                }
                try:
                    lambda_client.invoke(
                        FunctionName=OCR_FUNCTION,
                        InvocationType="Event",
                        Payload=json.dumps(payload).encode("utf-8")
                    )
                    print(f"Invoked OCR function: {OCR_FUNCTION} for {out_key}")
                except Exception as e:
                    print(f"Failed to invoke OCR lambda: {e}")

    return {"status": "ok"}
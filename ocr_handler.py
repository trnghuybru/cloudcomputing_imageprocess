import os
import json
from datetime import datetime, timezone
from urllib.parse import unquote_plus

import boto3
from google import genai
from PIL import Image

# --- AWS clients/resources ---
S3 = boto3.client("s3")
DDB = boto3.resource("dynamodb")

# --- ENV ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")         # bắt buộc
DDB_TABLE      = os.getenv("DDB_TABLE")              # bắt buộc (VD: ExamQuestions)

# --- Prompts ---
SYSTEM_PROMPT = """
**Vai trò (Role):** Bạn là một chuyên gia OCR và trích xuất dữ liệu từ hình ảnh đề thi. Nhiệm vụ của bạn là nhận dạng chính xác văn bản và cấu trúc cơ bản của các câu hỏi.

**Nhiệm vụ (Task):**
1.  Phân tích hình ảnh đề thi được cung cấp.
2.  Nhận dạng từng câu hỏi, bao gồm: số thứ tự câu hỏi, nội dung câu hỏi, và các lựa chọn (A, B, C, D...).
3.  Xử lý tốt các ngôn ngữ khác nhau, đặc biệt là tiếng Nhật (Kanji, Hiragana, Katakana) và tiếng Việt.
4.  Giữ nguyên thứ tự và nội dung gốc của văn bản một cách chính xác nhất có thể.
5.  Định dạng đầu ra theo cấu trúc rõ ràng dưới đây. KHÔNG được thêm bất kỳ thông tin nào không có trong ảnh.

**Định dạng đầu ra (Output Format):**
Sử dụng các thẻ (tags) sau để phân tách các phần.

[Q_START]
[NUMBER] {Số thứ tự câu hỏi}
[TEXT] {Nội dung câu hỏi ở đây. Nếu câu hỏi có nhiều dòng, hãy giữ nguyên. Bên cạnh đó sẽ có lúc có những câu hỏi có dạng như bài tập đọc hiểu, vui lòng giữ nguyên bài đọc hiểu đó và không tách nó ra khỏi câu hỏi.}
[OPTIONS]
A) {Nội dung lựa chọn A}
B) {Nội dung lựa chọn B}
C) {Nội dung lựa chọn C}
D) {Nội dung lựa chọn D}
[Q_END]

**Các quy tắc quan trọng (Constraints):**
-   Nếu một phần nào đó của văn bản không thể đọc được hoặc bị mờ, hãy đánh dấu nó là `[UNREADABLE]`.
-   Chỉ tập trung vào văn bản được in, bỏ qua các ghi chú viết tay hoặc dấu tích.
-   Nếu một câu hỏi có hình ảnh, hãy ghi chú là `[IMAGE_PLACEHOLDER]`.
-   Hãy cực kỳ cẩn thận với các ký tự đặc biệt, công thức toán học, và ký tự tiếng Nhật.

**Bắt đầu! Phân tích hình ảnh và trích xuất dữ liệu.**
"""

FORMATTER_PROMPT_TEMPLATE = """
**Vai trò (Role):** Bạn là một công cụ chuyển đổi dữ liệu chính xác. Nhiệm vụ của bạn là phân tích văn bản có cấu trúc và chuyển nó thành định dạng JSON một cách hoàn hảo.

**Yêu cầu quan trọng:** Chỉ trả về mảng JSON hợp lệ, không thêm bất kỳ giải thích nào khác.

**Nhiệm vụ (Task):**
1.  Phân tích văn bản đầu vào, được cấu trúc bằng các thẻ `[Q_START]`, `[NUMBER]`, `[TEXT]`, `[OPTIONS]`, và `[Q_END]`.
2.  Chuyển đổi toàn bộ dữ liệu thành một mảng JSON (JSON array).
3.  Mỗi phần tử trong mảng là một object đại diện cho một câu hỏi.
4.  Tự động xác định ngôn ngữ của đề thi (`vi` cho tiếng Việt, `ja` cho tiếng Nhật, `en` cho tiếng Anh) và thêm vào mỗi đối tượng câu hỏi.

**Định dạng JSON mục tiêu (Target JSON Format):**
[
  {{
    "question_number": <integer>,
    "language": "<vi|ja|en>",
    "question_text": "<string>",
    "image_placeholder": <true|false>,
    "options": [
      {{ "label": "A", "text": "<string>" }},
      {{ "label": "B", "text": "<string>" }},
      {{ "label": "C", "text": "<string>" }},
      {{ "label": "D", "text": "<string>" }}
    ],
    "is_readable": <true|false>
  }}
]

**Dữ liệu đầu vào (Input Data):**
{answer_text}
"""

# --- Gemini client & call helpers ---
def _init_gemini_client():
    if not GEMINI_API_KEY:
        raise RuntimeError("Missing GEMINI_API_KEY")
    return genai.Client(api_key=GEMINI_API_KEY)

def generate_answer(prompt: str, image_path: str | None = None) -> str:
    """
    Theo mẫu bạn dùng: from google import genai, Client, contents=[image, prompt]
    """
    try:
        client = _init_gemini_client()
        contents = [prompt]
        if image_path:
            img = Image.open(image_path)
            contents = [img, prompt]

        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
        )

        if hasattr(resp, "text"):
            return resp.text
        if isinstance(resp, dict) and "text" in resp:
            return resp["text"]
        return "No answer generated."
    except Exception as e:
        return f"Error generating answer: {str(e)}"

# --- S3 / DDB helpers ---
def _s3_download_to_tmp(bucket: str, key: str) -> str:
    path = f"/tmp/{key.split('/')[-1]}"
    os.makedirs("/tmp", exist_ok=True)
    S3.download_file(bucket, key, path)
    return path

def _ddb_put_document(table_name: str, pk: str, sk: str, items: list, meta: dict):
    """
    Lưu 1 item duy nhất: mỗi ảnh = 1 item.
    Lưu ý giới hạn 400KB/item của DynamoDB (xem 'Tips' ở README).
    """
    table = DDB.Table(table_name)
    item = {
        "PK": pk,
        "SK": sk,
        "created_at": datetime.now(tz=timezone.utc).isoformat(),
        "items_count": len(items),
        "items": items,  
        "source_bucket": meta.get("bucket"),
        "source_key": meta.get("key"),
    }
    table.put_item(Item=item)
    return item

def lambda_handler(event, context):
    """
    Event:
      - S3 Trigger:
        {
          "Records": [
            {
              "eventSource": "aws:s3",
              "s3": { "bucket": {"name": "<bucket>"}, "object": {"key": "processed/abc_warped.jpg"} }
            }
          ]
        }
      - Hoặc custom invoke:
        { "bucket": "<bucket>", "key": "processed/abc_warped.jpg", "saveJson": true }
    """
    try:
        # --- Parse input ---
        if "Records" in event and event["Records"] and event["Records"][0].get("eventSource") == "aws:s3":
            rec = event["Records"][0]
            bucket = rec["s3"]["bucket"]["name"]
            key = unquote_plus(rec["s3"]["object"]["key"])
        else:
            bucket = event.get("bucket")
            key = event.get("key")

        if not bucket or not key:
            return {"statusCode": 400, "body": json.dumps({"error": "Missing bucket/key"})}
        if not DDB_TABLE:
            return {"statusCode": 500, "body": json.dumps({"error": "Missing DDB_TABLE env"})}

        # --- Tải ảnh ---
        img_path = _s3_download_to_tmp(bucket, key)

        # --- Gemini (1): OCR -> text [Q_START]... ---
        extracted = generate_answer(SYSTEM_PROMPT, image_path=img_path)
        if not extracted or extracted.startswith("Error generating answer"):
            return {"statusCode": 422, "body": json.dumps({"error": "Gemini extraction failed", "detail": extracted})}

        # --- Gemini (2): text -> JSON array ---
        formatter_prompt = FORMATTER_PROMPT_TEMPLATE.format(answer_text=extracted)
        formatted = generate_answer(formatter_prompt, image_path=None)

        raw = (formatted or "").strip()
        if raw.startswith("```json"):
            raw = raw.removeprefix("```json").removesuffix("```").strip()
        elif raw.startswith("```"):
            raw = raw.removeprefix("```").removesuffix("```").strip()

        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("Formatted result is not a JSON array")

        # --- Lưu DynamoDB ---
        base = key.split("/")[-1]
        name_wo_ext = os.path.splitext(base)[0]
        pk = f"DOC#{name_wo_ext}"
        sk = "v1" 

        saved = _ddb_put_document(
            table_name=DDB_TABLE,
            pk=pk,
            sk=sk,
            items=data,
            meta={"bucket": bucket, "key": key}
        )

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({
                "source": {"bucket": bucket, "key": key},
                "ddb": {"table": DDB_TABLE, "pk": pk, "sk": sk},
                "items_count": saved["items_count"]
            }, ensure_ascii=False)
        }

    except Exception as e:
        return {"statusCode": 500, "body": json.dumps({"error": str(e)})}

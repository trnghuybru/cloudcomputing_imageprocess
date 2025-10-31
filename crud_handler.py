import os
import json
import decimal
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import boto3
from boto3.dynamodb.conditions import Attr

# --------- Config / Clients ----------
DDB_TABLE = os.getenv("DDB_TABLE")  # bắt buộc
DDB = boto3.resource("dynamodb")
TABLE = DDB.Table(DDB_TABLE) if DDB_TABLE else None


# --------- JSON helpers ----------
class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, decimal.Decimal):
            # Cast float cho đơn giản; đổi sang int nếu bạn chắc chắn là số nguyên
            return float(o)
        return super().default(o)


def _resp(status: int, data: Any) -> Dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(data, ensure_ascii=False, cls=DecimalEncoder),
    }


def _error(status: int, msg: str) -> Dict[str, Any]:
    return _resp(status, {"error": msg})


def _parse_json(body: Optional[str]) -> Dict[str, Any]:
    if not body:
        return {}
    try:
        return json.loads(body)
    except Exception:
        return {}


# --------- Key & Doc helpers ----------
def _doc_key(doc_id: str) -> Dict[str, str]:
    return {"PK": f"DOC#{doc_id}", "SK": "v1"}


def _get_doc(doc_id: str) -> Optional[Dict[str, Any]]:
    res = TABLE.get_item(Key=_doc_key(doc_id))
    return res.get("Item")


def _save_doc(doc_id: str, item: dict, expected_rev: int | None) -> None:
    """
    Read-modify-write với optimistic lock.
    - Tạo mới: require item chưa tồn tại (not exists PK/SK)
    - Cập nhật: chấp nhận nếu rev CHƯA TỒN TẠI hoặc rev == expected_rev
    """
    current_rev = item.get("rev", expected_rev or 0)
    new_rev = (current_rev or 0) + 1
    item["rev"] = new_rev

    if expected_rev is None:
        # tạo mới doc
        TABLE.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(PK) AND attribute_not_exists(SK)",
        )
    else:
        # cập nhật doc: cho phép doc cũ CHƯA có 'rev'
        TABLE.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(#rev) OR #rev = :old_rev",
            ExpressionAttributeNames={"#rev": "rev"},
            ExpressionAttributeValues={":old_rev": expected_rev},
        )


def _ensure_items(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = item.get("items")
    if items is None:
        items = []
        item["items"] = items
    return items


def _find_index_by_qn(items: List[Dict[str, Any]], qn: int) -> int:
    for idx, q in enumerate(items):
        try:
            if int(q.get("question_number", -1)) == int(qn):
                return idx
        except Exception:
            pass
    return -1


def _extract_doc_id_from_pk(pk: str) -> str:
    return pk.split("#", 1)[1] if pk and "#" in pk else pk


def _paginate_scan_docs(page_size: int = 25, next_token: Optional[dict] = None):
    """
    Scan để lấy các item DOC (PK bắt đầu 'DOC#', SK='v1').
    Với dữ liệu lớn, bạn nên dùng GSI và Query (ghi chú ở dưới).
    """
    scan_kwargs = {
        "FilterExpression": Attr("PK").begins_with("DOC#") & Attr("SK").eq("v1"),
        "Limit": page_size,
    }
    if next_token:
        scan_kwargs["ExclusiveStartKey"] = next_token

    resp = TABLE.scan(**scan_kwargs)
    items_out = []
    for it in resp.get("Items", []):
        items_out.append({
            "doc_id": _extract_doc_id_from_pk(it.get("PK")),
            "created_at": it.get("created_at"),
            "items_count": it.get("items_count", 0),
            "source_bucket": it.get("source_bucket"),
            "source_key": it.get("source_key"),
            "rev": it.get("rev", 0),
        })
    return items_out, resp.get("LastEvaluatedKey")


# --------- DOC APIs ----------
def list_docs(query_params: Optional[dict]):
    page_size = 25
    next_token = None

    if query_params:
        if "pageSize" in query_params:
            try:
                page_size = max(1, min(100, int(query_params["pageSize"])))
            except Exception:
                pass
        if "nextToken" in query_params and query_params["nextToken"]:
            try:
                next_token = json.loads(query_params["nextToken"])
            except Exception:
                next_token = None

    items, lek = _paginate_scan_docs(page_size=page_size, next_token=next_token)
    out = {
        "items": items,
        "nextToken": json.dumps(lek) if lek else None
    }
    return _resp(200, out)


def get_doc(doc_id: str, include_items: bool = False):
    item = _get_doc(doc_id)
    if not item:
        return _error(404, f"Document {doc_id} not found")

    payload = {
        "doc_id": doc_id,
        "created_at": item.get("created_at"),
        "items_count": item.get("items_count", 0),
        "source_bucket": item.get("source_bucket"),
        "source_key": item.get("source_key"),
        "rev": item.get("rev", 0),
    }
    if include_items:
        payload["items"] = item.get("items", [])
    return _resp(200, payload)


# --------- Question CRUD ----------
def list_questions(doc_id: str):
    item = _get_doc(doc_id)
    if not item:
        return _error(404, f"Document {doc_id} not found")
    return _resp(200, {
        "doc_id": doc_id,
        "rev": item.get("rev", 0),
        "items_count": len(item.get("items", [])),
        "items": item.get("items", []),
    })


def get_question(doc_id: str, qn: int):
    item = _get_doc(doc_id)
    if not item:
        return _error(404, f"Document {doc_id} not found")
    idx = _find_index_by_qn(item.get("items", []), qn)
    if idx < 0:
        return _error(404, f"Question {qn} not found in doc {doc_id}")
    return _resp(200, {
        "doc_id": doc_id,
        "rev": item.get("rev", 0),
        "question": item["items"][idx],
    })


def create_question(doc_id: str, payload: Dict[str, Any]):
    if not isinstance(payload, dict) or "question_number" not in payload:
        return _error(400, "Missing question_number")

    doc = _get_doc(doc_id)
    expected_rev = None
    if not doc:
        # tạo mới document rỗng
        doc = {
            "PK": f"DOC#{doc_id}",
            "SK": "v1",
            "items": [],
            "items_count": 0,
            "source_bucket": None,
            "source_key": None,
            "created_at": datetime.now(tz=timezone.utc).isoformat(),
            "rev": 0,
        }
        expected_rev = None
    else:
        expected_rev = doc.get("rev", 0)

    items = _ensure_items(doc)
    if _find_index_by_qn(items, payload["question_number"]) >= 0:
        return _error(409, f"Question {payload['question_number']} already exists")

    items.append(payload)
    doc["items_count"] = len(items)

    try:
        _save_doc(doc_id, doc, expected_rev)
    except TABLE.meta.client.exceptions.ConditionalCheckFailedException:
        return _error(409, "Conflict: document was updated by someone else")

    return _resp(201, {
        "message": "created",
        "doc_id": doc_id,
        "question_number": payload["question_number"]
    })


def update_question(doc_id: str, qn: int, payload: Dict[str, Any]):
    doc = _get_doc(doc_id)
    if not doc:
        return _error(404, f"Document {doc_id} not found")

    items = _ensure_items(doc)
    idx = _find_index_by_qn(items, qn)
    if idx < 0:
        return _error(404, f"Question {qn} not found")

    # Bảo toàn question_number nếu payload không đưa
    payload = payload.copy() if isinstance(payload, dict) else {}
    payload["question_number"] = items[idx].get("question_number", qn)
    items[idx] = payload
    doc["items_count"] = len(items)

    try:
        _save_doc(doc_id, doc, expected_rev=doc.get("rev", 0))
    except TABLE.meta.client.exceptions.ConditionalCheckFailedException:
        return _error(409, "Conflict: document was updated by someone else")

    return _resp(200, {"message": "updated", "doc_id": doc_id, "question_number": qn})


def delete_question(doc_id: str, qn: int):
    doc = _get_doc(doc_id)
    if not doc:
        return _error(404, f"Document {doc_id} not found")

    items = _ensure_items(doc)
    idx = _find_index_by_qn(items, qn)
    if idx < 0:
        return _error(404, f"Question {qn} not found")

    items.pop(idx)
    doc["items_count"] = len(items)

    try:
        _save_doc(doc_id, doc, expected_rev=doc.get("rev", 0))
    except TABLE.meta.client.exceptions.ConditionalCheckFailedException:
        return _error(409, "Conflict: document was updated by someone else")

    return _resp(200, {"message": "deleted", "doc_id": doc_id, "question_number": qn})


# --------- Router ----------
def _get_method(event: dict) -> Optional[str]:
    # API GW REST/HTTP v1:
    m = event.get("httpMethod")
    if m:
        return m
    # API GW HTTP v2:
    rc = event.get("requestContext", {})
    http = rc.get("http", {})
    return http.get("method")


def _get_path(event: dict) -> str:
    return event.get("path") or event.get("rawPath") or ""


def lambda_handler(event, context):
    if not DDB_TABLE or not TABLE:
        return _error(500, "Missing DDB_TABLE env or table not initialized")

    method = _get_method(event)
    path = _get_path(event)
    body = _parse_json(event.get("body"))
    params = event.get("pathParameters") or {}
    query = event.get("queryStringParameters") or {}

    # ---------- Direct invoke (không phải API GW) ----------
    if not method:
        action = body.get("action")
        if not action:
            return _error(400, "Missing action")

        if action == "list_docs":
            return list_docs(body.get("query"))
        if action == "get_doc":
            doc_id = body.get("doc_id")
            return get_doc(doc_id, include_items=bool(body.get("include_items", False)))
        if action == "list":
            doc_id = body.get("doc_id")
            return list_questions(doc_id)
        if action == "get":
            doc_id = body.get("doc_id")
            qn = body.get("question_number")
            if doc_id is None or qn is None:
                return _error(400, "Missing doc_id or question_number")
            return get_question(doc_id, int(qn))
        if action == "create":
            doc_id = body.get("doc_id")
            return create_question(doc_id, body.get("data", {}))
        if action == "update":
            doc_id = body.get("doc_id")
            qn = body.get("question_number")
            if doc_id is None or qn is None:
                return _error(400, "Missing doc_id or question_number")
            return update_question(doc_id, int(qn), body.get("data", {}))
        if action == "delete":
            doc_id = body.get("doc_id")
            qn = body.get("question_number")
            if doc_id is None or qn is None:
                return _error(400, "Missing doc_id or question_number")
            return delete_question(doc_id, int(qn))

        return _error(400, f"Unknown action {action}")

    # ---------- API Gateway routes ----------
    # /docs (list)
    if method == "GET" and path.rstrip("/").endswith("/docs") and params.get("doc_id") is None:
        return list_docs(query)

    # /docs/{doc_id} (get doc)
    if method == "GET" and "/docs/" in path and params.get("doc_id") and (params.get("qn") is None) and path.rstrip("/").endswith(f"/docs/{params.get('doc_id')}"):
        include_items = str(query.get("include_items", "false")).lower() == "true"
        return get_doc(params["doc_id"], include_items=include_items)

    # /docs/{doc_id}/questions (list)
    if method == "GET" and path.endswith("/questions") and params.get("doc_id") and params.get("qn") is None:
        return list_questions(params["doc_id"])

    # /docs/{doc_id}/questions/{qn} (get)
    if method == "GET" and params.get("doc_id") and params.get("qn") is not None:
        return get_question(params["doc_id"], int(params["qn"]))

    # POST /docs/{doc_id}/questions (create)
    if method == "POST" and path.endswith("/questions") and params.get("doc_id"):
        return create_question(params["doc_id"], body)

    # PUT /docs/{doc_id}/questions/{qn} (update)
    if method == "PUT" and params.get("doc_id") and params.get("qn") is not None:
        return update_question(params["doc_id"], int(params["qn"]), body)

    # DELETE /docs/{doc_id}/questions/{qn} (delete)
    if method == "DELETE" and params.get("doc_id") and params.get("qn") is not None:
        return delete_question(params["doc_id"], int(params["qn"]))

    return _error(400, f"Unsupported route {method} {path}")

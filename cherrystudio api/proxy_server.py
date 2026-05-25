import json
import os
import re
import sqlite3
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests


APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "proxy_config.json"


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_config():
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Missing config: {CONFIG_PATH}")
    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = json.load(file)
    config["upstream_base_url"] = config["upstream_base_url"].rstrip("/")
    return config


class UsageStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        if not self.db_path.is_absolute():
            self.db_path = APP_DIR / self.db_path
        self.init_db()

    def connect(self):
        return sqlite3.connect(self.db_path, timeout=10)

    def init_db(self):
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS request_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    api_key TEXT NOT NULL,
                    api_name TEXT NOT NULL,
                    method TEXT NOT NULL,
                    path TEXT NOT NULL,
                    model TEXT,
                    upstream_model TEXT,
                    status_code INTEGER,
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    cost REAL DEFAULT 0,
                    currency TEXT NOT NULL,
                    duration_ms INTEGER DEFAULT 0,
                    stream INTEGER DEFAULT 0,
                    error TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_request_logs_created_at
                ON request_logs(created_at)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_request_logs_api_key
                ON request_logs(api_key)
                """
            )

    def insert_log(self, row):
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO request_logs (
                    request_id, created_at, api_key, api_name, method, path,
                    model, upstream_model, status_code, prompt_tokens,
                    completion_tokens, total_tokens, cost, currency,
                    duration_ms, stream, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row.get("request_id"),
                    row.get("created_at"),
                    row.get("api_key"),
                    row.get("api_name"),
                    row.get("method"),
                    row.get("path"),
                    row.get("model"),
                    row.get("upstream_model"),
                    row.get("status_code"),
                    row.get("prompt_tokens", 0),
                    row.get("completion_tokens", 0),
                    row.get("total_tokens", 0),
                    row.get("cost", 0),
                    row.get("currency"),
                    row.get("duration_ms", 0),
                    1 if row.get("stream") else 0,
                    row.get("error"),
                ),
            )

    def summary(self, limit=20):
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS request_count,
                    COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM request_logs
                """
            ).fetchone()
            cost_by_currency = conn.execute(
                """
                SELECT currency, COALESCE(SUM(cost), 0) AS cost
                FROM request_logs
                GROUP BY currency
                ORDER BY currency
                """
            ).fetchall()
            month_start = month_start_iso()
            month_totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS request_count,
                    COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM request_logs
                WHERE created_at >= ?
                """,
                (month_start,),
            ).fetchone()
            month_cost_by_currency = conn.execute(
                """
                SELECT currency, COALESCE(SUM(cost), 0) AS cost
                FROM request_logs
                WHERE created_at >= ?
                GROUP BY currency
                ORDER BY currency
                """,
                (month_start,),
            ).fetchall()
            by_key = conn.execute(
                """
                SELECT api_name, model, currency, COUNT(*) AS request_count,
                       COALESCE(SUM(total_tokens), 0) AS total_tokens,
                       COALESCE(SUM(cost), 0) AS cost
                FROM request_logs
                GROUP BY api_name, model, currency
                ORDER BY request_count DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return {
            "totals": dict(totals),
            "cost_by_currency": [dict(row) for row in cost_by_currency],
            "month_start": month_start,
            "month_totals": dict(month_totals),
            "month_cost_by_currency": [dict(row) for row in month_cost_by_currency],
            "by_api_and_model": [dict(row) for row in by_key],
        }

    def latest_logs(self, limit=50):
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT
                    id, request_id, created_at, api_name, method, path, model,
                    upstream_model, status_code, prompt_tokens,
                    completion_tokens, total_tokens, cost, currency,
                    duration_ms, stream, error
                FROM request_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_log(self, log_id):
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM request_logs WHERE id = ?", (log_id,))
            return cursor.rowcount

    def delete_summary_group(self, api_name, model, currency):
        with self.connect() as conn:
            if model is None:
                cursor = conn.execute(
                    """
                    DELETE FROM request_logs
                    WHERE api_name = ? AND model IS NULL AND currency = ?
                    """,
                    (api_name, currency),
                )
            else:
                cursor = conn.execute(
                    """
                    DELETE FROM request_logs
                    WHERE api_name = ? AND model = ? AND currency = ?
                    """,
                    (api_name, model, currency),
                )
            return cursor.rowcount

    def clear_logs(self):
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM request_logs")
            return cursor.rowcount


CONFIG = load_config()
STORE = UsageStore(CONFIG.get("database_path", "proxy_usage.db"))
SESSION = requests.Session()
FORWARD_POST_PATHS = {
    "/v1/images/generations",
    "/v1/images/edits",
    "/v1/images/variations",
    "/v1/responses",
    "/v1/messages",
    "/v1/knowledge-bases/search",
}


def json_bytes(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def reload_runtime_config():
    global CONFIG, STORE
    new_config = load_config()
    new_store = UsageStore(new_config.get("database_path", "proxy_usage.db"))
    CONFIG = new_config
    STORE = new_store
    return new_config


def month_start_iso():
    now = datetime.now(timezone.utc).astimezone()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")


def mask_key(key):
    if len(key) <= 8:
        return key
    return f"{key[:6]}...{key[-4:]}"


def parse_bearer(headers):
    auth = headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return headers.get("X-API-Key", "").strip()


def get_api_key_info(api_key):
    keys = CONFIG.get("proxy_api_keys", {})
    info = keys.get(api_key)
    if not info or not info.get("enabled", True):
        return None
    return info


def upstream_headers(content_type="application/json"):
    headers = {}
    if content_type:
        headers["Content-Type"] = content_type
    upstream_key = CONFIG.get("upstream_api_key", "").strip()
    if upstream_key:
        headers["Authorization"] = f"Bearer {upstream_key}"
    return headers


def normalize_model(model):
    aliases = CONFIG.get("model_aliases", {})
    return aliases.get(model, model)


def is_forward_get_path(path):
    return (
        path == "/v1/knowledge-bases"
        or path.startswith("/v1/knowledge-bases/")
        or path == "/v1/mcps"
        or re.fullmatch(r"/v1/mcps/[^/]+", path) is not None
    )


def is_forward_post_path(path):
    return (
        path in FORWARD_POST_PATHS
        or re.fullmatch(r"/[^/]+/v1/messages", path) is not None
        or re.fullmatch(r"/v1/mcps/[^/]+/mcp", path) is not None
    )


def parse_upstream_models(payload):
    if isinstance(payload, dict):
        raw_models = payload.get("data") or payload.get("models") or []
    elif isinstance(payload, list):
        raw_models = payload
    else:
        raw_models = []

    result = []
    seen = set()
    for item in raw_models:
        if isinstance(item, str):
            model_id = item
            model_obj = {"id": model_id, "object": "model", "owned_by": "cherry-studio"}
        elif isinstance(item, dict):
            model_id = item.get("id") or item.get("name") or item.get("model")
            if not model_id:
                continue
            model_obj = dict(item)
            model_obj["id"] = model_id
            model_obj.setdefault("object", "model")
        else:
            continue

        if model_id not in seen:
            seen.add(model_id)
            result.append(model_obj)

    for model_id in CONFIG.get("extra_model_ids", []):
        if model_id not in seen:
            seen.add(model_id)
            result.append({"id": model_id, "object": "model", "owned_by": "proxy-config"})
    return result


def public_models_for_client(upstream_models):
    result = []
    seen = set()

    for public_model, upstream_model in CONFIG.get("model_aliases", {}).items():
        if public_model and public_model not in seen:
            seen.add(public_model)
            result.append(
                {
                    "id": public_model,
                    "object": "model",
                    "owned_by": "proxy-alias",
                    "upstream_model": upstream_model,
                }
            )

    for model in upstream_models:
        model_id = model.get("id") if isinstance(model, dict) else None
        if model_id and model_id not in seen:
            seen.add(model_id)
            result.append(model)

    for model_id in CONFIG.get("extra_model_ids", []):
        if model_id and model_id not in seen:
            seen.add(model_id)
            result.append({"id": model_id, "object": "model", "owned_by": "proxy-config"})

    return result


def price_for_model(model, upstream_model=None):
    pricing = CONFIG.get("pricing", {})
    model_prices = pricing.get("models", {})
    return model_prices.get(model) or model_prices.get(upstream_model or "") or pricing.get("default", {})


def calculate_cost(model, usage, upstream_model=None):
    pricing = CONFIG.get("pricing", {})
    prices = price_for_model(model, upstream_model)
    currency = prices.get("currency") or pricing.get("currency", "USD")
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))
    input_per_1m = float(prices.get("input_per_1m") or 0)
    output_per_1m = float(prices.get("output_per_1m") or 0)
    cost = (
        prompt_tokens * input_per_1m
        + completion_tokens * output_per_1m
    ) / 1_000_000
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cost": round(cost, 8),
        "currency": currency,
    }


def extract_usage(payload):
    if not isinstance(payload, dict):
        return {}
    usage = payload.get("usage") or {}
    if not isinstance(usage, dict):
        return {}
    prompt_tokens = usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0
    completion_tokens = usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0
    total_tokens = usage.get("total_tokens") or (prompt_tokens + completion_tokens)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }


def usage_has_tokens(usage):
    return bool(usage and int(usage.get("total_tokens") or 0) > 0)


def extract_text(value):
    parts = []
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("content", "text", "prompt"):
            if key in value:
                parts.append(extract_text(value.get(key)))
        if "messages" in value:
            parts.append(extract_text(value.get("messages")))
        if "choices" in value:
            parts.append(extract_text(value.get("choices")))
        if "delta" in value:
            parts.append(extract_text(value.get("delta")))
        if "message" in value:
            parts.append(extract_text(value.get("message")))
    elif isinstance(value, list):
        for item in value:
            parts.append(extract_text(item))
    return "\n".join(part for part in parts if part)


def estimate_tokens(text):
    if not text:
        return 0
    cjk_count = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    other_count = max(len(text) - cjk_count, 0)
    return max(1, int(cjk_count * 1.2 + other_count / 4))


def estimate_chat_usage(request_payload, response_payload=None, streamed_text=""):
    prompt_tokens = estimate_tokens(extract_text(request_payload.get("messages", [])))
    completion_text = streamed_text
    if not completion_text and response_payload is not None:
        completion_text = extract_text(response_payload)
    completion_tokens = estimate_tokens(completion_text)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }


def is_missing_endpoint_response(response, response_payload):
    if response.status_code != 404:
        return False
    text = response.text.lower()
    if "cannot post" in text or "not found" in text:
        return True
    if isinstance(response_payload, dict):
        error = response_payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message", "")).lower()
            return "not found" in message or "cannot post" in message
    return False


def build_image_chat_payload(image_payload, upstream_model):
    prompt = image_payload.get("prompt") or image_payload.get("input") or ""
    if isinstance(prompt, list):
        prompt = json.dumps(prompt, ensure_ascii=False)
    size = image_payload.get("size")
    extra = f"\n图片尺寸要求: {size}" if size else ""
    return {
        "model": upstream_model,
        "messages": [
            {
                "role": "user",
                "content": f"{prompt}{extra}",
            }
        ],
        "stream": False,
    }


def extract_images_from_text(text):
    images = []
    if not text:
        return images

    for match in re.finditer(r"data:image/[^;]+;base64,([A-Za-z0-9+/=\\r\\n]+)", text):
        images.append({"b64_json": re.sub(r"\\s+", "", match.group(1))})

    for match in re.finditer(r"!\\[[^\\]]*\\]\\(([^)]+)\\)", text):
        url = match.group(1).strip()
        if url.startswith(("http://", "https://", "data:image/")):
            if url.startswith("data:image/") and ";base64," in url:
                images.append({"b64_json": url.split(";base64,", 1)[1]})
            else:
                images.append({"url": url})

    for match in re.finditer(r"https?://\\S+", text):
        url = match.group(0).rstrip(").,，。]")
        if url not in [item.get("url") for item in images]:
            images.append({"url": url})

    return images


def extract_images_from_value(value):
    images = []
    if isinstance(value, str):
        images.extend(extract_images_from_text(value))
    elif isinstance(value, dict):
        if "b64_json" in value:
            images.append({"b64_json": value["b64_json"]})
        if "url" in value and isinstance(value["url"], str):
            images.append({"url": value["url"]})
        image_url = value.get("image_url")
        if isinstance(image_url, dict) and isinstance(image_url.get("url"), str):
            images.append({"url": image_url["url"]})
        elif isinstance(image_url, str):
            images.append({"url": image_url})
        for child in value.values():
            images.extend(extract_images_from_value(child))
    elif isinstance(value, list):
        for item in value:
            images.extend(extract_images_from_value(item))
    return images


def images_response_from_chat(chat_payload, original_prompt):
    images = []
    if isinstance(chat_payload, dict):
        for choice in chat_payload.get("choices", []):
            images.extend(extract_images_from_value(choice.get("message")))
            images.extend(extract_images_from_value(choice.get("delta")))
            images.extend(extract_images_from_value(choice.get("text")))
        images.extend(extract_images_from_value(chat_payload.get("output")))

    deduped = []
    seen = set()
    for item in images:
        key = item.get("b64_json") or item.get("url")
        if key and key not in seen:
            seen.add(key)
            result = dict(item)
            if original_prompt:
                result.setdefault("revised_prompt", original_prompt)
            deduped.append(result)

    return {"created": int(time.time()), "data": deduped}


class ProxyHandler(BaseHTTPRequestHandler):
    server_version = "CherryProxy/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[{now_iso()}] {self.address_string()} {fmt % args}\n")

    def send_json(self, status, payload):
        body = json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, message):
        self.send_json(status, {"error": {"message": message, "type": "proxy_error"}})

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(body.decode("utf-8")), body
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON body: {exc}") from exc

    def read_raw_body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(length) if length else b""

    def auth(self):
        api_key = parse_bearer(self.headers)
        info = get_api_key_info(api_key)
        if not info:
            self.send_error_json(401, "Invalid proxy API key")
            return None, None
        return api_key, info

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/health":
            self.send_json(
                200,
                {
                    "ok": True,
                    "upstream_base_url": CONFIG.get("upstream_base_url"),
                    "database_path": str(STORE.db_path),
                },
            )
            return

        if path == "/admin/usage":
            api_key, api_info = self.auth()
            if not api_key:
                return
            if not api_info.get("admin", False):
                self.send_error_json(403, "Admin permission required")
                return
            self.send_json(200, STORE.summary())
            return

        if path == "/admin/logs":
            api_key, api_info = self.auth()
            if not api_key:
                return
            if not api_info.get("admin", False):
                self.send_error_json(403, "Admin permission required")
                return
            query = parse_qs(parsed.query)
            try:
                limit = min(max(int(query.get("limit", ["50"])[0]), 1), 500)
            except ValueError:
                limit = 50
            self.send_json(200, {"data": STORE.latest_logs(limit)})
            return

        if path == "/v1/models":
            self.handle_models()
            return

        if is_forward_get_path(path):
            self.handle_forward_get()
            return

        self.send_error_json(404, f"Unknown path: {path}")

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/admin/shutdown":
            self.handle_shutdown()
            return
        if path == "/admin/usage/delete":
            self.handle_delete_usage_group()
            return
        if path == "/admin/usage/clear":
            self.handle_clear_usage()
            return
        if path == "/admin/reload":
            self.handle_reload_config()
            return
        if path == "/v1/chat/completions":
            self.handle_chat_completions()
            return
        if is_forward_post_path(path):
            self.handle_forward_post(path)
            return
        self.send_error_json(404, f"Unknown path: {path}")

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/admin/logs/"):
            self.handle_delete_log(path)
            return
        self.send_error_json(404, f"Unknown path: {path}")

    def require_admin(self):
        api_key, api_info = self.auth()
        if not api_key:
            return None
        if not api_info.get("admin", False):
            self.send_error_json(403, "Admin permission required")
            return None
        return api_key

    def handle_shutdown(self):
        if not self.require_admin():
            return
        self.send_json(200, {"ok": True, "message": "Proxy shutting down"})
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def handle_reload_config(self):
        if not self.require_admin():
            return
        try:
            config = reload_runtime_config()
            self.send_json(
                200,
                {
                    "ok": True,
                    "message": "Config reloaded",
                    "upstream_base_url": config.get("upstream_base_url"),
                    "database_path": str(STORE.db_path),
                },
            )
        except Exception as exc:
            self.send_error_json(500, f"Reload failed: {exc}")

    def handle_delete_log(self, path):
        if not self.require_admin():
            return
        try:
            log_id = int(path.rsplit("/", 1)[1])
        except ValueError:
            self.send_error_json(400, "Invalid log id")
            return
        deleted = STORE.delete_log(log_id)
        self.send_json(200, {"ok": True, "deleted": deleted})

    def handle_delete_usage_group(self):
        if not self.require_admin():
            return
        try:
            payload, _ = self.read_json_body()
        except ValueError as exc:
            self.send_error_json(400, str(exc))
            return
        api_name = str(payload.get("api_name", "")).strip()
        model = payload.get("model")
        if model == "":
            model = None
        currency = str(payload.get("currency", "")).strip()
        if not api_name or not currency:
            self.send_error_json(400, "api_name and currency are required")
            return
        deleted = STORE.delete_summary_group(api_name, model, currency)
        self.send_json(200, {"ok": True, "deleted": deleted})

    def handle_clear_usage(self):
        if not self.require_admin():
            return
        deleted = STORE.clear_logs()
        self.send_json(200, {"ok": True, "deleted": deleted})

    def handle_models(self):
        api_key, _ = self.auth()
        if not api_key:
            return

        upstream_url = f"{CONFIG['upstream_base_url']}/v1/models"
        try:
            response = SESSION.get(
                upstream_url,
                headers=upstream_headers(),
                timeout=CONFIG.get("request_timeout_seconds", 120),
            )
        except requests.RequestException as exc:
            self.send_error_json(502, f"Upstream request failed: {exc}")
            return

        try:
            payload = response.json()
        except ValueError:
            self.send_response(response.status_code)
            self.send_header("Content-Type", response.headers.get("Content-Type", "text/plain"))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(response.content)
            return

        if response.status_code != 200:
            self.send_json(response.status_code, payload)
            return

        models = public_models_for_client(parse_upstream_models(payload))
        self.send_json(200, {"object": "list", "data": models})

    def handle_forward_get(self):
        api_key, api_info = self.auth()
        if not api_key:
            return

        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        created_at = now_iso()
        api_name = api_info.get("name", mask_key(api_key))
        path = urlparse(self.path).path
        status_code = 500
        error = None

        try:
            upstream_url = f"{CONFIG['upstream_base_url']}{self.path}"
            response = SESSION.get(
                upstream_url,
                headers=upstream_headers(None),
                timeout=CONFIG.get("request_timeout_seconds", 120),
            )
            status_code = response.status_code
            response_body = response.content
            if status_code >= 400:
                error = response.text[:500]

            self.send_response(status_code)
            self.send_header("Content-Type", response.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(response_body)))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(response_body)
        except requests.RequestException as exc:
            status_code = 502
            error = str(exc)
            self.send_error_json(502, f"Upstream request failed: {exc}")
        finally:
            duration_ms = int((time.perf_counter() - started) * 1000)
            STORE.insert_log(
                {
                    "request_id": request_id,
                    "created_at": created_at,
                    "api_key": mask_key(api_key),
                    "api_name": api_name,
                    "method": "GET",
                    "path": path,
                    "model": None,
                    "upstream_model": None,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "stream": False,
                    "error": error,
                    **calculate_cost("", {}),
                }
            )

    def handle_chat_completions(self):
        api_key, api_info = self.auth()
        if not api_key:
            return

        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        created_at = now_iso()
        api_name = api_info.get("name", mask_key(api_key))
        model = None
        upstream_model = None
        status_code = 500
        usage = {}
        error = None
        stream = False

        try:
            body, raw_body = self.read_json_body()
            model = body.get("model")
            if not model:
                status_code = 400
                error = "Missing required field: model"
                self.send_error_json(400, "Missing required field: model")
                return

            upstream_model = normalize_model(model)
            body["model"] = upstream_model
            stream = bool(body.get("stream"))
            upstream_url = f"{CONFIG['upstream_base_url']}/v1/chat/completions"
            response = SESSION.post(
                upstream_url,
                headers=upstream_headers(),
                json=body,
                timeout=CONFIG.get("request_timeout_seconds", 120),
                stream=stream,
            )
            status_code = response.status_code

            if stream:
                streamed_text = self.proxy_stream_response(response)
                usage = estimate_chat_usage(body, streamed_text=streamed_text)
                if status_code >= 400:
                    error = f"upstream status {status_code}"
                return

            content_type = response.headers.get("Content-Type", "application/json")
            response_body = response.content
            response_payload = None
            try:
                response_payload = response.json()
            except ValueError:
                pass

            if isinstance(response_payload, dict):
                usage = extract_usage(response_payload)
                if not usage_has_tokens(usage):
                    usage = estimate_chat_usage(body, response_payload)
                if status_code >= 400:
                    error_obj = response_payload.get("error")
                    error = json.dumps(error_obj, ensure_ascii=False) if error_obj else response.text[:500]
            elif status_code >= 400:
                error = response.text[:500]

            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(response_body)))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(response_body)
        except ValueError as exc:
            status_code = 400
            error = str(exc)
            self.send_error_json(400, error)
        except requests.RequestException as exc:
            status_code = 502
            error = str(exc)
            self.send_error_json(502, f"Upstream request failed: {exc}")
        finally:
            duration_ms = int((time.perf_counter() - started) * 1000)
            cost_info = calculate_cost(model or "", usage, upstream_model)
            STORE.insert_log(
                {
                    "request_id": request_id,
                    "created_at": created_at,
                    "api_key": mask_key(api_key),
                    "api_name": api_name,
                    "method": "POST",
                    "path": "/v1/chat/completions",
                    "model": model,
                    "upstream_model": upstream_model,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "stream": stream,
                    "error": error,
                    **cost_info,
                }
            )

    def handle_forward_post(self, path):
        api_key, api_info = self.auth()
        if not api_key:
            return

        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        created_at = now_iso()
        api_name = api_info.get("name", mask_key(api_key))
        model = None
        upstream_model = None
        status_code = 500
        usage = {}
        error = None
        original_payload = None

        try:
            raw_body = self.read_raw_body()
            content_type = self.headers.get("Content-Type", "application/json")
            forward_body = raw_body

            if "application/json" in content_type.lower():
                payload = json.loads(raw_body.decode("utf-8") or "{}")
                if isinstance(payload, dict):
                    original_payload = dict(payload)
                    model = payload.get("model")
                    if model:
                        upstream_model = normalize_model(model)
                        payload["model"] = upstream_model
                    forward_body = json_bytes(payload)

            upstream_url = f"{CONFIG['upstream_base_url']}{path}"
            response = SESSION.post(
                upstream_url,
                headers=upstream_headers(content_type),
                data=forward_body,
                timeout=CONFIG.get("request_timeout_seconds", 120),
            )
            status_code = response.status_code
            response_body = response.content
            response_payload = None
            try:
                response_payload = response.json()
            except ValueError:
                pass

            if path == "/v1/images/generations" and is_missing_endpoint_response(response, response_payload):
                if not isinstance(original_payload, dict) or not upstream_model:
                    self.send_error_json(400, "Image generation fallback requires JSON body with model")
                    return
                response, response_payload = self.forward_image_generation_via_chat(original_payload, upstream_model)
                status_code = response.status_code
                response_body = response.content

            usage = extract_usage(response_payload)
            if not usage_has_tokens(usage) and isinstance(original_payload, dict):
                usage = estimate_chat_usage(original_payload, response_payload)
            if path == "/v1/images/generations" and response.status_code == 200 and isinstance(response_payload, dict):
                image_payload = images_response_from_chat(response_payload, original_payload.get("prompt", "") if original_payload else "")
                if image_payload["data"]:
                    response_body = json_bytes(image_payload)
                    response_payload = image_payload

            if isinstance(response_payload, dict) and status_code >= 400:
                error_obj = response_payload.get("error")
                error = json.dumps(error_obj, ensure_ascii=False) if error_obj else response.text[:500]
            elif status_code >= 400:
                error = response.text[:500]

            self.send_response(status_code)
            self.send_header("Content-Type", response.headers.get("Content-Type", "application/octet-stream"))
            self.send_header("Content-Length", str(len(response_body)))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(response_body)
        except json.JSONDecodeError as exc:
            status_code = 400
            error = f"Invalid JSON body: {exc}"
            self.send_error_json(400, error)
        except requests.RequestException as exc:
            status_code = 502
            error = str(exc)
            self.send_error_json(502, f"Upstream request failed: {exc}")
        finally:
            duration_ms = int((time.perf_counter() - started) * 1000)
            cost_info = calculate_cost(model or "", usage, upstream_model)
            STORE.insert_log(
                {
                    "request_id": request_id,
                    "created_at": created_at,
                    "api_key": mask_key(api_key),
                    "api_name": api_name,
                    "method": "POST",
                    "path": path,
                    "model": model,
                    "upstream_model": upstream_model,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "stream": False,
                    "error": error,
                    **cost_info,
                }
            )

    def forward_image_generation_via_chat(self, image_payload, upstream_model):
        chat_payload = build_image_chat_payload(image_payload, upstream_model)
        upstream_url = f"{CONFIG['upstream_base_url']}/v1/chat/completions"
        response = SESSION.post(
            upstream_url,
            headers=upstream_headers("application/json"),
            json=chat_payload,
            timeout=CONFIG.get("request_timeout_seconds", 120),
        )
        try:
            response_payload = response.json()
        except ValueError:
            response_payload = None
        return response, response_payload

    def proxy_stream_response(self, response):
        self.send_response(response.status_code)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_cors_headers()
        self.end_headers()
        streamed_text_parts = []
        try:
            for line in response.iter_lines(decode_unicode=True):
                event = self.normalize_sse_line(line)
                if event:
                    self.write_chunk(event)
                    streamed_text_parts.append(self.extract_stream_text(event))
            self.write_chunk(b"")
        except (BrokenPipeError, ConnectionResetError):
            pass
        return "".join(streamed_text_parts)

    def normalize_sse_line(self, line):
        if line is None:
            return None
        line = line.strip()
        if not line:
            return None
        if line.startswith(":"):
            return None
        if line.startswith("data:"):
            data = line[5:].strip()
        else:
            data = line
        if not data:
            return None
        return f"data: {data}\n\n".encode("utf-8")

    def extract_stream_text(self, event):
        try:
            text = event.decode("utf-8")
            data = text.strip()
            if not data.startswith("data:"):
                return ""
            data = data[5:].strip()
            if data == "[DONE]":
                return ""
            payload = json.loads(data)
            parts = []
            for choice in payload.get("choices", []):
                parts.append(extract_text(choice.get("delta")))
                parts.append(extract_text(choice.get("message")))
                parts.append(extract_text(choice.get("text")))
            return "".join(parts)
        except Exception:
            return ""

    def write_chunk(self, chunk):
        self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii"))
        if chunk:
            self.wfile.write(chunk)
        self.wfile.write(b"\r\n")
        self.wfile.flush()


def main():
    host = CONFIG.get("listen_host", "127.0.0.1")
    port = int(CONFIG.get("listen_port", 8000))
    server = ThreadingHTTPServer((host, port), ProxyHandler)
    print(f"Cherry proxy listening on http://{host}:{port}")
    print(f"Upstream Cherry Studio: {CONFIG['upstream_base_url']}")
    print(f"Usage database: {STORE.db_path}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping proxy...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

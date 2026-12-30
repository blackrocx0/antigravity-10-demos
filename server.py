import datetime
import hashlib
import hmac
import html
from html.parser import HTMLParser
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = BASE_DIR.parent
DB_PATH = BASE_DIR / "07-self-hosted-newsletter" / "newsletter.db"
AUDITOR_SAMPLE_DIR = BASE_DIR / "08-workspace-auditor" / "sample_archive"
HONEST_REPORT_PATH = BASE_DIR / "10-honest-test-swarm" / "honest_report.json"
SECURITY_REPORT_JSON = BASE_DIR / "09-security-audit-swarm" / "security_audit_report.json"
SECURITY_REPORT_MD = BASE_DIR / "09-security-audit-swarm" / "SECURITY_AUDIT_REPORT.md"

mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("text/markdown; charset=utf-8", ".md")

BURNER_DOMAINS = {
    "mailinator.com", "tempmail.com", "temp-mail.org", "10minutemail.com",
    "guerrillamail.com", "yopmail.com", "throwawaymail.com", "sharklasers.com",
    "getnada.com", "trashmail.com", "dispostable.com", "maildrop.cc",
    "fakeinbox.com", "mintemail.com", "mohmal.com", "burnermail.io",
    "tempail.com", "emailondeck.com", "mytemp.email", "spamgourmet.com",
    "guerrillamailblock.com", "pokemail.net", "grr.la", "yopmail.fr"
}

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DB_LOCK = threading.Lock()
TEST_RUN_LOCK = threading.Lock()
HMAC_KEY = secrets.token_bytes(32)
STATIC_BLOCKED_EXTS = {".py", ".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".db-journal", ".bat", ".log"}
MAX_BODY_HTML_LEN = 100_000


def is_safe_redirect_url(raw_url: str) -> bool:
    if not raw_url or any(ord(c) < 32 or c == "\\" for c in raw_url):
        return False
    if not raw_url.startswith("/") or raw_url.startswith("//"):
        return False
    parsed = urllib.parse.urlsplit(raw_url)
    return parsed.scheme == "" and parsed.netloc == ""


def is_safe_href(raw_url: str) -> bool:
    if not raw_url or any(ord(c) < 32 or c == "\\" for c in raw_url):
        return False
    low = raw_url.strip().lower()
    if low.startswith(("http://", "https://")):
        parsed = urllib.parse.urlsplit(low)
        return bool(parsed.netloc)
    return is_safe_redirect_url(raw_url.strip())


class SafeHTMLSanitizer(HTMLParser):
    ALLOWED_TAGS = {"p", "h1", "h2", "h3", "h4", "strong", "b", "em", "i", "u", "ul", "ol", "li", "br", "hr", "a", "code", "pre", "blockquote", "span", "div"}
    VOID_TAGS = {"br", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "embed", "svg"}:
            self.skip_depth += 1
            return
        if self.skip_depth > 0 or tag not in self.ALLOWED_TAGS:
            return
        clean_attrs = []
        if tag == "a":
            for k, v in attrs:
                if k.lower() == "href" and v and is_safe_href(v):
                    clean_attrs.append(f'href="{html.escape(v, quote=True)}"')
        attr_str = (" " + " ".join(clean_attrs)) if clean_attrs else ""
        self.out.append(f"<{tag}{attr_str}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "embed", "svg"}:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth > 0 or tag not in self.ALLOWED_TAGS or tag in self.VOID_TAGS:
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if self.skip_depth == 0:
            self.out.append(html.escape(data))

    def handle_entityref(self, name):
        if self.skip_depth == 0:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if self.skip_depth == 0:
            self.out.append(f"&#{name};")


def sanitize_email_html(raw_html: str) -> str:
    sanitizer = SafeHTMLSanitizer()
    sanitizer.feed(raw_html or "")
    sanitizer.close()
    return "".join(sanitizer.out)


def sign_unsubscribe(email: str, tracking_id: str) -> str:
    msg = f"{email}:{tracking_id}".encode("utf-8")
    return hmac.new(HMAC_KEY, msg, hashlib.sha256).hexdigest()[:24]


def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with DB_LOCK:
        conn = get_db()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS subscribers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    unlock_token TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS blocked_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS campaigns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    template_id TEXT NOT NULL DEFAULT 'editorial',
                    body_html TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    tested_at TEXT,
                    sent_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    campaign_id INTEGER,
                    recipient_email TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'broadcast',
                    subject TEXT NOT NULL,
                    rendered_html TEXT NOT NULL,
                    tracking_id TEXT UNIQUE NOT NULL,
                    opened_count INTEGER NOT NULL DEFAULT 0,
                    clicked_count INTEGER NOT NULL DEFAULT 0,
                    sent_at TEXT NOT NULL
                );
                """
            )
            cnt = conn.execute("SELECT COUNT(*) FROM subscribers").fetchone()[0]
            if cnt == 0:
                now = datetime.datetime.now(datetime.timezone.utc).isoformat()
                seed_subs = [
                    ("lin.wei@studio.tw", "林威廷", "active"),
                    ("maya.chen@designlab.io", "陳美雅", "active"),
                    ("kenji.sato@tokyo-tech.jp", "佐藤健二", "active"),
                    ("alex.wu@indiehacker.dev", "Alex Wu", "active"),
                    ("sophia.tsai@product.tw", "蔡宜芳", "unsubscribed"),
                ]
                for em, nm, st in seed_subs:
                    tok = secrets.token_urlsafe(18)
                    conn.execute(
                        "INSERT INTO subscribers (email, name, status, unlock_token, created_at) VALUES (?, ?, ?, ?, ?)",
                        (em, nm, st, tok, now),
                    )
                conn.execute(
                    "INSERT INTO blocked_attempts (email, reason, created_at) VALUES (?, ?, ?)",
                    ("bot99@mailinator.com", "Disposable/burner domain blocked (mailinator.com)", now),
                )
                conn.execute(
                    "INSERT INTO blocked_attempts (email, reason, created_at) VALUES (?, ?, ?)",
                    ("test123@10minutemail.com", "Disposable/burner domain blocked (10minutemail.com)", now),
                )
                default_body = (
                    "<h2>本週 AI 實戰週報：從九份空拍到自架電子報</h2>"
                    "<p>嗨 {{name}}，這週我們實測了 10 個 Antigravity 真實案例，包含用本地腳本建立低成本電子報系統。</p>"
                    "<p><a href=\"/01-jiufen-aerial/index.html\">點此查看九份空拍 3D 展示</a> 或 "
                    "<a href=\"/08-workspace-auditor/index.html\">試用百個專案資料夾自動健檢工具</a>。</p>"
                )
                conn.execute(
                    "INSERT INTO campaigns (title, subject, template_id, body_html, status, tested_at, sent_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    ("Issue #01 — Antigravity 10 玩法首發測試", "【AI Compass #01】100 位訂閱者每月成本不到 0.5 美元的電子報實戰", "editorial", default_body, "sent", now, now, now),
                )
                cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                for idx, (em, nm, _st) in enumerate(seed_subs[:4]):
                    tid = secrets.token_hex(12)
                    rendered = render_email_template(
                        "【AI Compass #01】100 位訂閱者每月成本不到 0.5 美元的電子報實戰",
                        default_body,
                        nm,
                        em,
                        tid,
                        "editorial",
                    )
                    conn.execute(
                        "INSERT INTO outbox (campaign_id, recipient_email, kind, subject, rendered_html, tracking_id, opened_count, clicked_count, sent_at) VALUES (?, ?, 'broadcast', ?, ?, ?, ?, ?, ?)",
                        (cid, em, "【AI Compass #01】100 位訂閱者每月成本不到 0.5 美元的電子報實戰", rendered, tid, 1 if idx < 3 else 0, 1 if idx < 2 else 0, now),
                    )
            conn.commit()
        finally:
            conn.close()


def render_email_template(subject: str, body_html: str, name: str, email: str, tracking_id: str, template_id: str = "editorial") -> str:
    safe_name = html.escape(name or email.split("@")[0])
    sig = sign_unsubscribe(email, tracking_id)
    unsub_url = f"/api/newsletter/unsubscribe?email={urllib.parse.quote(email)}&token={urllib.parse.quote(tracking_id)}&sig={sig}"
    clean_body = sanitize_email_html(body_html)
    body_personalized = clean_body.replace("{{name}}", safe_name).replace("{{unsubscribe_url}}", html.escape(unsub_url, quote=True))

    def _wrap_link(match):
        href = html.unescape(match.group(1))
        if href.startswith("/api/newsletter/unsubscribe") or not is_safe_redirect_url(href):
            return f'href="{html.escape(href, quote=True)}"'
        tracked = f"/api/newsletter/track/click?tid={urllib.parse.quote(tracking_id)}&url={urllib.parse.quote(href)}"
        return f'href="{tracked}"'

    body_personalized = re.sub(r'href="([^"]+)"', _wrap_link, body_personalized)
    accent = "#0ea5e9" if template_id == "tech" else ("#d97706" if template_id == "digest" else "#10b981")
    bg = "#0f172a" if template_id == "tech" else "#faf8f5"
    card_bg = "#1e293b" if template_id == "tech" else "#ffffff"
    fg = "#e2e8f0" if template_id == "tech" else "#1f2937"
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head><meta charset="utf-8"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:24px;background:{bg};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;color:{fg};">
  <div style="max-width:620px;margin:0 auto;background:{card_bg};border-radius:14px;overflow:hidden;border:1px solid rgba(148,163,184,0.25);">
    <div style="height:6px;background:{accent};"></div>
    <div style="padding:28px 32px;">
      <div style="font-size:12px;letter-spacing:0.12em;text-transform:uppercase;color:{accent};font-weight:700;margin-bottom:8px;">AI COMPASS · SELF-HOSTED NEWSLETTER</div>
      <h1 style="margin:0 0 18px;font-size:22px;line-height:1.35;">{html.escape(subject)}</h1>
      <div style="font-size:15px;line-height:1.75;">{body_personalized}</div>
      <hr style="border:none;border-top:1px solid rgba(148,163,184,0.25);margin:28px 0 16px;">
      <div style="font-size:12px;color:#64748b;">
        Sent via Local AWS-SES Compatible Self-Hosted Engine ·
        <a href="{html.escape(unsub_url, quote=True)}" style="color:{accent};">一鍵取消訂閱</a>
      </div>
    </div>
  </div>
  <img src="/api/newsletter/track/open?tid={urllib.parse.quote(tracking_id)}" width="1" height="1" alt="" style="display:block;border:0;" />
</body>
</html>"""


def validate_email_policy(email: str):
    email = (email or "").strip().lower()
    if not email or len(email) > 254 or not EMAIL_RE.match(email):
        return False, "電子郵件格式無效"
    local, domain = email.rsplit("@", 1)
    if domain in BURNER_DOMAINS or any(kw in domain for kw in ("tempmail", "throwaway", "burner", "10min", "guerrilla", "yopmail", "trashmail", "fakeinbox")):
        return False, f"Disposable/burner domain blocked ({domain})"
    if local.startswith("noreply") or local.startswith("donotreply"):
        return False, f"Role/no-reply address blocked ({local}@)"
    return True, "ok"


def scan_projects(target_key: str):
    if target_key == "sample120":
        root = AUDITOR_SAMPLE_DIR
        root_label = "模擬多媒體資料庫 (120 個專案)"
    else:
        root = WORKSPACE_ROOT
        root_label = "本機工作區 (ANTI)"

    if not root.exists():
        return {"error": f"Target not available: {target_key}"}

    skip_dirs = {".git", "node_modules", "__pycache__", ".venv"}
    ext_groups = {
        "video": {".mp4", ".mov", ".webm", ".mkv", ".avi"},
        "image": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"},
        "audio": {".wav", ".mp3", ".ogg", ".flac", ".m4a"},
        "code": {".py", ".js", ".mjs", ".ts", ".html", ".css", ".json", ".bat", ".sh", ".command"},
        "docs": {".md", ".txt", ".pdf", ".srt", ".vtt", ".csv", ".ics"},
    }

    projects = []
    total_files = 0
    total_bytes = 0
    by_category = {k: 0 for k in list(ext_groups.keys()) + ["other"]}
    anomalies_summary = {"missing_readme": 0, "messy_names": 0, "large_binaries": 0, "empty_dirs": 0, "temp_files": 0}
    max_files_cap = 20000

    top_entries = sorted(root.iterdir(), key=lambda p: p.name.lower())
    for entry in top_entries:
        if not entry.is_dir() or entry.name in skip_dirs or entry.name.startswith("."):
            continue
        p_files = 0
        p_bytes = 0
        p_cats = {k: 0 for k in by_category}
        has_readme = False
        issues = []
        seen_names = {}

        if " " in entry.name or "副本" in entry.name or "copy" in entry.name.lower() or "未命名" in entry.name or "new folder" in entry.name.lower():
            issues.append("資料夾命名不規範 (含空白或暫存命名)")
            anomalies_summary["messy_names"] += 1

        for dirpath, dirnames, filenames in os.walk(entry, followlinks=False):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            if not dirnames and not filenames:
                issues.append(f"空資料夾: {Path(dirpath).relative_to(entry)}")
                anomalies_summary["empty_dirs"] += 1
            for fname in filenames:
                if total_files >= max_files_cap:
                    break
                fpath = Path(dirpath) / fname
                try:
                    sz = fpath.stat().st_size
                except OSError:
                    sz = 0
                p_files += 1
                p_bytes += sz
                total_files += 1
                total_bytes += sz

                low = fname.lower()
                if low in {"readme.md", "readme.txt", "readme"}:
                    has_readme = True
                if low.endswith((".tmp", ".bak", ".old")) or "final_v2_final" in low or "copy" in low:
                    issues.append(f"疑似暫存/重複命名檔案: {fname}")
                    anomalies_summary["temp_files"] += 1
                if sz > 10 * 1024 * 1024:
                    issues.append(f"大型二進位檔 ({sz / (1024*1024):.1f} MB): {fname}")
                    anomalies_summary["large_binaries"] += 1

                seen_names.setdefault(low, []).append(str(fpath.relative_to(entry)))
                ext = fpath.suffix.lower()
                matched = False
                for cat, exts in ext_groups.items():
                    if ext in exts:
                        p_cats[cat] += 1
                        by_category[cat] += 1
                        matched = True
                        break
                if not matched:
                    p_cats["other"] += 1
                    by_category["other"] += 1
            if total_files >= max_files_cap:
                break

        if not has_readme:
            issues.append("缺少 README 說明文件")
            anomalies_summary["missing_readme"] += 1

        dup_names = [k for k, v in seen_names.items() if len(v) > 1]
        if dup_names:
            issues.append(f"同名檔案出現在多處: {', '.join(dup_names[:3])}")

        health = "clean" if not issues else ("warn" if len(issues) <= 2 else "messy")
        projects.append({
            "name": entry.name,
            "file_count": p_files,
            "size_mb": round(p_bytes / (1024 * 1024), 2),
            "categories": p_cats,
            "health": health,
            "issues": issues[:8],
        })

    return {
        "target": target_key,
        "root_path": root_label,
        "project_count": len(projects),
        "total_files": total_files,
        "total_size_mb": round(total_bytes / (1024 * 1024), 2),
        "by_category": by_category,
        "anomalies_summary": anomalies_summary,
        "projects": projects,
    }


def load_calendar_state():
    cal_path = BASE_DIR / "08-workspace-auditor" / "content_calendar.json"
    posts_path = BASE_DIR / "08-workspace-auditor" / "published_posts.json"
    if not cal_path.exists() or not posts_path.exists():
        return {"calendar": [], "posts": []}
    try:
        return {
            "calendar": json.loads(cal_path.read_text(encoding="utf-8")),
            "posts": json.loads(posts_path.read_text(encoding="utf-8")),
        }
    except (OSError, json.JSONDecodeError):
        return {"calendar": [], "posts": []}


def safe_resolve_static(rel_path: str):
    try:
        clean = urllib.parse.unquote(rel_path.split("?", 1)[0]).lstrip("/")
        if "\x00" in clean:
            return None
        if not clean:
            clean = "index.html"
        base_resolved = BASE_DIR.resolve()
        candidate = (BASE_DIR / clean).resolve()
        candidate.relative_to(base_resolved)
        if candidate.is_dir():
            candidate = (candidate / "index.html").resolve()
            candidate.relative_to(base_resolved)
    except (ValueError, OSError):
        return None

    if not candidate.exists() or not candidate.is_file():
        return None
    if any(part.startswith(".") for part in candidate.relative_to(base_resolved).parts):
        return None
    if candidate.suffix.lower() in STATIC_BLOCKED_EXTS or ".db" in candidate.name.lower():
        return None
    return candidate


class ShowcaseHandler(http.server.BaseHTTPRequestHandler):
    server_version = "Antigravity10Demos/1.1"

    def setup(self):
        super().setup()
        try:
            self.connection.settimeout(15.0)
        except OSError:
            pass

    def log_message(self, fmt, *args):
        msg = (fmt % args).replace("\r", "").replace("\n", "")
        sys.stderr.write(f"[{self.log_date_time_string()}] {msg}\n")

    def _add_security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")

    def _is_same_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urllib.parse.urlsplit(origin)
        host = (parsed.hostname or "").lower()
        return host in {"127.0.0.1", "localhost"}

    def _send_json(self, data, status=200):
        payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self._add_security_headers()
        self.end_headers()
        self.wfile.write(payload)

    def _send_html(self, content: str, status=200):
        payload = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self._add_security_headers()
        self.end_headers()
        self.wfile.write(payload)

    def _read_json_body(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return None, ("Content-Type 必須為 application/json", 415)
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            return None, ("無效的 Content-Length", 400)
        if length > 2 * 1024 * 1024:
            return None, ("請求內容過大", 413)
        if length <= 0:
            return {}, None
        try:
            raw = self.rfile.read(length).decode("utf-8")
            parsed = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, ("無效的 JSON 內容", 400)
        if not isinstance(parsed, dict):
            return None, ("JSON 根節點必須為物件", 400)
        return parsed, None

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/health":
            return self._send_json({"status": "ok", "apps": 10})

        if path == "/api/newsletter/stats":
            with DB_LOCK:
                conn = get_db()
                try:
                    subs = [dict(r) for r in conn.execute("SELECT id, email, name, status, created_at FROM subscribers ORDER BY id DESC").fetchall()]
                    blocked = [dict(r) for r in conn.execute("SELECT id, email, reason, created_at FROM blocked_attempts ORDER BY id DESC LIMIT 20").fetchall()]
                    campaigns = [dict(r) for r in conn.execute("SELECT * FROM campaigns ORDER BY id DESC").fetchall()]
                    outbox = [dict(r) for r in conn.execute("SELECT id, campaign_id, recipient_email, kind, subject, opened_count, clicked_count, sent_at FROM outbox ORDER BY id DESC LIMIT 50").fetchall()]
                    totals = conn.execute("SELECT COUNT(*) as total, SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) as active FROM subscribers").fetchone()
                    mail_stats = conn.execute("SELECT COUNT(*) as sent, COALESCE(SUM(opened_count),0) as opens, COALESCE(SUM(clicked_count),0) as clicks FROM outbox WHERE kind='broadcast'").fetchone()
                    blocked_cnt = conn.execute("SELECT COUNT(*) FROM blocked_attempts").fetchone()[0]
                finally:
                    conn.close()
            return self._send_json({
                "total_subscribers": totals["total"] or 0,
                "active_subscribers": totals["active"] or 0,
                "blocked_count": blocked_cnt,
                "broadcast_sent": mail_stats["sent"] or 0,
                "total_opens": mail_stats["opens"] or 0,
                "total_clicks": mail_stats["clicks"] or 0,
                "subscribers": subs,
                "blocked_attempts": blocked,
                "campaigns": campaigns,
                "outbox": outbox,
            })

        if path == "/api/newsletter/outbox-item":
            try:
                oid = int(qs.get("id", ["0"])[0] or 0)
            except ValueError:
                return self._send_json({"error": "無效的信件 ID"}, 400)
            with DB_LOCK:
                conn = get_db()
                try:
                    row = conn.execute("SELECT id, campaign_id, recipient_email, kind, subject, rendered_html, opened_count, clicked_count, sent_at FROM outbox WHERE id = ?", (oid,)).fetchone()
                finally:
                    conn.close()
            if not row:
                return self._send_json({"error": "Outbox item not found"}, 404)
            return self._send_json(dict(row))

        if path == "/api/newsletter/track/open":
            tid = qs.get("tid", [""])[0]
            if tid:
                with DB_LOCK:
                    conn = get_db()
                    try:
                        conn.execute("UPDATE outbox SET opened_count = opened_count + 1 WHERE tracking_id = ?", (tid,))
                        conn.commit()
                    finally:
                        conn.close()
            gif = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
            self.send_response(200)
            self.send_header("Content-Type", "image/gif")
            self.send_header("Content-Length", str(len(gif)))
            self.send_header("Cache-Control", "no-store")
            self._add_security_headers()
            self.end_headers()
            self.wfile.write(gif)
            return

        if path == "/api/newsletter/track/click":
            tid = qs.get("tid", [""])[0]
            target_url = qs.get("url", ["/"])[0]
            if not is_safe_redirect_url(target_url):
                target_url = "/"
            if tid:
                with DB_LOCK:
                    conn = get_db()
                    try:
                        conn.execute("UPDATE outbox SET clicked_count = clicked_count + 1 WHERE tracking_id = ?", (tid,))
                        conn.commit()
                    finally:
                        conn.close()
            self.send_response(302)
            self.send_header("Location", target_url)
            self._add_security_headers()
            self.end_headers()
            return

        if path == "/api/newsletter/unsubscribe":
            email = qs.get("email", [""])[0].strip().lower()
            token = qs.get("token", [""])[0].strip()
            sig = qs.get("sig", [""])[0].strip()
            valid = bool(email and token and sig and hmac.compare_digest(sig, sign_unsubscribe(email, token)))
            if not valid:
                return self._send_html("<!doctype html><html><meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;background:#0f172a;color:#e2e8f0;'><h2>無效的退訂簽章</h2><p><a href='/07-self-hosted-newsletter/index.html'>返回電子報首頁</a></p></body></html>", 400)
            # Show confirmation form instead of mutating state on GET
            return self._send_html(
                f"<!doctype html><html><meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;background:#0f172a;color:#e2e8f0;'>"
                f"<h2>確認取消訂閱</h2><p>確定要將 {html.escape(email)} 移出訂閱名單嗎？</p>"
                f"<button id='btn' style='padding:10px 18px;border-radius:8px;background:#ef4444;color:#fff;border:0;cursor:pointer;'>確認取消訂閱</button>"
                f"<p id='res'></p><script>"
                f"document.getElementById('btn').onclick=async()=>{{const r=await fetch('/api/newsletter/unsubscribe',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{email:{json.dumps(email)},token:{json.dumps(token)},sig:{json.dumps(sig)}}})}});const d=await r.json();document.getElementById('res').textContent=d.message||d.error;}};"
                f"</script></body></html>"
            )

        if path == "/api/newsletter/guide":
            token = qs.get("token", [""])[0].strip()
            if not token:
                return self._send_json({"error": "請先訂閱以解鎖指南"}, 403)
            with DB_LOCK:
                conn = get_db()
                try:
                    sub = conn.execute("SELECT email, name FROM subscribers WHERE unlock_token = ? AND status = 'active'", (token,)).fetchone()
                finally:
                    conn.close()
            if not sub:
                return self._send_json({"error": "無效或未啟用的訂閱 Token"}, 403)
            guide_md = (
                f"# Google Antigravity 10 種玩法實戰指引（解鎖給 {sub['name'] or sub['email']}）\n\n"
                "## 交活三句話\n"
                "1. **先交報告，別直接動手**\n"
                "2. **好消息、壞消息都要報**\n"
                "3. **大案子開工前，先評估額度與範圍**\n"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="antigravity-starter-guide.md"')
            self.send_header("Content-Length", str(len(guide_md)))
            self.send_header("Cache-Control", "no-store")
            self._add_security_headers()
            self.end_headers()
            self.wfile.write(guide_md)
            return

        if path == "/api/auditor/scan":
            target = qs.get("target", ["workspace"])[0]
            if target not in {"workspace", "sample120"}:
                return self._send_json({"error": "Invalid target"}, 400)
            return self._send_json(scan_projects(target))

        if path == "/api/auditor/calendar":
            return self._send_json(load_calendar_state())

        if path == "/api/security/report":
            try:
                data = json.loads(SECURITY_REPORT_JSON.read_text(encoding="utf-8")) if SECURITY_REPORT_JSON.exists() else {}
                md_text = SECURITY_REPORT_MD.read_text(encoding="utf-8") if SECURITY_REPORT_MD.exists() else ""
            except (OSError, json.JSONDecodeError):
                return self._send_json({"error": "無法讀取安全審查報告"}, 500)
            return self._send_json({"report": data, "markdown": md_text})

        if path == "/api/tests/latest":
            if HONEST_REPORT_PATH.exists():
                try:
                    return self._send_json(json.loads(HONEST_REPORT_PATH.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    return self._send_json({"error": "測試報告格式異常"}, 500)
            return self._send_json({"status": "not_run", "message": "尚未執行測試"}, 404)

        fpath = safe_resolve_static(path)
        if not fpath:
            return self._send_json({"error": "Not found"}, 404)

        ctype, _ = mimetypes.guess_type(str(fpath))
        ctype = ctype or "application/octet-stream"
        file_size = fpath.stat().st_size
        range_header = self.headers.get("Range")

        if range_header and range_header.startswith("bytes="):
            m = re.match(r"bytes=(\d*)-(\d*)$", range_header.strip())
            if m and (m.group(1) or m.group(2)):
                if not m.group(1):
                    # Suffix range bytes=-N
                    suffix_len = int(m.group(2))
                    start = max(0, file_size - suffix_len)
                    end = file_size - 1
                else:
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else file_size - 1
                    end = min(end, file_size - 1)
                if 0 <= start <= end < file_size:
                    length = end - start + 1
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                    self.send_header("Content-Length", str(length))
                    self._add_security_headers()
                    self.end_headers()
                    with open(fpath, "rb") as f:
                        f.seek(start)
                        rem = length
                        while rem > 0:
                            chunk = f.read(min(65536, rem))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            rem -= len(chunk)
                    return
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self._add_security_headers()
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(file_size))
        self._add_security_headers()
        self.end_headers()
        with open(fpath, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def do_POST(self):
        if not self._is_same_origin():
            return self._send_json({"error": "Cross-origin POST rejected"}, 403)
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body, err = self._read_json_body()
        if err:
            return self._send_json({"error": err[0]}, err[1])

        now = datetime.datetime.now(datetime.timezone.utc).isoformat()

        if path == "/api/newsletter/subscribe":
            email = str(body.get("email") or "").strip().lower()
            name = str(body.get("name") or "").strip()[:60]
            ok, reason = validate_email_policy(email)
            with DB_LOCK:
                conn = get_db()
                try:
                    if not ok:
                        conn.execute(
                            "INSERT INTO blocked_attempts (email, reason, created_at) VALUES (?, ?, ?)",
                            (email or "(empty)", reason, now),
                        )
                        conn.commit()
                        return self._send_json({"accepted": False, "reason": reason}, 400)
                    existing = conn.execute("SELECT id, status FROM subscribers WHERE email = ?", (email,)).fetchone()
                    if existing:
                        # Do not overwrite unsubscribed users or leak existing unlock_token
                        return self._send_json({
                            "accepted": False,
                            "reason": "此 Email 已在訂閱系統記錄中，為保護隱私不直接重發解鎖金鑰。",
                        }, 409)
                    token = secrets.token_urlsafe(18)
                    conn.execute(
                        "INSERT INTO subscribers (email, name, status, unlock_token, created_at) VALUES (?, ?, 'active', ?, ?)",
                        (email, name or email.split("@")[0], token, now),
                    )
                    tid = secrets.token_hex(12)
                    welcome_html = render_email_template(
                        "歡迎訂閱 AI Compass！你的《10 種玩法指南》已解鎖",
                        f"<p>嗨 {{{{name}}}}，感謝訂閱！點擊下方連結下載指南：</p><p><a href=\"/api/newsletter/guide?token={urllib.parse.quote(token)}\">下載 Antigravity 實戰指南</a></p>",
                        name or email.split("@")[0],
                        email,
                        tid,
                        "editorial",
                    )
                    conn.execute(
                        "INSERT INTO outbox (campaign_id, recipient_email, kind, subject, rendered_html, tracking_id, sent_at) VALUES (NULL, ?, 'welcome', ?, ?, ?, ?)",
                        (email, "歡迎訂閱 AI Compass！你的《10 種玩法指南》已解鎖", welcome_html, tid, now),
                    )
                    conn.commit()
                finally:
                    conn.close()
            return self._send_json({
                "accepted": True,
                "email": email,
                "unlock_token": token,
                "guide_url": f"/api/newsletter/guide?token={urllib.parse.quote(token)}",
            })

        if path == "/api/newsletter/unsubscribe":
            email = str(body.get("email") or "").strip().lower()
            token = str(body.get("token") or "").strip()
            sig = str(body.get("sig") or "").strip()
            if not (email and token and sig and hmac.compare_digest(sig, sign_unsubscribe(email, token))):
                return self._send_json({"error": "無效的退訂簽章"}, 400)
            with DB_LOCK:
                conn = get_db()
                try:
                    row = conn.execute("SELECT id FROM outbox WHERE recipient_email = ? AND tracking_id = ?", (email, token)).fetchone()
                    if not row:
                        return self._send_json({"error": "找不到對應信件紀錄"}, 404)
                    conn.execute("UPDATE subscribers SET status = 'unsubscribed' WHERE email = ?", (email,))
                    conn.commit()
                finally:
                    conn.close()
            return self._send_json({"ok": True, "message": f"{email} 已成功取消訂閱"})

        if path == "/api/newsletter/campaigns":
            title = str(body.get("title") or "").strip()[:120]
            subject = str(body.get("subject") or "").strip()[:180]
            template_id = str(body.get("template_id") or "editorial")
            body_html = str(body.get("body_html") or "")
            if not title or not subject or not body_html:
                return self._send_json({"error": "標題、主旨與內容不可為空"}, 400)
            if len(body_html) > MAX_BODY_HTML_LEN:
                return self._send_json({"error": "內文長度超過 100 KB 上限"}, 400)
            if template_id not in {"editorial", "tech", "digest"}:
                template_id = "editorial"
            clean_body = sanitize_email_html(body_html)
            with DB_LOCK:
                conn = get_db()
                try:
                    cur = conn.execute(
                        "INSERT INTO campaigns (title, subject, template_id, body_html, status, created_at) VALUES (?, ?, ?, ?, 'draft', ?)",
                        (title, subject, template_id, clean_body, now),
                    )
                    cid = cur.lastrowid
                    conn.commit()
                finally:
                    conn.close()
            return self._send_json({"id": cid, "status": "draft"})

        if path == "/api/newsletter/send-test":
            try:
                cid = int(body.get("campaign_id") or 0)
            except (ValueError, TypeError):
                return self._send_json({"error": "無效的 campaign_id"}, 400)
            test_email = str(body.get("test_email") or "admin-preview@localhost.local").strip()[:254]
            if "@" not in test_email:
                return self._send_json({"error": "測試信箱格式無效"}, 400)
            with DB_LOCK:
                conn = get_db()
                try:
                    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()
                    if not camp:
                        return self._send_json({"error": "Campaign not found"}, 404)
                    tid = secrets.token_hex(12)
                    rendered = render_email_template(f"[TEST] {camp['subject']}", camp["body_html"], "測試管理員", test_email, tid, camp["template_id"])
                    conn.execute(
                        "INSERT INTO outbox (campaign_id, recipient_email, kind, subject, rendered_html, tracking_id, sent_at) VALUES (?, ?, 'test', ?, ?, ?, ?)",
                        (cid, test_email, f"[TEST] {camp['subject']}", rendered, tid, now),
                    )
                    conn.execute("UPDATE campaigns SET tested_at = ?, status = CASE WHEN status='draft' THEN 'tested' ELSE status END WHERE id = ?", (now, cid))
                    conn.commit()
                finally:
                    conn.close()
            return self._send_json({"ok": True, "tested_at": now, "test_email": test_email})

        if path == "/api/newsletter/broadcast":
            try:
                cid = int(body.get("campaign_id") or 0)
            except (ValueError, TypeError):
                return self._send_json({"error": "無效的 campaign_id"}, 400)
            with DB_LOCK:
                conn = get_db()
                try:
                    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()
                    if not camp:
                        return self._send_json({"error": "Campaign not found"}, 404)
                    if not camp["tested_at"]:
                        return self._send_json({
                            "error": "安全閘門攔截：必須先完成「寄送測試信 (Send Test)」才允許群發給所有訂閱者！"
                        }, 400)
                    subs = conn.execute("SELECT email, name FROM subscribers WHERE status = 'active'").fetchall()
                finally:
                    conn.close()

            # Pre-render outside DB_LOCK
            prepared = []
            for s in subs:
                tid = secrets.token_hex(12)
                rendered = render_email_template(camp["subject"], camp["body_html"], s["name"], s["email"], tid, camp["template_id"])
                prepared.append((cid, s["email"], camp["subject"], rendered, tid, now))

            with DB_LOCK:
                conn = get_db()
                try:
                    conn.executemany(
                        "INSERT INTO outbox (campaign_id, recipient_email, kind, subject, rendered_html, tracking_id, sent_at) VALUES (?, ?, 'broadcast', ?, ?, ?, ?)",
                        prepared,
                    )
                    conn.execute("UPDATE campaigns SET status = 'sent', sent_at = ? WHERE id = ?", (now, cid))
                    conn.commit()
                finally:
                    conn.close()
            return self._send_json({"ok": True, "sent_count": len(prepared), "sent_at": now})

        if path == "/api/auditor/backfill":
            state = load_calendar_state()
            cal = state["calendar"]
            posts = state["posts"]
            updated = []
            matched_count = 0
            for item in cal:
                new_item = dict(item)
                if not new_item.get("live_url"):
                    key = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", item["topic"].lower())
                    for p in posts:
                        pkey = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", p["title"].lower())
                        if p["platform"] == item["platform"] and (key in pkey or pkey in key or p.get("campaign_code") == item.get("campaign_code")):
                            new_item["live_url"] = p["url"]
                            new_item["status"] = "已回填連結"
                            new_item["matched_by"] = "campaign_code & title match"
                            matched_count += 1
                            break
                updated.append(new_item)
            return self._send_json({"matched_count": matched_count, "calendar": updated})

        if path == "/api/tests/run":
            runner = BASE_DIR / "10-honest-test-swarm" / "run_honest_tests.py"
            if not runner.exists():
                return self._send_json({"error": "Runner script not found"}, 404)
            if not TEST_RUN_LOCK.acquire(blocking=False):
                return self._send_json({"error": "測試正在執行中，請稍候再試"}, 429)
            try:
                port = self.server.server_address[1]
                try:
                    res = subprocess.run(
                        [sys.executable, str(runner), "--port", str(port)],
                        cwd=str(BASE_DIR),
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                except subprocess.TimeoutExpired:
                    return self._send_json({"error": "測試執行逾時"}, 504)
                if res.returncode == 0 and HONEST_REPORT_PATH.exists():
                    return self._send_json(json.loads(HONEST_REPORT_PATH.read_text(encoding="utf-8")))
                return self._send_json({"error": "測試執行異常"}, 500)
            finally:
                TEST_RUN_LOCK.release()

        return self._send_json({"error": "Unknown API endpoint"}, 404)


def run_server(port=8788):
    init_db()
    http.server.ThreadingHTTPServer.allow_reuse_address = False
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), ShowcaseHandler)
    print(f"Antigravity 10 Demos Hub listening on http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8788
    run_server(p)

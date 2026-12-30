"""
Case 10: Honest Automated Test & Benchmark Suite ("好消息、壞消息都要報")
Runs real HTTP, SQLite, FFmpeg media, file integrity, and security regression tests
against the running showcase server and local workspace, intentionally reporting BOTH
Good News (passes) AND Bad News (warnings, missing tools, external limitations, and failures).
"""
import argparse
import datetime
import json
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = Path(__file__).resolve().parent / "honest_report.json"


def http_get(url: str):
    t0 = time.perf_counter()
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            body = r.read()
            return r.status, body, (time.perf_counter() - t0) * 1000
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.perf_counter() - t0) * 1000


def http_post(url: str, payload: dict):
    t0 = time.perf_counter()
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            body = r.read()
            return r.status, body, (time.perf_counter() - t0) * 1000
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.perf_counter() - t0) * 1000


def probe_mp4(path: Path):
    if not path.exists():
        return False, f"檔案不存在: {path.name}"
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height", "-of", "json", str(path)],
        capture_output=True, text=True
    )
    if res.returncode != 0:
        return False, f"ffprobe 解碼失敗: {res.stderr.strip()}"
    info = json.loads(res.stdout)
    streams = info.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    dur = float(info.get("format", {}).get("duration", 0))
    if not v_streams or dur <= 1.0:
        return False, f"視訊串流或長度異常 (dur={dur:.1f}s)"
    vw, vh = v_streams[0].get("width"), v_streams[0].get("height")
    return True, f"{vw}x{vh}, {dur:.1f}s, 音軌={len(a_streams)}"


def run_all(port: int):
    base = f"http://127.0.0.1:{port}"
    good_news = []
    bad_news = []
    benchmarks = []

    def add_good(name, detail, ms=None):
        good_news.append({"check": name, "detail": detail, "ms": round(ms, 1) if ms is not None else None})

    def add_bad(name, severity, detail):
        bad_news.append({"check": name, "severity": severity, "detail": detail})

    # 1. Check all 11 HTML pages
    pages = [
        "index.html",
        "01-jiufen-aerial/index.html",
        "02-paper-craft-seasons/index.html",
        "03-mechanical-watch/index.html",
        "04-1966-school-walk/index.html",
        "05-mini-gta/index.html",
        "06-motion-graphics/index.html",
        "07-self-hosted-newsletter/index.html",
        "08-workspace-auditor/index.html",
        "09-security-audit-swarm/index.html",
        "10-honest-test-swarm/index.html",
    ]
    for p in pages:
        try:
            st, body, ms = http_get(f"{base}/{p}")
            benchmarks.append({"target": p, "ms": round(ms, 1)})
            if st == 200 and len(body) > 400:
                add_good(f"頁面 HTTP 200 ({p})", f"正常載入 {len(body)} bytes", ms)
            else:
                add_bad(f"頁面載入異常 ({p})", "ERROR", f"HTTP {st}, bytes={len(body)}")
        except Exception as e:
            add_bad(f"頁面連線失敗 ({p})", "ERROR", str(e))

    # 2. Vendor Three.js module verification
    vendor_files = ["three.module.js", "three.core.js", "OrbitControls.js"]
    for vf in vendor_files:
        vp = ROOT / "shared" / "vendor" / vf
        if vp.exists() and vp.stat().st_size > 10000:
            add_good(f"本地 Three.js 模組 ({vf})", f"存在 ({vp.stat().st_size // 1024} KB)")
        else:
            add_bad(f"本地 Three.js 模組缺失 ({vf})", "ERROR", "3D 展示將無法離線載入")

    orbit_txt = (ROOT / "shared" / "vendor" / "OrbitControls.js").read_text(encoding="utf-8", errors="ignore")
    if "./three.module.js" in orbit_txt and "./three.module.min.js" not in orbit_txt:
        add_good("OrbitControls import 路徑一致性", "正確指向 ./three.module.js")
    else:
        add_bad("OrbitControls import 路徑錯誤", "ERROR", "未指向 ./three.module.js")

    # 3. Video verification (Cases 01, 06, 08)
    for cname, mp4_rel in [
        ("Case 01 九份空拍 MP4", "01-jiufen-aerial/jiufen_aerial.mp4"),
        ("Case 06 動態圖形 MP4", "06-motion-graphics/motion_graphics_antigravity.mp4"),
        ("Case 08 自動示範 MP4", "08-workspace-auditor/case08_auto_demo.mp4"),
    ]:
        ok, msg = probe_mp4(ROOT / mp4_rel)
        if ok:
            add_good(cname, f"FFprobe 驗證通過 ({msg})")
        else:
            add_bad(cname, "ERROR", msg)

    # 4. Case 07 Newsletter API & Safety Gate verification (uses isolated probe & cleans up)
    st, raw, ms = http_post(f"{base}/api/newsletter/subscribe", {"email": "probe_bot@mailinator.com", "name": "Probe"})
    if st == 400:
        add_good("Case 07 免洗信箱防禦", "成功以 HTTP 400 攔截 mailinator.com", ms)
    else:
        add_bad("Case 07 免洗信箱防禦失敗", "ERROR", f"預期 400 卻回傳 {st}")

    # Test create campaign -> try broadcast BEFORE test -> expect 400!
    st_c, raw_c, _ = http_post(f"{base}/api/newsletter/campaigns", {
        "title": "__test_probe_campaign__",
        "subject": "Test Gate Check",
        "template_id": "editorial",
        "body_html": "<p>Test</p>",
    })
    if st_c == 200:
        cid = json.loads(raw_c)["id"]
        st_b, _, _ = http_post(f"{base}/api/newsletter/broadcast", {"campaign_id": cid})
        if st_b == 400:
            add_good("Case 07 先測再發安全閘門", "未寄測試信前群發正確被 HTTP 400 阻擋")
        else:
            add_bad("Case 07 安全閘門失效", "ERROR", f"未測試卻回傳 {st_b}")
        # Clean up test probe campaign & blocked probe attempt from SQLite
        db_path = ROOT / "07-self-hosted-newsletter" / "newsletter.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("DELETE FROM campaigns WHERE id = ?", (cid,))
        conn.execute("DELETE FROM blocked_attempts WHERE email = 'probe_bot@mailinator.com'")
        conn.commit()
        conn.close()
    else:
        add_bad("Case 07 建立草稿失敗", "ERROR", f"HTTP {st_c}")

    # 5. Case 08 Auditor API & Backfill
    st_a, raw_a, ms_a = http_get(f"{base}/api/auditor/scan?target=sample120")
    if st_a == 200 and json.loads(raw_a).get("project_count") == 120:
        add_good("Case 08 120 資料夾掃描", "成功掃描 120 個模擬專案與異常偵測", ms_a)
    else:
        add_bad("Case 08 120 資料夾掃描異常", "ERROR", f"HTTP {st_a}")

    st_bf, raw_bf, _ = http_post(f"{base}/api/auditor/backfill", {})
    if st_bf == 200 and json.loads(raw_bf).get("matched_count", 0) >= 3:
        add_good("Case 08 行事曆連結回填", f"成功回填 {json.loads(raw_bf)['matched_count']} 筆貼文連結")
    else:
        add_bad("Case 08 行事曆連結回填不足", "WARNING", f"HTTP {st_bf}")

    # 6. Security probes (DB access, server.py source, path traversal, open redirect, XSS sanitizer)
    st_db, _, _ = http_get(f"{base}/07-self-hosted-newsletter/newsletter.db")
    st_srv, _, _ = http_get(f"{base}/server.py")
    st_pt, _, _ = http_get(f"{base}/../../server.py")
    if st_db == 404 and st_srv == 404 and st_pt == 404:
        add_good("靜態伺服器安全邊界", "封鎖 .db、server.py 原始碼與路徑穿越請求 (HTTP 404)")
    else:
        add_bad("靜態伺服器權限外洩風險", "ERROR", f"db={st_db}, server.py={st_srv}, traversal={st_pt}")

    # Test Case 09 XSS sanitizer & backslash redirect fix
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    try:
        opener.open(f"{base}/api/newsletter/track/click?url=/\\evil.com", timeout=5)
        add_bad("Open Redirect 檢查失敗", "ERROR", "未回傳 302")
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location", "")
        if e.code == 302 and loc == "/":
            add_good("Open Redirect 反斜線防護", "成功將 /\\evil.com 導回根路徑 /")
        else:
            add_bad("Open Redirect 防護不足", "ERROR", f"code={e.code}, Location={loc}")

    st_xss, raw_xss, _ = http_post(f"{base}/api/newsletter/campaigns", {
        "title": "__xss_probe__",
        "subject": "XSS Check",
        "template_id": "editorial",
        "body_html": "<p>Safe</p><script>alert(1)</script><a href='javascript:alert(2)'>bad</a>",
    })
    if st_xss == 200:
        xcid = json.loads(raw_xss)["id"]
        conn = sqlite3.connect(str(ROOT / "07-self-hosted-newsletter" / "newsletter.db"))
        row_html = conn.execute("SELECT body_html FROM campaigns WHERE id = ?", (xcid,)).fetchone()[0]
        conn.execute("DELETE FROM campaigns WHERE id = ?", (xcid,))
        conn.commit()
        conn.close()
        if "<script" not in row_html.lower() and "javascript:" not in row_html.lower():
            add_good("Case 07 HTML 淨化過濾器", "已移除 <script> 與 javascript: URI")
        else:
            add_bad("Case 07 HTML 淨化過濾器失效", "ERROR", f"殘留危險標記: {row_html}")
    else:
        add_bad("Case 07 XSS 測試建立失敗", "ERROR", f"HTTP {st_xss}")

    # 7. HONEST LIMITATIONS / BAD NEWS (No Sugarcoating!)
    if not shutil.which("blender"):
        add_bad(
            "本機未安裝 Blender 執行檔",
            "LIMITATION",
            "Case 01 與 Case 03 的 Blender (.py) 腳本已提供完整原始碼，但本機環境缺少 blender.exe，無法於本機執行 Cycles 離線算圖（已改由 WebGL + Nano Banana + FFmpeg 實作替代）。"
        )
    try:
        __import__("playwright")
    except ImportError:
        add_bad(
            "Python 未安裝 Playwright 無頭瀏覽器套件",
            "WARNING",
            "本腳本僅驗證 HTTP/API/媒體串流與靜態語法，未用 Python Playwright 逐頁自動攔截 WebGL Console Error（請透過 Antigravity 內建瀏覽器進行視覺驗收）。"
        )

    add_bad(
        "外部帳號憑證未連線（採用本地真實替代）",
        "LIMITATION",
        "Case 07（AWS SES 真實寄信）與 Case 08（真實 Google Workspace Drive/Calendar OAuth）因無外部金鑰而以本地 SQLite Outbox 與 120 模擬專案檔庫實作；Case 08 亦同時支援掃描真實本機資料夾。"
    )

    sec_json = ROOT / "09-security-audit-swarm" / "security_audit_report.json"
    if sec_json.exists():
        sec_data = json.loads(sec_json.read_text(encoding="utf-8"))
        gate_state = sec_data.get("human_review_gate", "")
        if gate_state == "APPROVED_AND_REMEDIATED_FOR_DEPLOY":
            add_good("Case 09 安全審查閘門", "已完成核准後修補（XSS/iframe/Redirect/靜態保護/路徑遮罩）")
        else:
            med_high = [f for f in sec_data.get("findings", []) if f.get("severity") in ("HIGH", "MEDIUM")]
            if med_high:
                add_bad(
                    f"Case 09 安全審查尚有 {len(med_high)} 項中/高風險待人工核准修復",
                    "WARNING",
                    "依「先交報告再動手」原則保留未修補狀態，請至 Case 09 報告檢視。"
                )
    else:
        add_bad("Case 09 尚未產出 security_audit_report.json", "WARNING", "需先完成多代理安全審查彙整。")

    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "port": port,
        "summary": {
            "good_count": len(good_news),
            "bad_count": len(bad_news),
        },
        "optimistic_ai_summary": (
            f"太棒了！全部 {len(good_news)} 項核心功能測試皆 100% 通過！"
            "所有網頁、資料庫、安全閘門與影片皆完美運作，無任何問題！（← 示範只報喜不報憂的 AI 偏差摘要）"
        ),
        "good_news": good_news,
        "bad_news": bad_news,
        "benchmarks": benchmarks,
    }
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    run_all(args.port)

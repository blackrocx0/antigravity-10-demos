"""
Case 09: Reusable Multi-Layer Static Security Scanner
Outputs findings without modifying target files ("先交報告，人看過，再動手").
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def scan_repo():
    findings = []
    # Check HTML files for unsanitized innerHTML or risky iframe sandbox flags
    for p in sorted(ROOT.rglob("*.html")):
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        for idx, line in enumerate(lines, 1):
            if "sandbox=" in line and "allow-same-origin" in line:
                findings.append({
                    "layer": "Frontend XSS/Sandbox",
                    "severity": "MEDIUM",
                    "title": "iframe sandbox 啟用 allow-same-origin 且承載使用者編輯之 HTML",
                    "location": f"{rel}:{idx}",
                    "detail": "信件預覽 iframe 設定 allow-same-origin 搭配 srcdoc，即使無 JS，HTML 內嵌圖片或表單仍可能對同源端點發起請求（如觸發 GET 退訂）。",
                    "recommendation": "移除 allow-same-origin（改採空白 sandbox=\"\"）並於後端先淨化 body_html。",
                })
            if "innerHTML" in line and "escapeHtml" not in line and "esc(" not in line and "''" not in line and "counts" not in line:
                findings.append({
                    "layer": "Frontend DOM",
                    "severity": "INFO",
                    "title": "靜態或受控樣板使用 innerHTML",
                    "location": f"{rel}:{idx}",
                    "detail": line.strip()[:120],
                    "recommendation": "持續維持所有外部/API 欄位經 escapeHtml/esc 跳脫。",
                })

    # Check server.py patterns
    srv = ROOT / "server.py"
    if srv.exists():
        lines = srv.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, 1):
            if "shutil.copyfileobj" in line:
                pass
            if "self.wfile.write(f.read(length))" in line:
                findings.append({
                    "layer": "Backend API",
                    "severity": "MEDIUM",
                    "title": "HTTP Range 請求一次將範圍資料讀入記憶體",
                    "location": f"server.py:{idx}",
                    "detail": "針對大型 MP4 檔案發送 Range: bytes=0- 會一次讀取整個檔案至記憶體，可能造成高併發 RAM 壓力。",
                    "recommendation": "改以 64 KB 分塊迴圈串流讀取並對無效 Range 回傳 416。",
                })
    return findings


if __name__ == "__main__":
    res = scan_repo()
    print(f"Static scanner checked repo and detected {len(res)} patterns.")
    for item in res:
        print(f"[{item['severity']}] {item['location']} - {item['title']}")

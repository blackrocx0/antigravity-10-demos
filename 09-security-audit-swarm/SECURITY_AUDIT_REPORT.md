# Case 09：一隊 AI 分層安全審查報告（Security Audit Swarm）

> **人工審查閘門（Human Review Gate — 交活第一句：「先交報告，別直接動手」）**
> 本報告依 Patrick C Toulme 的 Swarm 安全審查模式產出：先完成多層唯讀審查並提交報告，經人工確認授權後再於公開部署前套用修補。
>
> **人工核准後修補狀態（2026-12-30）**：經使用者核准於上線前套用修補後，已完成以下關鍵強化：
> - 後端 `server.py`：新增 `SafeHTMLSanitizer` 淨化 `body_html`、修復 `/api/newsletter/track/click` 反斜線 Open Redirect、改用 `secrets` CSPRNG 與 HMAC 確認式退訂、實作 64KB Range 分塊與 `416`、靜態端點封鎖 `.py` / `.db*` / 隱藏檔、隱藏本機絕對路徑、加入 `TEST_RUN_LOCK` 與 `Origin` / `Content-Type` 驗證及安全回應標頭。
> - 前端 `07-self-hosted-newsletter/index.html` 與 `01-jiufen-aerial/index.html`：信件預覽 `<iframe sandbox="">` 移除 `allow-same-origin`、移除內聯 `onerror` 屬性。

## 審查分工與實際執行紀錄（誠實揭露）
- **Layer 1｜Backend & SQLite API Auditor**：由獨立 Subagent (`3f2a7e90`) 逐行審查 `server.py` 完成，共識別出 14 條（整理彙整如下）。
- **Layer 2｜Frontend XSS & Sandbox Auditor**：原派發 Subagent (`f2f55ec8`) 因 Flash 額度達上限 (`429 RESOURCE_EXHAUSTED`) 中止，改由主代理搭配靜態掃描器直接逐檔完成審查。
- **Layer 3｜Infra, Subprocess & Filesystem Auditor**：原派發 Subagent (`dd02208a`) 同樣因 `429` 額度中止，改由主代理與 `run_security_audit.py` 直接審查所有 `.py` 腳本與資產目錄。

---

## 🔴 HIGH（高風險 — 建議優先核准修復）

1. **管理與寫入端點缺乏身分驗證與權限控管**（`server.py:354-385`, `577-649`, `673-686`）
   - `GET /api/newsletter/stats`、`outbox-item`、`POST /api/newsletter/broadcast`、`POST /api/tests/run` 目前無管理員 Token，可讀取訂閱者 Email/解鎖 Token 或觸發群發與測試子程序。
   - **建議修復**：加上管理員 Bearer Token / Session 驗證與敏感欄位遮罩。
2. **CSRF 與 GET 退訂無聲觸發**（`server.py:336-341`, `422-436`, `527-686`）
   - `do_POST` 未檢查 `Content-Type` 與 `Origin/Referer`；`GET /api/newsletter/unsubscribe` 使用 GET 變更資料庫狀態。
   - **建議修復**：POST 檢查 Origin 與 JSON Content-Type；退訂改為 GET 確認頁 + POST 執行 + HMAC 簽章。
3. **電子報 `body_html` 未過濾即嵌入 HTML 模板**（`server.py:146-176`, `577-595`）
   - `subject` 與 `name` 已有 `html.escape()`，但 `body_html` 直接插入模板內，存在 Stored XSS 風險。
   - **建議修復**：實作白名單 HTML Sanitizer，只允許安全排版標籤與 `http/https/` 相對連結。
4. **重複訂閱同一 Email 時回傳既有 `unlock_token` 並重新啟用**（`server.py:531-575`）
   - 任何呼叫者輸入已知訂閱者 Email 即可重新啟用已退訂帳號並取得其 `unlock_token`。
   - **建議修復**：重複訂閱改為僅寄送驗證信，不在 HTTP 回應暴露既有 Token。

---

## 🟠 MEDIUM（中風險）

5. **信件預覽 `<iframe>` 設定 `sandbox="allow-same-origin"`**（`07-self-hosted-newsletter/index.html:130, 245`）— 搭配 GET 退訂可能讓內嵌圖片請求觸發同源端點。建議改為嚴格 `sandbox=""`。
6. **`/api/newsletter/track/click` 反斜線 Open Redirect 繞過**（`server.py:403-420`）— 僅擋非 `/` 與 `//`，未擋 `/\evil.com`。建議改用 `urllib.parse.urlsplit` 嚴格檢查。
7. **靜態檔案黑名單過窄**（`server.py:299-315`）— 可直接讀取 `server.py` 與 `.db-wal` 等非公開檔案。建議改用公開資產白名單或阻擋 `.py` / `.db*`。
8. **HTTP Range 一次讀入完整範圍至記憶體**（`server.py:498-516`）— 大型 MP4 `bytes=0-` 會造成記憶體飆升，且未回傳 `416`。建議改為 64 KB 分塊串流。
9. **工作區同步掃描與測試端點缺少執行鎖**（`server.py:192-284`, `673-686`）— `scan_projects` 會暴露本機絕對路徑且無頻率限制；`/api/tests/run` 缺乏鎖定保護。

---

## 🟡 LOW & ℹ️ INFO（低風險與良好實踐確認）

- **LOW**：Token 建議從 `sha256(time.time())` 改為 `secrets.token_urlsafe(24)`；回應建議補上 `X-Content-Type-Options: nosniff`、`Referrer-Policy` 與 `CSP`；移除 Case 01 inline `onerror`。
- **INFO（已確認安全）**：
  - `server.py` 全數 SQLite 查詢皆採 `?` 參數化綁定（無 SQL Injection）。
  - Case 07/08/09/10 前端列表皆透過 `escapeHtml()`/`esc()` 跳脫輸出。
  - 所有 FFmpeg / Python 子程序皆以清單參數 (`shell=False`) 呼叫，且無任何硬編碼密鑰。

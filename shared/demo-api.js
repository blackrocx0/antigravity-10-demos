/**
 * Dual-mode API bridge for Antigravity 10 Demos:
 * - On localhost / 127.0.0.1 with server.py running: uses real SQLite & Python backend APIs.
 * - On GitHub Pages / static hosts: provides a complete browser-local engine (localStorage + static JSON snapshots + live fetch probes)
 *   so all 10 cases remain genuinely interactive online without needing a Python backend.
 */
(function () {
  const isLocalServer =
    (location.hostname === '127.0.0.1' || location.hostname === 'localhost') &&
    location.protocol.startsWith('http');

  const ROOT_PREFIX = location.pathname.match(/\/(0\d|10)-[^/]+\//) ? '../' : './';
  const STORAGE_KEY = 'antigravity_10_demos_newsletter_v1';

  const BURNER_DOMAINS = new Set([
    'mailinator.com', 'tempmail.com', 'temp-mail.org', '10minutemail.com',
    'guerrillamail.com', 'yopmail.com', 'throwawaymail.com', 'sharklasers.com',
    'getnada.com', 'trashmail.com', 'dispostable.com', 'maildrop.cc',
    'fakeinbox.com', 'mintemail.com', 'mohmal.com', 'burnermail.io',
    'tempail.com', 'emailondeck.com', 'mytemp.email', 'spamgourmet.com'
  ]);

  function escHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  }

  function sanitizeBasicHtml(raw) {
    const tpl = document.createElement('template');
    tpl.innerHTML = String(raw || '');
    const allowed = new Set(['P', 'H1', 'H2', 'H3', 'H4', 'STRONG', 'B', 'EM', 'I', 'U', 'UL', 'OL', 'LI', 'BR', 'HR', 'A', 'CODE', 'PRE', 'BLOCKQUOTE', 'SPAN', 'DIV']);
    const walk = node => {
      for (const child of [...node.childNodes]) {
        if (child.nodeType === Node.ELEMENT_NODE) {
          if (!allowed.has(child.tagName)) {
            child.remove();
            continue;
          }
          for (const attr of [...child.attributes]) {
            if (child.tagName === 'A' && attr.name === 'href') {
              const v = attr.value.trim();
              if (!/^https?:\/\//i.test(v) && !/^\/[^/\\]/.test(v)) child.removeAttribute('href');
            } else {
              child.removeAttribute(attr.name);
            }
          }
          walk(child);
        }
      }
    };
    walk(tpl.content);
    return tpl.innerHTML;
  }

  function renderLocalEmail(subject, bodyHtml, name, email, tplId) {
    const safeName = escHtml(name || email.split('@')[0]);
    const bodyClean = sanitizeBasicHtml(bodyHtml).replaceAll('{{name}}', safeName);
    const accent = tplId === 'tech' ? '#0ea5e9' : (tplId === 'digest' ? '#d97706' : '#10b981');
    const bg = tplId === 'tech' ? '#0f172a' : '#faf8f5';
    const card = tplId === 'tech' ? '#1e293b' : '#ffffff';
    const fg = tplId === 'tech' ? '#e2e8f0' : '#1f2937';
    return `<!DOCTYPE html><html lang="zh-Hant"><meta charset="utf-8"><body style="margin:0;padding:24px;background:${bg};font-family:sans-serif;color:${fg};"><div style="max-width:600px;margin:0 auto;background:${card};border-radius:12px;overflow:hidden;border:1px solid rgba(148,163,184,0.25);"><div style="height:6px;background:${accent};"></div><div style="padding:24px;"><div style="font-size:12px;color:${accent};font-weight:700;margin-bottom:6px;">AI COMPASS · BROWSER LOCAL DEMO ENGINE</div><h2 style="margin:0 0 14px;">${escHtml(subject)}</h2><div style="line-height:1.7;">${bodyClean}</div></div></div></body></html>`;
  }

  function getStore() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) return JSON.parse(saved);
    } catch (_) {}
    const now = new Date().toISOString();
    const defBody = '<h2>本週 AI 實戰週報：從九份空拍到自架電子報</h2><p>嗨 {{name}}，這週我們實測了 10 個 Antigravity 真實案例。</p>';
    const seed = {
      nextId: 10,
      subscribers: [
        { id: 1, email: 'lin.wei@studio.tw', name: '林威廷', status: 'active', created_at: now },
        { id: 2, email: 'maya.chen@designlab.io', name: '陳美雅', status: 'active', created_at: now },
        { id: 3, email: 'kenji.sato@tokyo-tech.jp', name: '佐藤健二', status: 'active', created_at: now },
        { id: 4, email: 'alex.wu@indiehacker.dev', name: 'Alex Wu', status: 'active', created_at: now },
        { id: 5, email: 'sophia.tsai@product.tw', name: '蔡宜芳', status: 'unsubscribed', created_at: now },
      ],
      blocked_attempts: [
        { id: 1, email: 'bot99@mailinator.com', reason: 'Disposable/burner domain blocked (mailinator.com)', created_at: now },
        { id: 2, email: 'test123@10minutemail.com', reason: 'Disposable/burner domain blocked (10minutemail.com)', created_at: now },
      ],
      campaigns: [
        { id: 1, title: 'Issue #01 — Antigravity 10 玩法首發測試', subject: '【AI Compass #01】100 位訂閱者每月成本不到 0.5 美元的電子報實戰', template_id: 'editorial', body_html: defBody, status: 'sent', tested_at: now, sent_at: now, created_at: now },
      ],
      outbox: [
        { id: 1, campaign_id: 1, recipient_email: 'lin.wei@studio.tw', kind: 'broadcast', subject: '【AI Compass #01】100 位訂閱者每月成本不到 0.5 美元的電子報實戰', rendered_html: renderLocalEmail('【AI Compass #01】實戰', defBody, '林威廷', 'lin.wei@studio.tw', 'editorial'), opened_count: 1, clicked_count: 1, sent_at: now },
        { id: 2, campaign_id: 1, recipient_email: 'maya.chen@designlab.io', kind: 'broadcast', subject: '【AI Compass #01】100 位訂閱者每月成本不到 0.5 美元的電子報實戰', rendered_html: renderLocalEmail('【AI Compass #01】實戰', defBody, '陳美雅', 'maya.chen@designlab.io', 'editorial'), opened_count: 1, clicked_count: 0, sent_at: now },
      ],
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(seed));
    return seed;
  }

  function saveStore(st) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(st));
  }

  function jsonResponse(data, status = 200) {
    return new Response(JSON.stringify(data), {
      status,
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    });
  }

  async function handleStaticApi(endpoint, options = {}) {
    const u = new URL(endpoint, 'http://local.invalid');
    const path = u.pathname;
    const method = (options.method || 'GET').toUpperCase();
    const body = options.body ? JSON.parse(options.body) : {};
    const now = new Date().toISOString();

    if (path === '/api/health') {
      return jsonResponse({ status: 'ok', apps: 10, mode: 'static-pages' });
    }

    if (path === '/api/newsletter/stats') {
      const st = getStore();
      const active = st.subscribers.filter(s => s.status === 'active').length;
      const bc = st.outbox.filter(o => o.kind === 'broadcast');
      return jsonResponse({
        total_subscribers: st.subscribers.length,
        active_subscribers: active,
        blocked_count: st.blocked_attempts.length,
        broadcast_sent: bc.length,
        total_opens: bc.reduce((a, b) => a + b.opened_count, 0),
        total_clicks: bc.reduce((a, b) => a + b.clicked_count, 0),
        subscribers: st.subscribers,
        blocked_attempts: st.blocked_attempts,
        campaigns: st.campaigns,
        outbox: st.outbox.map(({ rendered_html, ...rest }) => rest),
      });
    }

    if (path === '/api/newsletter/outbox-item') {
      const id = Number(u.searchParams.get('id'));
      const st = getStore();
      const item = st.outbox.find(o => o.id === id);
      if (!item) return jsonResponse({ error: 'Not found' }, 404);
      item.opened_count += 1;
      saveStore(st);
      return jsonResponse(item);
    }

    if (path === '/api/newsletter/subscribe' && method === 'POST') {
      const email = String(body.email || '').trim().toLowerCase();
      const name = String(body.name || '').trim().slice(0, 60);
      const st = getStore();
      const valid = /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$/.test(email);
      const domain = email.split('@')[1] || '';
      if (!valid || BURNER_DOMAINS.has(domain) || /(tempmail|throwaway|burner|10min|guerrilla|yopmail|trashmail)/.test(domain)) {
        const reason = !valid ? '電子郵件格式無效' : `Disposable/burner domain blocked (${domain})`;
        st.blocked_attempts.unshift({ id: st.nextId++, email: email || '(empty)', reason, created_at: now });
        saveStore(st);
        return jsonResponse({ accepted: false, reason }, 400);
      }
      if (st.subscribers.some(s => s.email === email)) {
        return jsonResponse({ accepted: false, reason: '此 Email 已在訂閱名單中（線上靜態模式保護既有 Token 不重複回傳）' }, 409);
      }
      const token = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
      st.subscribers.unshift({ id: st.nextId++, email, name: name || email.split('@')[0], status: 'active', created_at: now });
      st.outbox.unshift({
        id: st.nextId++, campaign_id: null, recipient_email: email, kind: 'welcome',
        subject: '歡迎訂閱 AI Compass！指南已解鎖',
        rendered_html: renderLocalEmail('歡迎訂閱 AI Compass！', '<p>嗨 {{name}}，感謝訂閱《AI Compass》！你的實戰指南已解鎖。</p>', name, email, 'editorial'),
        opened_count: 0, clicked_count: 0, sent_at: now,
      });
      saveStore(st);
      const guideText = `# Google Antigravity 10 種玩法實戰指引（解鎖給 ${name || email}）\n\n1. 先交報告，別直接動手\n2. 好消息、壞消息都要報\n3. 大案子開工前，先評估額度與範圍\n`;
      const guideUrl = URL.createObjectURL(new Blob([guideText], { type: 'text/markdown;charset=utf-8' }));
      return jsonResponse({ accepted: true, email, unlock_token: token, guide_url: guideUrl });
    }

    if (path === '/api/newsletter/campaigns' && method === 'POST') {
      const title = String(body.title || '').trim();
      const subject = String(body.subject || '').trim();
      const body_html = String(body.body_html || '');
      if (!title || !subject || !body_html) return jsonResponse({ error: '標題、主旨與內容不可為空' }, 400);
      const st = getStore();
      const id = st.nextId++;
      st.campaigns.unshift({ id, title, subject, template_id: body.template_id || 'editorial', body_html: sanitizeBasicHtml(body_html), status: 'draft', tested_at: null, sent_at: null, created_at: now });
      saveStore(st);
      return jsonResponse({ id, status: 'draft' });
    }

    if (path === '/api/newsletter/send-test' && method === 'POST') {
      const cid = Number(body.campaign_id);
      const st = getStore();
      const camp = st.campaigns.find(c => c.id === cid);
      if (!camp) return jsonResponse({ error: 'Campaign not found' }, 404);
      camp.tested_at = now;
      if (camp.status === 'draft') camp.status = 'tested';
      st.outbox.unshift({
        id: st.nextId++, campaign_id: cid, recipient_email: 'admin-preview@github-pages.demo', kind: 'test',
        subject: '[TEST] ' + camp.subject,
        rendered_html: renderLocalEmail('[TEST] ' + camp.subject, camp.body_html, '測試管理員', 'admin-preview@github-pages.demo', camp.template_id),
        opened_count: 0, clicked_count: 0, sent_at: now,
      });
      saveStore(st);
      return jsonResponse({ ok: true, tested_at: now });
    }

    if (path === '/api/newsletter/broadcast' && method === 'POST') {
      const cid = Number(body.campaign_id);
      const st = getStore();
      const camp = st.campaigns.find(c => c.id === cid);
      if (!camp) return jsonResponse({ error: 'Campaign not found' }, 404);
      if (!camp.tested_at) return jsonResponse({ error: '安全閘門攔截：必須先完成「寄送測試信 (Send Test)」才允許群發給所有訂閱者！' }, 400);
      const activeSubs = st.subscribers.filter(s => s.status === 'active');
      for (const s of activeSubs) {
        st.outbox.unshift({
          id: st.nextId++, campaign_id: cid, recipient_email: s.email, kind: 'broadcast',
          subject: camp.subject,
          rendered_html: renderLocalEmail(camp.subject, camp.body_html, s.name, s.email, camp.template_id),
          opened_count: 0, clicked_count: 0, sent_at: now,
        });
      }
      camp.status = 'sent'; camp.sent_at = now;
      saveStore(st);
      return jsonResponse({ ok: true, sent_count: activeSubs.length, sent_at: now });
    }

    if (path === '/api/auditor/scan') {
      const target = u.searchParams.get('target') === 'workspace' ? 'workspace_snapshot.json' : 'sample120_snapshot.json';
      return fetch(ROOT_PREFIX + '08-workspace-auditor/' + target);
    }

    if (path === '/api/auditor/calendar') {
      const r = await fetch(ROOT_PREFIX + '08-workspace-auditor/content_calendar.json');
      const cal = await r.json();
      return jsonResponse({ calendar: cal });
    }

    if (path === '/api/auditor/backfill' && method === 'POST') {
      const [calR, postsR] = await Promise.all([
        fetch(ROOT_PREFIX + '08-workspace-auditor/content_calendar.json'),
        fetch(ROOT_PREFIX + '08-workspace-auditor/published_posts.json'),
      ]);
      const cal = await calR.json();
      const posts = await postsR.json();
      let matched = 0;
      const updated = cal.map(item => {
        if (item.live_url) return item;
        const hit = posts.find(p => p.platform === item.platform && p.campaign_code === item.campaign_code);
        if (hit) {
          matched++;
          return { ...item, live_url: hit.url, status: '已回填連結' };
        }
        return item;
      });
      return jsonResponse({ matched_count: matched, calendar: updated });
    }

    if (path === '/api/security/report') {
      const [repR, mdR] = await Promise.all([
        fetch(ROOT_PREFIX + '09-security-audit-swarm/security_audit_report.json'),
        fetch(ROOT_PREFIX + '09-security-audit-swarm/SECURITY_AUDIT_REPORT.md'),
      ]);
      return jsonResponse({ report: await repR.json(), markdown: await mdR.text() });
    }

    if (path === '/api/tests/latest') {
      return fetch(ROOT_PREFIX + '10-honest-test-swarm/honest_report.json');
    }

    if (path === '/api/tests/run' && method === 'POST') {
      const good_news = [];
      const bad_news = [
        { check: 'GitHub Pages 純靜態託管環境', severity: 'LIMITATION', detail: '線上靜態網頁模式不執行 Python 後端 / SQLite 伺服器，Case 07 改用瀏覽器 localStorage、Case 08 改用靜態掃描快照執行互動（本機執行 python server.py 可切換為完整 SQLite 模式）。' },
        { check: '本機 Blender / Playwright 依賴環境', severity: 'LIMITATION', detail: 'Blender (.py) 與 FFprobe 媒體轉檔腳本屬於本機工具鏈，於純瀏覽器模式不直接執行算圖。' },
      ];
      const checks = [
        'index.html', '01-jiufen-aerial/index.html', '02-paper-craft-seasons/index.html',
        '03-mechanical-watch/index.html', '04-1966-school-walk/index.html', '05-mini-gta/index.html',
        '06-motion-graphics/index.html', '07-self-hosted-newsletter/index.html', '08-workspace-auditor/index.html',
        '09-security-audit-swarm/index.html', '10-honest-test-swarm/index.html',
        'shared/vendor/three.module.js', '01-jiufen-aerial/jiufen_aerial.mp4',
        '06-motion-graphics/motion_graphics_antigravity.mp4', '08-workspace-auditor/case08_auto_demo.mp4',
      ];
      for (const rel of checks) {
        const t0 = performance.now();
        try {
          const res = await fetch(ROOT_PREFIX + rel, { method: rel.endsWith('.mp4') ? 'HEAD' : 'GET' });
          const ms = +(performance.now() - t0).toFixed(1);
          if (res.ok) good_news.push({ check: '線上靜態資源 (' + rel + ')', detail: 'HTTP ' + res.status, ms });
          else bad_news.push({ check: '資源異常 (' + rel + ')', severity: 'ERROR', detail: 'HTTP ' + res.status });
        } catch (err) {
          bad_news.push({ check: '連線錯誤 (' + rel + ')', severity: 'ERROR', detail: String(err) });
        }
      }
      return jsonResponse({
        generated_at: now,
        summary: { good_count: good_news.length, bad_count: bad_news.length },
        optimistic_ai_summary: `太棒了！全部 ${good_news.length} 項公開網址資源皆 100% 載入成功！（← 示範忽略靜態限制的報喜摘要）`,
        good_news,
        bad_news,
      });
    }

    return jsonResponse({ error: 'Not implemented in static fallback' }, 404);
  }

  window.AntigravityApi = {
    isLocalServer,
    async apiFetch(endpoint, options) {
      if (isLocalServer) {
        try {
          const res = await fetch(endpoint, options);
          if (res.status !== 404 && res.status !== 501 && res.status !== 405) return res;
        } catch (_) {}
      }
      return handleStaticApi(endpoint, options);
    },
  };
})();

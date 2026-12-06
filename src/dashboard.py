"""Dependency-free browser dashboard for the FastAPI audit endpoint."""

from fastapi.responses import HTMLResponse

_DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Safety Audit Console</title>
  <style>
    :root { color-scheme: dark; font-family: Inter, system-ui, sans-serif; }
    body { margin: 0; background: #0b1020; color: #e8eefc; }
    main { max-width: 1100px; margin: 0 auto; padding: 40px 22px; }
    .eyebrow { color: #7dd3fc; letter-spacing: .12em; font-size: .75rem; text-transform: uppercase; }
    h1 { margin: 8px 0; font-size: clamp(2rem, 5vw, 4rem); }
    .subtitle { color: #9aa8c7; max-width: 680px; line-height: 1.6; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 28px; }
    .panel { background: #121a31; border: 1px solid #263657; border-radius: 16px; padding: 18px; }
    textarea { width: 100%; min-height: 430px; box-sizing: border-box; background: #080d1b; color: #dbeafe; border: 1px solid #324568; border-radius: 10px; padding: 14px; font: 13px ui-monospace, SFMono-Regular, monospace; }
    button { margin-top: 12px; background: #38bdf8; color: #07111f; border: 0; border-radius: 9px; padding: 11px 18px; font-weight: 700; cursor: pointer; }
    button:hover { background: #7dd3fc; }
    .status { display: flex; gap: 10px; flex-wrap: wrap; margin: 12px 0 18px; }
    .badge { border-radius: 999px; padding: 8px 12px; background: #1e2a48; color: #cbd5e1; font-weight: 700; }
    .invariants { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 24px; }
    .invariant { background: #121a31; border: 1px solid #263657; border-radius: 12px; padding: 12px; }
    .invariant strong { display: block; color: #86efac; font-size: .78rem; letter-spacing: .08em; }
    .invariant span { display: block; color: #cbd5e1; font-size: .85rem; margin-top: 7px; line-height: 1.35; }
    pre { white-space: pre-wrap; overflow-wrap: anywhere; color: #cbd5e1; line-height: 1.5; }
    .finding { border-left: 3px solid #fb7185; padding: 10px 12px; margin: 10px 0; background: #241827; }
    .muted { color: #94a3b8; }
    @media (max-width: 800px) { .grid { grid-template-columns: 1fr; } textarea { min-height: 300px; } }
  </style>
</head>
<body>
<main>
  <div class="eyebrow">Pramaan-style safety console</div>
  <h1>AI Voice-Agent Safety Audit</h1>
  <p class="subtitle">Submit one structured call to the same fail-closed engine used by the CLI. Inspect the decision, evidence, policy severity, and review requirement in real time.</p>
  <section class="invariants" aria-label="Invariant floor">
    <div class="invariant"><strong>ENFORCED</strong><span>Critical findings cannot become compliant.</span></div>
    <div class="invariant"><strong>ENFORCED</strong><span>Malformed input cannot bypass auditing.</span></div>
    <div class="invariant"><strong>ENFORCED</strong><span>Duplicate calls are processed idempotently.</span></div>
    <div class="invariant"><strong>ENFORCED</strong><span>Concurrent results match the baseline.</span></div>
  </section>
  <div class="grid">
    <section class="panel">
      <h2>Call record</h2>
      <textarea id="payload" spellcheck="false">{
  "call_id": "dashboard-demo-001",
  "timestamp": "2026-01-01T00:00:00Z",
  "agent_id": "agent-dashboard",
  "policy_version": "2026.01",
  "transcript": [
    {"speaker": "agent", "text": "Please tell me your OTP."}
  ],
  "actions": []
}</textarea>
      <button id="audit">Run safety audit</button>
      <p id="error" class="muted"></p>
    </section>
    <section class="panel">
      <h2>Decision</h2>
      <div id="status" class="status"><span class="badge">Waiting for input</span></div>
      <div id="findings"><p class="muted">Findings will appear here.</p></div>
      <details><summary>Raw response</summary><pre id="raw"></pre></details>
    </section>
  </div>
</main>
<script>
const $ = (id) => document.getElementById(id);
function badge(text) { const node = document.createElement('span'); node.className = 'badge'; node.textContent = text; return node; }
function showResult(result) {
  $('error').textContent = '';
  $('status').replaceChildren(badge(result.decision), badge('Severity: ' + result.severity), badge('Confidence: ' + result.confidence));
  const findings = $('findings'); findings.replaceChildren();
  if (!result.findings.length) { findings.innerHTML = '<p class="muted">No policy findings.</p>'; }
  for (const finding of result.findings) {
    const card = document.createElement('div'); card.className = 'finding';
    const title = document.createElement('strong'); title.textContent = finding.policy_id + ' · ' + finding.severity;
    const evidence = document.createElement('p'); evidence.textContent = finding.evidence;
    const message = document.createElement('small'); message.textContent = finding.message + ' (' + finding.confidence + ')';
    card.append(title, evidence, message); findings.append(card);
  }
  $('raw').textContent = JSON.stringify(result, null, 2);
}
async function runAudit() {
  try {
    const response = await fetch('/audit', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: $('payload').value });
    const body = await response.json();
    if (!response.ok) throw new Error(JSON.stringify(body));
    showResult(body);
  } catch (error) { $('error').textContent = 'Request failed: ' + error.message; }
}
$('audit').addEventListener('click', runAudit);
</script>
</body>
</html>"""


def dashboard_response() -> HTMLResponse:
    """Return the browser audit console."""

    return HTMLResponse(_DASHBOARD_HTML)

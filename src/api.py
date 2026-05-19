"""FastAPI server — the HTTP interface for the exhibition agent."""

import uuid
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from .agent import ExhibitionAgent
from .profile_extractor import ProfileExtractor
from .rate_limiter import RateLimiter
from . import storage

app = FastAPI(title="展会智能顾问", version="1.0.0")
agent = ExhibitionAgent()
extractor = ProfileExtractor()
limiter = RateLimiter()


# ---------- Models ----------

class RegisterRequest(BaseModel):
    name: str
    company: str
    phone: str = ""
    email: str = ""


class RegisterResponse(BaseModel):
    session_id: str


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    profile_completion: float
    missing_fields: list[str]
    phase: str


# ---------- API Routes ----------

@app.post("/api/register", response_model=RegisterResponse)
async def register(req: RegisterRequest, request: Request):
    limiter.check_ip_rate(request)
    session_id = str(uuid.uuid4())
    storage.save_lead(session_id, req.name, req.company, req.phone, req.email)
    return RegisterResponse(session_id=session_id)


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, request: Request):
    limiter.check_ip_rate(request)
    limiter.check_session_limit(req.session_id)

    if not storage.lead_exists(req.session_id):
        return ChatResponse(
            session_id=req.session_id,
            reply="请先完成信息登记后再开始咨询。",
            profile_completion=0,
            missing_fields=[],
            phase="error",
        )

    reply = agent.chat(req.session_id, req.message)
    limiter.increment_session(req.session_id)

    storage.save_message(req.session_id, "user", req.message)
    storage.save_message(req.session_id, "assistant", reply)

    session = agent.get_or_create_session(req.session_id)
    if len(session.messages) % 4 == 0 or len(session.messages) <= 2:
        extracted = extractor.extract(session.messages)
        agent.update_profile_from_extraction(req.session_id, extracted)

    storage.update_session_meta(
        req.session_id,
        {"completion": session.profile.completion_ratio},
        session.phase,
    )

    return ChatResponse(
        session_id=req.session_id,
        reply=reply,
        profile_completion=session.profile.completion_ratio,
        missing_fields=session.profile.missing_fields,
        phase=session.phase,
    )


@app.get("/api/session/{session_id}/profile")
async def get_profile(session_id: str):
    session = agent.get_or_create_session(session_id)
    profile = session.profile
    return {
        "completion": profile.completion_ratio,
        "missing_fields": profile.missing_fields,
        "data": {
            "product": profile.product,
            "industry": profile.industry,
            "application_scenario": profile.application_scenario,
            "company_scale": profile.company_scale,
            "business_model": profile.business_model,
            "revenue_model": profile.revenue_model,
            "channel_type": profile.channel_type,
            "manufacturing_capability": profile.manufacturing_capability,
            "brand_capability": profile.brand_capability,
            "target_market": profile.target_market,
            "budget_range": profile.budget_range,
        },
    }


# ---------- Frontend ----------

@app.get("/", response_class=HTMLResponse)
async def index():
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>全球渠道局 — 展会智能顾问</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f7fa; height: 100vh; display: flex; flex-direction: column; }

        .header { background: #1a1a2e; color: white; padding: 16px 24px; display: flex; align-items: center; gap: 12px; }
        .header h1 { font-size: 18px; font-weight: 600; }
        .header .subtitle { font-size: 13px; color: #8892b0; }

        .progress-bar { background: #2d2d44; padding: 8px 24px; display: flex; align-items: center; gap: 12px; }
        .progress-bar .bar { flex: 1; height: 6px; background: #3d3d5c; border-radius: 3px; overflow: hidden; }
        .progress-bar .bar-fill { height: 100%; background: linear-gradient(90deg, #4facfe, #00f2fe); transition: width 0.3s; }
        .progress-bar .label { color: #8892b0; font-size: 12px; white-space: nowrap; }

        .chat-container { flex: 1; overflow-y: auto; padding: 24px; display: flex; flex-direction: column; gap: 16px; }
        .message { max-width: 80%; padding: 14px 18px; border-radius: 16px; line-height: 1.6; font-size: 15px; white-space: pre-wrap; }
        .message.user { align-self: flex-end; background: #4facfe; color: white; border-bottom-right-radius: 4px; }
        .message.assistant { align-self: flex-start; background: white; color: #1a1a2e; border-bottom-left-radius: 4px; box-shadow: 0 2px 8px rgba(0,0,0,0.06); }

        .input-area { padding: 16px 24px; background: white; border-top: 1px solid #e8ecf0; display: flex; gap: 12px; }
        .input-area input { flex: 1; padding: 12px 16px; border: 1px solid #e0e4e8; border-radius: 24px; font-size: 15px; outline: none; }
        .input-area input:focus { border-color: #4facfe; }
        .input-area button { padding: 12px 24px; background: #4facfe; color: white; border: none; border-radius: 24px; font-size: 15px; cursor: pointer; white-space: nowrap; }
        .input-area button:hover { background: #3d9be0; }
        .input-area button:disabled { background: #ccc; cursor: not-allowed; }
        .input-area button.download-btn { background: #28a745; }
        .input-area button.download-btn:hover { background: #218838; }
        .input-area button.download-btn:disabled { background: #ccc; }

        .typing { opacity: 0.6; font-style: italic; }

        /* Registration overlay */
        .reg-overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.5); display: flex; align-items: center; justify-content: center; z-index: 100; }
        .reg-card { background: white; border-radius: 16px; padding: 36px 32px; max-width: 420px; width: 90%; box-shadow: 0 8px 32px rgba(0,0,0,0.15); }
        .reg-card h2 { font-size: 20px; color: #1a1a2e; margin-bottom: 6px; }
        .reg-card .reg-subtitle { font-size: 14px; color: #666; margin-bottom: 24px; }
        .reg-card label { display: block; font-size: 14px; color: #333; margin-bottom: 4px; font-weight: 500; }
        .reg-card input { width: 100%; padding: 10px 14px; border: 1px solid #ddd; border-radius: 8px; font-size: 15px; margin-bottom: 16px; outline: none; }
        .reg-card input:focus { border-color: #4facfe; }
        .reg-card .required::after { content: ' *'; color: #e74c3c; }
        .reg-card button { width: 100%; padding: 12px; background: #4facfe; color: white; border: none; border-radius: 24px; font-size: 16px; cursor: pointer; font-weight: 600; }
        .reg-card button:hover { background: #3d9be0; }
        .reg-card button:disabled { background: #ccc; }
        .reg-card .privacy { font-size: 12px; color: #999; margin-top: 12px; text-align: center; }
        .reg-error { color: #e74c3c; font-size: 13px; margin-bottom: 12px; display: none; }
    </style>
</head>
<body>
    <!-- Registration overlay -->
    <div class="reg-overlay" id="regOverlay">
        <div class="reg-card">
            <h2>开始免费咨询</h2>
            <div class="reg-subtitle">留下您的信息，AI顾问将为您量身推荐最适合的海外展会</div>
            <div class="reg-error" id="regError"></div>
            <label class="required">姓名</label>
            <input type="text" id="regName" placeholder="您的姓名">
            <label class="required">公司名称</label>
            <input type="text" id="regCompany" placeholder="公司全称或简称">
            <label>手机号</label>
            <input type="tel" id="regPhone" placeholder="方便后续联系（选填）">
            <label>邮箱</label>
            <input type="email" id="regEmail" placeholder="接收报告（选填）">
            <button id="regBtn" onclick="submitRegistration()">开始咨询</button>
            <div class="privacy">您的信息仅用于展会咨询服务，不会用于其他目的</div>
        </div>
    </div>

    <div class="header">
        <div>
            <h1>全球渠道局 · 展会智能顾问</h1>
            <div class="subtitle">基于25年行业经验的AI参展决策助手</div>
        </div>
    </div>
    <div class="progress-bar">
        <span class="label">画像完成度</span>
        <div class="bar"><div class="bar-fill" id="progressFill" style="width: 0%"></div></div>
        <span class="label" id="progressLabel">0%</span>
    </div>
    <div class="chat-container" id="chatContainer">
        <div class="message assistant">你好！我是全球渠道局的展会智能顾问。我会根据你企业的实际情况，为你推荐最适合的海外展会，并评估参展可行性。

先聊聊你们的情况吧——你们的核心产品是什么？主要面向什么行业和应用场景？</div>
    </div>
    <div class="input-area">
        <input type="text" id="messageInput" placeholder="输入你的回答..." onkeydown="if(event.key==='Enter')sendMessage()">
        <button id="sendBtn" onclick="sendMessage()">发送</button>
        <button id="downloadBtn" class="download-btn" onclick="downloadReport()" disabled>下载报告</button>
    </div>

    <script>
        let sessionId = null;
        let lastReport = null;

        async function submitRegistration() {
            const name = document.getElementById('regName').value.trim();
            const company = document.getElementById('regCompany').value.trim();
            const phone = document.getElementById('regPhone').value.trim();
            const email = document.getElementById('regEmail').value.trim();
            const errEl = document.getElementById('regError');

            if (!name || !company) {
                errEl.textContent = '请填写姓名和公司名称';
                errEl.style.display = 'block';
                return;
            }

            document.getElementById('regBtn').disabled = true;
            try {
                const res = await fetch('/api/register', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ name, company, phone, email })
                });
                if (!res.ok) {
                    const err = await res.json();
                    throw new Error(err.detail || '注册失败');
                }
                const data = await res.json();
                sessionId = data.session_id;
                document.getElementById('regOverlay').style.display = 'none';
            } catch (e) {
                errEl.textContent = e.message;
                errEl.style.display = 'block';
                document.getElementById('regBtn').disabled = false;
            }
        }

        async function sendMessage() {
            if (!sessionId) return;
            const input = document.getElementById('messageInput');
            const msg = input.value.trim();
            if (!msg) return;

            appendMessage('user', msg);
            input.value = '';
            document.getElementById('sendBtn').disabled = true;

            const typingEl = appendMessage('assistant', '正在思考...');
            typingEl.classList.add('typing');

            try {
                const res = await fetch('/api/chat', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ session_id: sessionId, message: msg })
                });
                if (res.status === 429) {
                    const err = await res.json();
                    typingEl.textContent = err.detail;
                    typingEl.classList.remove('typing');
                    return;
                }
                const data = await res.json();
                typingEl.textContent = data.reply;
                typingEl.classList.remove('typing');
                updateProgress(data.profile_completion);

                if (data.phase === 'matching' || isReport(data.reply)) {
                    lastReport = data.reply;
                    document.getElementById('downloadBtn').disabled = false;
                }
            } catch (e) {
                typingEl.textContent = '抱歉，出现了网络错误，请重试。';
                typingEl.classList.remove('typing');
            }
            document.getElementById('sendBtn').disabled = false;
        }

        function isReport(text) {
            return text.length > 500 && (text.includes('匹配度') || text.includes('推荐展会') || text.includes('评分'));
        }

        function downloadReport() {
            if (!lastReport) return;
            const BOM = '\\uFEFF';
            const content = BOM + '全球渠道局 · 展会智能顾问 — 推荐报告\\n'
                + '生成时间：' + new Date().toLocaleString('zh-CN') + '\\n'
                + '═'.repeat(50) + '\\n\\n'
                + lastReport;
            const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            const ts = new Date().toISOString().slice(0, 10);
            a.download = '展会推荐报告_' + ts + '.txt';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }

        function appendMessage(role, text) {
            const container = document.getElementById('chatContainer');
            const el = document.createElement('div');
            el.className = `message ${role}`;
            el.textContent = text;
            container.appendChild(el);
            container.scrollTop = container.scrollHeight;
            return el;
        }

        function updateProgress(ratio) {
            const pct = Math.round(ratio * 100);
            document.getElementById('progressFill').style.width = pct + '%';
            document.getElementById('progressLabel').textContent = pct + '%';
        }
    </script>
</body>
</html>"""

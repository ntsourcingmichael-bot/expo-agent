# 展会智能顾问 — 项目交接文档

> 最后更新：2026-05-19
> 仓库：https://github.com/ntsourcingmichael-bot/expo-agent

---

## 一、已完成的模块

### 核心对话引擎 (`src/agent.py`)
- 多阶段对话流：profiling（画像收集）→ matching（展会匹配）→ 报告输出
- 9 维企业画像采集（产品、行业、应用场景、企业规模、商业模式、盈利模式、渠道类型、加工能力、品牌能力）
- 画像完成度实时计算，缺失字段追踪
- 报告阶段 max_tokens 提升至 12000，防止输出截断
- 截断保护：若仍超限，追加兜底提示而非输出乱码
- 使用 Claude Sonnet 4.6 + prompt caching（system prompt 设为 ephemeral）

### 画像提取器 (`src/profile_extractor.py`)
- 用 Claude Haiku 4.5 从对话中自动提取结构化画像 JSON
- 每 4 轮对话 或 前 2 轮对话触发提取
- 支持 markdown code block 格式兼容

### 知识库 (`knowledge_base/`)
- `exhibition_database.json`：展会结构化数据（目前含 CES、IFA 两个展会）
- `matching_rules.json`：5 条核心匹配规则 + 评分模型 + 5 个反模式警告 + 行业特定规则
- `industry_insights.json`：首次参展指南 + 分阶段策略
- `user_profile_schema.json`：画像采集维度定义

### 报告输出规范 (`src/knowledge.py`)
- 四章节结构化报告：推荐展会列表（含基本信息卡片）→ 参展策略 → 同类参展商社媒动态 → 行动项
- 纯文本格式输出（【】标题、·列表符号），避免 markdown 渲染问题
- 展会基本信息卡片包含官网链接、时间地点、规模数据等
- 社媒动态章节展示往届同类参展商的 LinkedIn/Twitter 帖子，辅助判断展会匹配度

### 客资收集 (`src/storage.py`)
- SQLite 持久化存储（leads、conversations、session_meta 三张表）
- 对话前强制注册：姓名（必填）、公司（必填）、手机、邮箱
- 对话历史完整记录，重启不丢失
- 线程安全（threading.Lock + WAL 模式）

### 防滥用 (`src/rate_limiter.py`)
- 单 IP 每分钟最多 10 次请求
- 单 session 最多 40 轮对话
- 超限返回 429 + 友好中文提示
- 内存自动清理（5 分钟间隔）

### 前端（内嵌在 `src/api.py`）
- 客资收集弹窗（注册后才能开始对话）
- 聊天界面 + 画像完成度进度条
- 报告检测 + 下载按钮（UTF-8 BOM 编码，解决 Windows 中文乱码）
- 429 限流错误友好展示

### 部署配置
- `Procfile`：uvicorn 2 workers，读取 $PORT 环境变量
- `runtime.txt`：Python 3.12
- `run.py`：本地开发入口，支持 PORT 环境变量
- `.gitignore`：排除 .env、__pycache__、SQLite 数据库

---

## 二、当前正在做什么

### Railway 部署（进行中）
- 代码已推送至 GitHub：https://github.com/ntsourcingmichael-bot/expo-agent
- Railway 账号已授权 GitHub
- **待完成**：在 Railway 控制台完成部署配置（添加 ANTHROPIC_API_KEY 环境变量、生成域名）

---

## 三、未解决的问题

### P0 — 必须修复

| 问题 | 说明 | 建议方案 |
|------|------|----------|
| Streamlit 版报告生成 BadRequestError | 用户另有一个 Streamlit Cloud 部署版（`/mount/src/my-first-repo/app.py`），生成报告时报 `anthropic.BadRequestError`，疑似对话历史过长撑爆上下文窗口 | 在调 API 前裁剪历史消息，只保留最近 6 轮 + profile 摘要；或降低 max_tokens |
| session 内存存储不支持多 worker | `ExhibitionAgent.sessions` 是进程内 dict，Procfile 配了 2 workers，不同 worker 之间 session 不共享 | 用 SQLite 或 Redis 替代内存 session；或暂时改为 1 worker |

### P1 — 应该修复

| 问题 | 说明 |
|------|------|
| 展会数据库太少 | 目前只有 CES 和 IFA 两个展会，无法覆盖大多数用户需求 |
| 社媒动态依赖模型训练数据 | 同类参展商社媒案例来自 Claude 训练数据，无法保证时效性和准确性 |
| 无监控告警 | 没有错误监控、API 调用量统计、成本追踪 |
| 无用户认证 | 客资收集只靠用户自填，无验证码/短信验证，可被刷 |

### P2 — 可以优化

| 问题 | 说明 |
|------|------|
| 前端体验粗糙 | 内嵌 HTML 单文件，无移动端适配，无加载动画 |
| 报告无法编辑 | 下载的是纯文本，无 PDF/Word 格式选项 |
| 无管理后台 | 无法在线查看客资和对话记录 |

---

## 四、下一步计划

### 阶段一：上线可用（本周）
1. 完成 Railway 部署，拿到公网域名
2. 修复多 worker session 不共享问题（改为 1 worker 或 session 存 SQLite）
3. 测试完整流程：注册 → 对话 → 报告生成 → 下载

### 阶段二：内容补全（1-2 周）
1. 补充展会数据库：MWC、Hannover Messe、GITEX、Computex、Intersolar、Canton Fair 等
2. 完善行业特定规则（医疗器械、新能源储能、机器人等）
3. 考虑接入实时数据源（展会官网爬虫 / LinkedIn API）获取社媒动态

### 阶段三：生产加固（2-4 周）
1. 添加验证码（腾讯云/极验）防刷
2. 接入错误监控（Sentry）
3. API 调用量 + token 用量统计面板
4. 设置 Anthropic API 月度预算上限
5. 管理后台：查看客资列表、对话记录、转化漏斗

### 阶段四：体验升级（1-2 月）
1. 前端重构：独立 React/Vue 项目，移动端适配
2. 报告导出 PDF/Word 格式
3. 微信小程序/公众号入口
4. 多语言支持（英文版面向海外客户）

---

## 文件结构

```
expo-agent/
├── run.py                  # 开发入口
├── Procfile                # Railway 部署配置
├── runtime.txt             # Python 版本
├── requirements.txt        # 依赖
├── .env.example            # 环境变量模板
├── .gitignore
├── knowledge_base/
│   ├── exhibition_database.json   # 展会数据库
│   ├── matching_rules.json        # 匹配规则 + 评分模型
│   ├── industry_insights.json     # 行业洞察
│   ├── user_profile_schema.json   # 画像维度定义
│   └── README.md
├── src/
│   ├── __init__.py
│   ├── api.py              # FastAPI 路由 + 内嵌前端
│   ├── agent.py            # 核心对话引擎
│   ├── knowledge.py        # 知识库加载 + system prompt 构建
│   ├── profile_extractor.py # 画像提取器（Haiku）
│   ├── storage.py          # SQLite 持久化（客资 + 对话）
│   └── rate_limiter.py     # IP 限流 + session 轮次限制
└── data/
    └── expo_agent.db       # SQLite 数据库（运行时生成，不入 git）
```

## 关键配置

| 配置项 | 当前值 | 位置 |
|--------|--------|------|
| 对话模型 | claude-sonnet-4-6 | `src/agent.py:81` |
| 提取模型 | claude-haiku-4-5-20251001 | `src/profile_extractor.py:39` |
| 报告 max_tokens | 12000 | `src/agent.py:82` |
| 对话 max_tokens | 4096 | `src/agent.py:82` |
| IP 限流 | 10次/分钟 | `src/rate_limiter.py:7` |
| Session 对话上限 | 40 轮 | `src/rate_limiter.py:8` |
| 必填画像维度 | 9 个 | `src/agent.py:29-31` |

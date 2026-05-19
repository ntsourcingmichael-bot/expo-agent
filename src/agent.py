"""Core exhibition agent — manages conversation state and Claude API calls."""

import os
from dataclasses import dataclass, field
from anthropic import Anthropic
from .knowledge import build_system_context


@dataclass
class UserProfile:
    """Tracks which profile dimensions have been collected."""
    product: str | None = None
    industry: str | None = None
    application_scenario: str | None = None
    company_scale: str | None = None
    business_model: str | None = None
    revenue_model: str | None = None
    channel_type: list[str] = field(default_factory=list)
    manufacturing_capability: dict = field(default_factory=dict)
    brand_capability: str | None = None
    # optional
    overseas_experience: str | None = None
    budget_range: str | None = None
    target_market: list[str] = field(default_factory=list)
    timeline: str | None = None

    @property
    def completion_ratio(self) -> float:
        required = ["product", "industry", "application_scenario", "company_scale",
                    "business_model", "revenue_model", "channel_type",
                    "manufacturing_capability", "brand_capability"]
        filled = sum(1 for f in required if getattr(self, f))
        return filled / len(required)

    @property
    def missing_fields(self) -> list[str]:
        required = {
            "product": "产品",
            "industry": "行业",
            "application_scenario": "应用场景",
            "company_scale": "企业规模",
            "business_model": "商业模式",
            "revenue_model": "盈利模式",
            "channel_type": "渠道类型",
            "manufacturing_capability": "加工能力",
            "brand_capability": "品牌能力",
        }
        return [label for key, label in required.items() if not getattr(self, key)]


@dataclass
class ConversationSession:
    """A single user conversation session."""
    session_id: str
    messages: list[dict] = field(default_factory=list)
    profile: UserProfile = field(default_factory=UserProfile)
    phase: str = "profiling"  # profiling -> matching -> advising


class ExhibitionAgent:
    """The main agent that orchestrates the exhibition consultation."""

    def __init__(self):
        self.client = Anthropic()
        self.system_prompt = build_system_context()
        self.sessions: dict[str, ConversationSession] = {}

    def get_or_create_session(self, session_id: str) -> ConversationSession:
        if session_id not in self.sessions:
            self.sessions[session_id] = ConversationSession(session_id=session_id)
        return self.sessions[session_id]

    def chat(self, session_id: str, user_message: str) -> str:
        session = self.get_or_create_session(session_id)
        session.messages.append({"role": "user", "content": user_message})

        phase_instruction = self._get_phase_instruction(session)
        is_report = session.phase == "matching"

        response = self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=12000 if is_report else 4096,
            system=[
                {"type": "text", "text": self.system_prompt, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": phase_instruction},
            ],
            messages=session.messages,
        )

        assistant_message = response.content[0].text

        if response.stop_reason == "max_tokens" and is_report:
            assistant_message += "\n\n[报告内容较长，如需完整版请联系全球渠道局获取详细评估服务]"

        session.messages.append({"role": "assistant", "content": assistant_message})

        return assistant_message

    def _get_phase_instruction(self, session: ConversationSession) -> str:
        profile = session.profile
        missing = profile.missing_fields

        if missing:
            return (
                f"[当前阶段：画像收集]\n"
                f"已收集 {profile.completion_ratio:.0%} 的必要信息。\n"
                f"尚未收集：{', '.join(missing)}\n"
                f"请在对话中自然地收集这些信息，每轮问2-3个问题，"
                f"穿插行业洞察让对话有价值感。不要像填表一样机械提问。"
            )
        else:
            session.phase = "matching"
            return (
                "[当前阶段：展会匹配与评估]\n"
                "用户画像已完整。请基于决策规则进行展会匹配，严格按照输出规范的四个章节生成完整报告。\n"
                "特别注意：\n"
                "1. 每个推荐展会必须包含展会基本信息卡片（官网链接、时间地点、规模数据等），信息来自展会数据库\n"
                "2. 必须列举该展会往届同类产品参展商的真实社媒动态（LinkedIn/Twitter），帮用户判断展会匹配度\n"
                "3. 报告使用纯文本格式，用【】做标题、用·做列表符号、用缩进做层级。"
                "不要使用markdown语法（不要用**、[]()、#等符号）。"
                "URL直接写出完整链接即可。\n"
                "4. 确保报告完整输出所有四个章节，不要中途省略"
            )

    def update_profile_from_extraction(self, session_id: str, extracted: dict):
        """Update user profile with extracted information."""
        session = self.get_or_create_session(session_id)
        profile = session.profile
        for key, value in extracted.items():
            if hasattr(profile, key) and value:
                setattr(profile, key, value)

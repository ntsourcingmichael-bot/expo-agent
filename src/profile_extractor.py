"""Extracts user profile fields from conversation using a lightweight LLM call."""

import json
from anthropic import Anthropic

EXTRACTION_PROMPT = """从以下对话中提取用户的企业画像信息。只提取明确提到的信息，不要推测。

输出JSON格式，只包含能确定的字段：
{
  "product": "核心产品",
  "industry": "行业(从以下选项中选：消费电子/智能家居/工业自动化/医疗器械/新能源储能/半导体芯片/AI软件/通信物联网/汽车出行/安防监控/机器人/其他)",
  "application_scenario": "应用场景",
  "company_scale": "企业规模(初创/成长期/成熟期/大型企业)",
  "business_model": "商业模式(自有品牌toC/自有品牌toB/ODM/OEM/方案商技术授权/平台SaaS)",
  "revenue_model": "盈利模式",
  "channel_type": ["渠道类型列表"],
  "manufacturing_capability": {"has_own_factory": true/false, "certifications": []},
  "brand_capability": "品牌阶段(无品牌/有品牌但海外无认知/海外有初步认知/已有海外渠道和客户/海外知名品牌)",
  "overseas_experience": "海外参展经验",
  "budget_range": "预算区间",
  "target_market": ["目标市场列表"],
  "timeline": "时间规划"
}

只输出JSON，无额外文字。未知字段设为null。"""


class ProfileExtractor:
    def __init__(self):
        self.client = Anthropic()

    def extract(self, messages: list[dict]) -> dict:
        conversation_text = "\n".join(
            f"{'用户' if m['role'] == 'user' else '顾问'}: {m['content']}"
            for m in messages
        )

        response = self.client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": f"{EXTRACTION_PROMPT}\n\n对话内容：\n{conversation_text}",
            }],
        )

        try:
            text = response.content[0].text
            # Handle potential markdown code blocks in response
            if text.startswith("```"):
                text = text.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(text)
        except (json.JSONDecodeError, IndexError):
            return {}

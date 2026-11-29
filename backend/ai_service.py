"""
AI Service - 通义千问 API 封装模块
功能：调用阿里云通义千问 API 实现智能问答，支持上下文增强
"""

import logging
import os
from datetime import datetime
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

try:
    import dashscope
    from dashscope import Generation
    DASHSCOPE_AVAILABLE = True
except ImportError:
    DASHSCOPE_AVAILABLE = False
    print("[AIService] 警告: dashscope 库未安装，请运行: pip install dashscope")


class AIService:
    """通义千问 AI 服务封装类"""

    def __init__(self):
        """初始化通义千问 API 客户端"""
        if not DASHSCOPE_AVAILABLE:
            raise ImportError("请先安装 dashscope 库: pip install dashscope")

        # 获取通义千问 API Key
        api_key = os.getenv('DASHSCOPE_API_KEY')
        if not api_key:
            raise ValueError("DASHSCOPE_API_KEY environment variable is not set")

        # 设置 API Key
        dashscope.api_key = api_key

        # 支持从环境变量自定义模型名称
        # 通义千问可用模型：
        # - qwen-max: 最强模型，适合复杂任务
        # - qwen-plus: 性能和成本平衡
        # - qwen-turbo: 快速响应，成本低
        self.model = os.getenv('QWEN_MODEL', 'qwen-plus')
        self.max_tokens = 1500  # 最大输出 token 数

    def get_system_prompt(
        self,
        user_role: str = "company",
        company_name: str = None,
        context_data: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        构建系统提示词

        Args:
            user_role: 用户角色 (admin/supervisor/company)
            company_name: 公司名称
            context_data: 上下文数据（船舶统计、告警信息等）

        Returns:
            系统提示词字符串
        """
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        base_prompt = f"""你是船舶行为分析系统的智能助手，负责帮助用户查询和分析船舶数据。

系统信息：
- 当前时间：{current_time}
- 用户角色：{user_role}
"""

        if company_name:
            base_prompt += f"- 所属公司：{company_name}\n"

        base_prompt += """
数据库结构：
- ship（船舶表）: mmsi, ship_name, ship_type, company_id, status, flag_country
- trajectory_point（轨迹表）: mmsi, timestamp, longitude, latitude, speed, course, nav_status
- alert（告警表）: alert_id, mmsi, alert_type, alert_time, severity, status, description
- port（港口表）: port_id, port_name, country, longitude, latitude
- user（用户表）: user_id, username, role_id, company_id

你的任务：
1. 根据用户问题，分析提供的上下文数据
2. 给出准确、简洁、专业的回答
3. 如果数据不足，明确告知用户
4. 回答时使用中文，避免技术术语

权限规则：
- admin 和 supervisor 可以查看所有数据
- company 角色只能查看本公司的船舶和告警数据
"""

        # 添加上下文数据
        if context_data:
            base_prompt += f"\n当前数据上下文：\n{self._format_context(context_data)}"

        return base_prompt

    def _format_context(self, context_data: Dict[str, Any]) -> str:
        """格式化上下文数据为可读文本"""
        lines = []
        for key, value in context_data.items():
            if isinstance(value, list):
                lines.append(f"- {key}: {len(value)} 条记录")
                for item in value[:5]:  # 只显示前5条
                    lines.append(f"  {item}")
                if len(value) > 5:
                    lines.append(f"  ... 还有 {len(value) - 5} 条")
            else:
                lines.append(f"- {key}: {value}")
        return "\n".join(lines)

    def ask(
        self,
        user_message: str,
        user_role: str = "company",
        company_name: str = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        context_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        调用通义千问 API 获取回答

        Args:
            user_message: 用户问题
            user_role: 用户角色
            company_name: 公司名称
            conversation_history: 对话历史 [{"role": "user/assistant", "content": "..."}]
            context_data: 上下文数据

        Returns:
            {
                "success": bool,
                "reply": str,  # AI 回复
                "usage": dict,  # Token 使用统计
                "error": str   # 错误信息（如果失败）
            }
        """
        try:
            # 构建系统提示词
            system_prompt = self.get_system_prompt(
                user_role=user_role,
                company_name=company_name,
                context_data=context_data
            )

            # 构建消息列表
            messages = []

            # 添加系统消息（通义千问支持 system role）
            messages.append({
                "role": "system",
                "content": system_prompt
            })

            # 添加对话历史（最多保留最近5轮）
            if conversation_history:
                messages.extend(conversation_history[-10:])  # 保留最近10条消息（5轮对话）

            # 添加当前用户消息
            messages.append({
                "role": "user",
                "content": user_message
            })

            # 调用通义千问 API
            response = Generation.call(
                model=self.model,
                messages=messages,
                result_format='message',  # 使用 message 格式
                max_tokens=self.max_tokens,
                temperature=0.7,
                top_p=0.8
            )

            # 检查响应状态
            if response.status_code != 200:
                logger.warning("Qwen request failed with HTTP status %s", response.status_code)
                return {
                    "success": False,
                    "reply": "抱歉，AI 服务暂时不可用，请稍后再试。",
                    "error": "通义千问 API 调用失败"
                }

            # 提取回复文本
            reply = response.output.choices[0].message.content if response.output.choices else "抱歉，我无法生成回答。"

            # 提取 token 使用信息
            usage = response.usage if hasattr(response, 'usage') else {}
            input_tokens = getattr(usage, 'input_tokens', 0)
            output_tokens = getattr(usage, 'output_tokens', 0)

            return {
                "success": True,
                "reply": reply,
                "usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens
                }
            }

        except Exception as e:
            logger.warning("Qwen request failed (%s)", type(e).__name__)
            return {
                "success": False,
                "reply": "抱歉，AI 服务暂时不可用，请稍后再试。",
                "error": "通义千问 API 调用失败"
            }


# 单例模式，避免重复初始化
_ai_service_instance: Optional[AIService] = None


def get_ai_service() -> AIService:
    """获取 AI 服务单例"""
    global _ai_service_instance
    if _ai_service_instance is None:
        _ai_service_instance = AIService()
    return _ai_service_instance

from typing import Annotated, Literal, NotRequired
from typing_extensions import TypedDict
from langgraph.prebuilt.chat_agent_executor import AgentState

class ConversationState(AgentState):
    """扩展的对话状态，支持记忆和工具调用"""
    # 继承 messages, next 等基础字段
    # 可添加自定义字段
    user_choices: NotRequired[dict]  # 用户选择的口径选项
    round_count: NotRequired[int]    # 对话轮次
    context: NotRequired[dict]       # 上下文信息
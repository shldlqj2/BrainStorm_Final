"""
LangGraph 공식 Supervisor 패턴을 위한 State 정의
"""

from typing import Annotated, Sequence, Optional
from langchain_core.messages import BaseMessage
from typing_extensions import TypedDict
import operator


class AgentState(TypedDict):
    """
    공식 Supervisor 패턴을 위한 State 구조
    - messages: 대화 메시지들
    - next: 다음에 실행할 worker
    - sender: 마지막으로 실행된 worker
    - user_id: 사용자 ID (MCP 분리용)
    """
    messages: Annotated[Sequence[BaseMessage], operator.add]
    next: str
    sender: str
    user_id: Optional[int]
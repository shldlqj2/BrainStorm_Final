"""
LangGraph 공식 Supervisor 패턴 워크플로우 모듈 패키지
"""

# 공식 Supervisor 패턴 모듈들
from .supervisor_state import AgentState
from .supervisor import supervisor_node, route_decision
from .workers import (
    ideagen_worker,
    ideaeval_worker, 
    ideafusion_worker,
    documentation_worker
)
from .official_supervisor import OfficialSupervisorWorkflow

__all__ = [
    "AgentState",
    "supervisor_node", 
    "route_decision",
    "ideagen_worker",
    "ideaeval_worker",
    "ideafusion_worker", 
    "documentation_worker",
    "OfficialSupervisorWorkflow"
]

# 이전 버전과의 호환성을 위한 임포트 (오류 처리)
try:
    # 이전 state 모듈이 존재하는 경우에만 임포트
    from .state import BrainstormingState, WorkflowStep, create_initial_state
    __all__.extend(["BrainstormingState", "WorkflowStep", "create_initial_state"])
except ImportError:
    # state.py가 없는 경우 무시
    pass

try:
    # brainstorming_graph 모듈이 존재하는 경우에만 임포트
    from .brainstorming_graph import BrainstormingGraph, create_brainstorming_graph
    __all__.extend(["BrainstormingGraph", "create_brainstorming_graph"])
except ImportError:
    # brainstorming_graph.py가 없는 경우 무시
    pass
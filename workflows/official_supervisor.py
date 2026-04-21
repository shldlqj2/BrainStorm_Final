"""
LangGraph 공식 Supervisor 패턴 구현
- Supervisor: 오직 라우팅만 담당
- Worker Nodes: 각 Agent가 독립적으로 작업 수행
- StateGraph: 공식 패턴에 따른 노드 구성
- 조건부 엣지: Supervisor 결정에 따른 라우팅
"""

import os
import sys
import logging
import asyncio
from typing import Optional

# 프로젝트 루트를 sys.path에 추가
if __name__ == "__main__":
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage, AIMessage

from workflows.supervisor_state import AgentState
from workflows.supervisor import supervisor_node, route_decision
from workflows.workers import (
    ideagen_worker,
    ideaeval_worker,
    ideafusion_worker,
    documentation_worker,
    interaction_worker
)

logger = logging.getLogger(__name__)


class OfficialSupervisorWorkflow:
    """
    LangGraph 공식 Supervisor 패턴을 완전히 구현한 워크플로우
    """
    
    def __init__(self, user_id: Optional[int] = None):
        """
        공식 Supervisor 패턴 워크플로우 초기화
        
        Args:
            user_id: 사용자 ID (MCP 통합용)
        """
        self.user_id = user_id
        
        # StateGraph 생성 (공식 패턴)
        workflow = StateGraph(AgentState)
        
        # 노드 추가
        workflow.add_node("supervisor", supervisor_node)
        workflow.add_node("ideagen", self._ideagen_wrapper)
        workflow.add_node("ideaeval", self._ideaeval_wrapper)
        workflow.add_node("ideafusion", self._ideafusion_wrapper)
        workflow.add_node("documentation", self._documentation_wrapper)
        workflow.add_node("interaction", self._interaction_wrapper)
        
        # 시작점 설정
        workflow.set_entry_point("supervisor")
        
        # 조건부 엣지 설정 (interaction 추가)
        workflow.add_conditional_edges(
            "supervisor",
            route_decision,
            {
                "ideagen": "ideagen",
                "ideaeval": "ideaeval",
                "ideafusion": "ideafusion",
                "documentation": "documentation",
                "interaction": "interaction"
            }
        )
        
        # 모든 Worker에서 interaction으로 가는 엣지 (결과 정리 및 다음 단계 제안)
        workflow.add_edge("ideagen", "interaction")
        workflow.add_edge("ideaeval", "interaction")
        workflow.add_edge("ideafusion", "interaction")
        workflow.add_edge("documentation", "interaction")
        
        # interaction에서 END로 (한 번의 완성된 응답)
        workflow.add_edge("interaction", END)
        
        # 메모리 저장소
        memory = MemorySaver()
        
        # 그래프 컴파일
        self.graph = workflow.compile(checkpointer=memory)
        
        logger.info("🎯 공식 Supervisor 패턴 워크플로우 초기화 완료")
    
    def _ideagen_wrapper(self, state: AgentState) -> dict:
        """IdeaGen Worker 래퍼"""
        # user_id가 state에 없으면 추가
        if "user_id" not in state or state["user_id"] is None:
            state = dict(state)
            state["user_id"] = self.user_id
        
        result = ideagen_worker(state)
        # next와 sender 키 보장
        if "next" not in result:
            result["next"] = ""
        if "sender" not in result:
            result["sender"] = "ideagen"
        return result
    
    def _ideaeval_wrapper(self, state: AgentState) -> dict:
        """IdeaEval Worker 래퍼"""
        # user_id가 state에 없으면 추가
        if "user_id" not in state or state["user_id"] is None:
            state = dict(state)
            state["user_id"] = self.user_id
            
        result = ideaeval_worker(state)
        if "next" not in result:
            result["next"] = ""
        if "sender" not in result:
            result["sender"] = "ideaeval"
        return result
    
    def _ideafusion_wrapper(self, state: AgentState) -> dict:
        """IdeaFusion Worker 래퍼"""
        # user_id가 state에 없으면 추가
        if "user_id" not in state or state["user_id"] is None:
            state = dict(state)
            state["user_id"] = self.user_id
            
        result = ideafusion_worker(state)
        if "next" not in result:
            result["next"] = ""
        if "sender" not in result:
            result["sender"] = "ideafusion"
        return result
    
    def _documentation_wrapper(self, state: AgentState) -> dict:
        """Documentation Worker 래퍼 (MCP 도구 포함)"""
        # user_id가 state에 없으면 추가
        if "user_id" not in state or state["user_id"] is None:
            state = dict(state)
            state["user_id"] = self.user_id
            
        result = documentation_worker(state)
        if "next" not in result:
            result["next"] = ""
        if "sender" not in result:
            result["sender"] = "documentation"
        return result
    
    def _interaction_wrapper(self, state: AgentState) -> dict:
        """Interaction Worker 래퍼"""
        # user_id가 state에 없으면 추가
        if "user_id" not in state or state["user_id"] is None:
            state = dict(state)
            state["user_id"] = self.user_id
            
        result = interaction_worker(state)
        if "next" not in result:
            result["next"] = ""
        if "sender" not in result:
            result["sender"] = "interaction"
        return result
    
    def set_user_context(self, user_id: int):
        """
        사용자 컨텍스트 설정
        
        Args:
            user_id: 사용자 ID
        """
        self.user_id = user_id
        logger.info(f"🔧 사용자 컨텍스트 설정: {user_id}")
    
    async def invoke(self, message: str, thread_id: str, user_id: Optional[int] = None) -> str:
        """
        워크플로우 실행
        
        Args:
            message: 사용자 입력 메시지
            thread_id: 대화 스레드 ID
            user_id: 사용자 ID (MCP 통합용)
            
        Returns:
            str: 최종 응답 메시지
        """
        # 사용자 컨텍스트 업데이트
        if user_id:
            self.set_user_context(user_id)
        
        logger.info(f"🚀 워크플로우 시작 - 메시지: {message[:50]}...")
        
        try:
            # 초기 상태 설정 (user_id 포함)
            initial_state = {
                "messages": [HumanMessage(content=message)],
                "next": "",
                "sender": "",
                "user_id": user_id or self.user_id
            }
            
            # 워크플로우 실행
            final_state = None
            async for event in self.graph.astream(
                initial_state,
                config={"configurable": {"thread_id": thread_id}}
            ):
                logger.debug(f"📊 워크플로우 이벤트: {list(event.keys())}")
                final_state = event
            
            # 최종 응답 추출
            if final_state:
                # 마지막 AI 메시지 찾기
                for node_name, node_state in final_state.items():
                    if "messages" in node_state:
                        messages = node_state["messages"]
                        for message_obj in reversed(messages):
                            if isinstance(message_obj, AIMessage):
                                logger.info("✅ 워크플로우 완료")
                                return message_obj.content
            
            logger.warning("⚠️ 적절한 응답을 찾을 수 없음")
            return "죄송합니다. 요청을 처리하는 중 문제가 발생했습니다."
            
        except Exception as e:
            logger.error(f"❌ 워크플로우 실행 오류: {e}", exc_info=True)
            return f"오류가 발생했습니다: {str(e)}"
    
    def invoke_sync(self, message: str, thread_id: str, user_id: Optional[int] = None) -> str:
        """
        동기적 워크플로우 실행
        
        Args:
            message: 사용자 입력 메시지
            thread_id: 대화 스레드 ID
            user_id: 사용자 ID
            
        Returns:
            str: 최종 응답 메시지
        """
        return asyncio.run(self.invoke(message, thread_id, user_id))


async def main():
    """
    테스트를 위한 메인 함수
    """
    print("🎯 공식 Supervisor 패턴 테스트 시작")
    
    # 워크플로우 초기화
    workflow = OfficialSupervisorWorkflow()
    
    # 테스트 케이스들 (interaction 포함)
    test_cases = [
        "안녕하세요!",  # interaction 테스트
        "콜라에 대한 새로운 아이디어 5개를 생성해줘",  # ideagen
        "지금까지 나온 아이디어들을 평가해줘",  # ideaeval
        "기존 아이디어들을 융합해서 새로운 아이디어 만들어줘",  # ideafusion
        "브레인스토밍 결과를 정리해줘",  # documentation
        "이제 뭘 할까요?"  # interaction 테스트
    ]
    
    import uuid
    thread_id = str(uuid.uuid4())
    
    for i, message in enumerate(test_cases, 1):
        print(f"\n=== 테스트 {i}: {message} ===")
        
        try:
            response = await workflow.invoke(message, thread_id)
            print(f"응답: {response}")
        except Exception as e:
            print(f"오류: {e}")


if __name__ == "__main__":
    # Windows 환경 대응
    if sys.platform == 'win32' and sys.version_info >= (3, 8):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
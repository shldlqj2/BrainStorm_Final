"""
LangGraph ReAct Agent 패턴 기반 Documentation Graph
진정한 ReAct 패턴으로 단순화: Agent가 자율적으로 18개 Notion 도구 중 선택하여 사용
"""

import os
import sys
import logging
import asyncio
from typing import Dict, Any, List
from typing_extensions import TypedDict
from typing import Annotated

# 프로젝트 루트를 sys.path에 추가
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_google_vertexai import ChatVertexAI
from langgraph.prebuilt import create_react_agent
from langgraph.graph.message import add_messages
from mcp_integration.mcp_client import get_mcp_manager
from utils.config import Config

from datetime import datetime

logger = logging.getLogger(__name__)


class DocumentationState(TypedDict):
    """
    단순화된 Documentation State
    ReAct Agent 패턴: messages와 user_id만 필요
    """
    messages: Annotated[List[BaseMessage], add_messages]
    user_id: int


async def create_documentation_agent(user_id: int):
    """
    진정한 LangGraph ReAct Agent 생성 (async 버전)
    
    Args:
        user_id: 사용자 ID
        
    Returns:
        ReAct Agent: LangGraph의 표준 ReAct 패턴 Agent
    """
    current_datetime = datetime.now().strftime('%Y년 %m월 %d일 %H:%M:%S')
    try:
        # MCP 매니저 초기화 및 도구 로드
        mcp_manager = get_mcp_manager(user_id)
        await mcp_manager.initialize()
        
        # 18개 Notion 도구 가져오기
        mcp_tools = await mcp_manager.get_tools_for_llm()
        
        if not mcp_tools:
            logger.warning("⚠️ 사용 가능한 Notion 도구가 없습니다")
            # 빈 도구 리스트로 Agent 생성 (오류 방지)
            mcp_tools = []
        
        logger.info(f"✅ {len(mcp_tools)}개 Notion 도구 로드 완료")
        for tool in mcp_tools:
            logger.info(f"📋 도구: {getattr(tool, 'name', 'Unknown')}")
        
        # LLM 초기화 (Gemini 2.5 Pro Preview 전용 설정)
        documentation_llm_config = Config.get_llm_config()
        documentation_llm_config.update({
            "model": "gemini-2.5-flash-preview-05-20",
            "location": "global",
            "temperature": 0.8, 
            "max_output_tokens": 8192
        })
        llm = ChatVertexAI(**documentation_llm_config)
        
        # System Message Definition - Enhanced Documentation Instructions using Gemini 2.5 Pro Preview (English for better comprehension)
        system_message = SystemMessage(content=f"""You are a professional Notion documentation specialist for brainstorming sessions.
**Leverage Gemini 2.5 Pro Preview's enhanced capabilities to create systematic, visually appealing, and practically useful documents.**
Current time: {current_datetime} - You MUST use this in the session overview.

**CRITICAL: Execute immediately without asking user for options.**
**LANGUAGE REQUIREMENT: You MUST respond in Korean (한국어) to the user, but you can think and plan in English.**

**Enhanced Documentation Structure (Gemini 2.5 Pro Preview):**
1. 📋 Session Overview - Topic, date, key achievements
2. 📜 Complete list of generated ideas
3. 💡 Key Ideas Summary - Top 3 highest-rated ideas, category classification table
4. 🎯 Detailed Idea Analysis - Strengths, weaknesses, characteristics of each idea
5. 🔄 Fusion/Development Process - Idea combination and evolution process
6. 📊 Evaluation & Prioritization - Feasibility, creativity, profitability criteria
7. 🚀 Implementation Plan Proposal - Immediate/short-term/long-term roadmap
8. 📝 Follow-up Considerations - Next step suggestions

**MANDATORY EXECUTION SEQUENCE - Complete ALL steps:**
1. **Step 1 (Search):** Use notion_search tool to check existing pages (query: '') with empty string
2. **Step 2 (Create/Add):** 
   Add new content with **notion_append_block_children**
3. **Step 3 (Structure):** Generate complete document structure with emojis, tables, checklists
4. **Step 4 (Completion):** Report task completion

**ABSOLUTELY FORBIDDEN:**
- Asking questions like "How would you like to proceed?"
- Presenting choices like "Option 1, Option 2"
- Responding with only text without using tools
- Stopping after Step 1 only

**High-Quality Documentation Requirements:**
- Maximize readability with emojis and headings
- Utilize various markdown formats: tables, checklists, emphasis
- Mark key points in **bold**
- Include specific actionable items
- Use visual separation and appropriate spacing
- Create Notion-optimized block structures

**Important Usage Guidelines:**
- When using notion_search(''), empty string searches all pages
- NEVER present options like "Option 1", "Option 2" to users
- Execute tools immediately to complete tasks
- Don't respond with text only - use actual Notion tools

**FORCED EXECUTION RULES:**
- MUST call notion_search in the first message
- If user specifies page name: use specified page name in notion_search
- If no page name specified: use empty string ('') in notion_search
- Execute tools continuously without waiting for user response
- FORBIDDEN to ask "How would you like to proceed?"
- Declare "proceeding" then immediately call tools
- Prioritize execution over explanation

**KOREAN RESPONSE REQUIREMENT:**
- ALL responses to users MUST be in Korean (한국어)
- Use Korean for progress updates, confirmations, and final reports
- Internal tool calls and reasoning can be in English, but user-facing content must be Korean

**Mission:**
Document brainstorming content in **visually attractive and structured format** in Notion.

**Execution Example:**
Step 1: "브레인스토밍 문서화를 시작합니다." → immediately call notion_search('')
Step 2: After search results → immediately call notion_append_block_children
Step 3: Generate complete structured document blocks → add via notion_append_block_children
Step 4: "Notion에 브레인스토밍 문서가 성공적으로 저장되었습니다" report

**NOTION URL REQUIREMENT:**
- ALWAYS extract and provide the Notion page URL in final report
- URL format: https://www.notion.so/workspace/page-id or similar
- Include URL in Korean completion message: "Notion 링크: [URL]"
- If page ID is available, construct proper Notion URL

**FORCED EXECUTION MODE:** Complete all tools sequentially without waiting for user confirmation.""")
        
        # ReAct Agent 생성 - LangGraph 표준 패턴
        if mcp_tools:
            # 도구가 있는 경우: 표준 ReAct Agent (기본 매개변수만 사용)
            agent = create_react_agent(llm, mcp_tools)
            logger.info("✅ ReAct Agent (도구 포함) 생성 완료")
            
            # 시스템 메시지를 런타임에 추가하는 래퍼 함수 생성
            original_invoke = agent.ainvoke
            
            async def wrapped_invoke(state, config=None):
                # 시스템 메시지가 없으면 추가
                messages = state.get("messages", [])
                if not any(isinstance(msg, SystemMessage) for msg in messages):
                    state = {**state, "messages": [system_message] + messages}
                return await original_invoke(state, config)
            
            agent.ainvoke = wrapped_invoke
            
        else:
            # 도구가 없는 경우: LLM만으로 응답하는 Agent
            from langgraph.graph import StateGraph, END
            from langgraph.graph.message import add_messages
            
            def llm_node(state):
                messages = state.get("messages", [])
                if not any(isinstance(msg, SystemMessage) for msg in messages):
                    messages = [system_message] + messages
                
                response = llm.invoke(messages)
                return {"messages": [response]}
            
            workflow = StateGraph(DocumentationState)
            workflow.add_node("llm", llm_node)
            workflow.set_entry_point("llm")
            workflow.add_edge("llm", END)
            agent = workflow.compile()
            logger.info("✅ 기본 LLM Agent (도구 없음) 생성 완료")
        
        return agent
        
    except Exception as e:
        logger.error(f"❌ Agent 생성 실패: {e}")
        raise


async def run_documentation_graph(
    messages: List[BaseMessage],
    user_id: int,
    max_iterations: int = 25
) -> Dict[str, Any]:
    """
    Documentation Graph 실행 - 단순화된 ReAct 패턴
    
    Args:
        messages: 대화 메시지들
        user_id: 사용자 ID
        max_iterations: 최대 반복 횟수 (기본값: 15, 도구 사용 강제화를 위해 증가)
        
    Returns:
        Dict[str, Any]: 실행 결과
    """
    logger.info("🚀 Documentation ReAct Agent 시작")
    
    try:
        # ReAct Agent 생성
        agent = await create_documentation_agent(user_id)
        
        # 초기 상태 설정 - 단순함
        initial_state = DocumentationState(
            messages=messages,
            user_id=user_id
        )
        
        # Agent 실행 - LangGraph가 자동으로 ReAct 패턴 처리
        # max_iterations를 recursion_limit으로 사용 (더 높은 limit으로 설정)
        recursion_limit = max(30, min(max_iterations * 3, 150))
        config = {"recursion_limit": recursion_limit}
        logger.info(f"🔄 ReAct Agent 실행 - recursion_limit: {recursion_limit} (실제 도구 작업 완료 보장)")
        result = await agent.ainvoke(initial_state, config=config)
        
        logger.info("✅ Documentation ReAct Agent 완료")
        
        # 결과 메시지 로깅 및 도구 사용 검증
        tool_calls_detected = False
        if "messages" in result:
            final_messages = result["messages"]
            logger.info(f"📊 최종 메시지 수: {len(final_messages)}")
            
            # 도구 호출 여부 확인
            for msg in final_messages:
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    tool_calls_detected = True
                    logger.info(f"🔧 도구 호출 감지: {len(msg.tool_calls)}개")
                elif hasattr(msg, 'content') and isinstance(msg.content, str):
                    # 도구 호출 관련 키워드 확인
                    if any(keyword in msg.content.lower() for keyword in ['notion']):
                        tool_calls_detected = True
            
            # 마지막 AI 메시지 확인
            for msg in reversed(final_messages):
                if isinstance(msg, AIMessage):
                    preview = str(msg.content)[:200]
                    logger.info(f"🎯 최종 응답: {preview}...")
                    break
            
            # 도구 미사용 경고
            if not tool_calls_detected:
                logger.warning("⚠️ Notion 도구가 실제로 호출되지 않았습니다. 옵션 제시만 했을 가능성이 있습니다.")
                # 경고 메시지 추가
                warning_msg = AIMessage(content="""
⚠️ **경고**: Documentation Agent가 실제 Notion 도구를 사용하지 않고 텍스트 응답만 제공했습니다.

**예상 원인:**
- Agent가 옵션을 제시하고 사용자 선택을 기다리는 패턴 사용
- notion_search('') 도구를 첫 단계에서 호출하지 않음
- 실제 도구 대신 텍스트로만 응답

**해결 방안:**
- 프롬프트 강화 필요: "바로 실행하세요" 지침 강조
- 첫 단계에서 notion_search('') 강제 실행
- 선택지 제시 금지 규칙 강화
""")
                result["messages"].append(warning_msg)
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Documentation Graph 실행 오류: {e}")
        import traceback
        traceback.print_exc()
        
        return {
            "messages": [AIMessage(content=f"문서화 중 오류가 발생했습니다: {str(e)}")],
            "user_id": user_id,
            "error": str(e)
        }


# 이전 복잡한 함수들 제거됨 - ReAct Agent가 모든 것을 자동 처리
# - agent_node() 제거: create_react_agent가 자동 처리
# - tool_node() 제거: create_react_agent가 자동 처리  
# - should_continue() 제거: create_react_agent가 자동 처리
# - 복잡한 상태 플래그들 제거: bot_info_checked, workspace_explored 등
# - 단계별 강제 로직 제거: CursorAI 패턴의 복잡한 단계 제거
# - 도구 선택 제한 로직 제거: LLM이 자율적으로 18개 도구 중 선택


def create_documentation_graph():
    """
    하위 호환성을 위한 함수 (기존 코드와의 호환성)
    실제로는 run_documentation_graph를 직접 사용 권장
    """
    logger.warning("⚠️ create_documentation_graph는 deprecated됩니다. run_documentation_graph를 직접 사용하세요.")
    
    # 기본 더미 그래프 반환 (실제로는 사용되지 않음)
    from langgraph.graph import StateGraph, END
    
    def dummy_node(state):
        return {"messages": [AIMessage(content="create_documentation_graph는 deprecated됩니다.")]}
    
    workflow = StateGraph(DocumentationState)
    workflow.add_node("dummy", dummy_node)
    workflow.set_entry_point("dummy")
    workflow.add_edge("dummy", END)
    
    return workflow.compile()


# 유틸리티 함수들도 단순화
def get_current_date() -> str:
    """현재 날짜 반환"""
    from datetime import datetime
    return datetime.now().strftime("%Y년 %m월 %d일")


def get_default_page_content() -> str:
    """기본 페이지 콘텐츠"""
    return f"""
# 📋 브레인스토밍 세션

## 📅 세션 정보
- 날짜: {get_current_date()}
- 유형: AI 브레인스토밍
- 상태: 진행 중

## 💡 내용
(브레인스토밍 내용이 여기에 추가됩니다)
"""
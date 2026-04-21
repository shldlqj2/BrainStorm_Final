"""
LangGraph 공식 Supervisor 패턴을 위한 Supervisor 노드
오직 라우팅만 담당합니다.
"""

import os
import sys
import logging
from typing import Dict, Any, Literal

# 프로젝트 루트를 sys.path에 추가
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from langchain_core.messages import HumanMessage, AIMessage
from langchain_google_vertexai import ChatVertexAI
from workflows.supervisor_state import AgentState
from utils.config import Config

logger = logging.getLogger(__name__)


def supervisor_node(state: AgentState) -> Dict[str, Any]:
    """
    Supervisor 노드 - 라우팅 + 융합 대상 사전 분석
    어떤 Worker를 실행할지 결정하고, 융합 요청 시 구체적인 아이디어를 미리 파악합니다.
    """
    logger.info("🎯 Supervisor 노드 시작")
    
    try:
        # 마지막 사용자 메시지 추출
        last_human_message = None
        for message in reversed(state["messages"]):
            if isinstance(message, HumanMessage):
                last_human_message = message.content
                break
        
        if not last_human_message:
            return {
                "next": "FINISH",
                "sender": "supervisor"
            }
        
        # 융합 요청 시 사전 분석
        fusion_context = ""
        if any(keyword in last_human_message.lower() for keyword in [
            "융합", "결합", "섞어", "조합", "혼합", "합쳐"
        ]):
            # 전체 대화에서 아이디어 추출 및 번호 매칭
            fusion_context = _analyze_fusion_request(state, last_human_message)
            logger.info(f"🔍 융합 컨텍스트 생성: {fusion_context[:100]}...")
        
        # LLM 초기화 (도구 바인딩 없음 - 오직 라우팅만)
        llm = ChatVertexAI(**Config.get_llm_config())
        
        # 라우팅 결정을 위한 프롬프트
        routing_prompt = f"""당신은 브레인스토밍 세션의 진행자입니다.
사용자의 요청을 분석하여 적절한 작업자(Worker)를 선택해주세요.

사용자 요청: "{last_human_message}"

사용 가능한 작업자들:
1. ideagen - 아이디어 생성 담당
   - 키워드: "아이디어 생성", "아이디어", "추천", "제안", "만들어줘", "생각해줘", "새로운", "다양한", "여러", "개", "목록"
   - 예시: "콜라 아이디어 10개 생성해줘", "새로운 아이디어 제안해줘"

2. ideaeval - 아이디어 평가 담당
   - 키워드: "평가", "분석", "검토", "어떤 아이디어가 좋은지", "점수", "순위", "비교"
   - 예시: "아이디어들을 평가해줘", "어떤 아이디어가 가장 좋은지 분석해줘"

3. ideafusion - 아이디어 융합 담당
   - 키워드: "융합", "결합", "섞어서", "조합", "혼합", "새로운 관점", "합치기"
   - 예시: "아이디어들을 융합해줘", "기존 아이디어들을 결합해서 새로운 아이디어 만들어줘"

4. documentation - 문서화 담당
   - 키워드: "정리", "문서화", "저장", "요약", "노션", "구글독스", "내보내기", "기록"
   - 예시: "브레인스토밍 결과 정리해줘", "노션으로 내보내줘"

5. interaction - 브레인스토밍 진행자 (기본값)
   - 키워드: "안녕", "도움", "뭘", "어떻게", "방법", 일반적인 대화, 인사
   - 예시: "안녕하세요", "뭘 할까요?", "도움말", 기타 일반적인 질문

분석 결과:
- 요청 내용 분석: [요청의 핵심 내용]
- 감지된 키워드: [관련 키워드들]
- 선택된 작업자: [ideagen/ideaeval/ideafusion/documentation/interaction]

오직 다음 중 하나만 응답하세요: ideagen, ideaeval, ideafusion, documentation, interaction"""

        # LLM 호출
        response = llm.invoke([HumanMessage(content=routing_prompt)])
        response_content = response.content.strip().lower()
        
        # 응답에서 작업자 추출
        next_worker = "interaction"  # 기본값을 interaction으로 변경
        
        if "ideagen" in response_content:
            next_worker = "ideagen"
        elif "ideaeval" in response_content:
            next_worker = "ideaeval"
        elif "ideafusion" in response_content:
            next_worker = "ideafusion"
        elif "documentation" in response_content:
            next_worker = "documentation"
        elif "interaction" in response_content:
            next_worker = "interaction"
        else:
            # 키워드 기반 폴백 로직
            message_lower = last_human_message.lower()
            
            # 아이디어 생성 키워드 (명확한 생성 요청)
            if any(keyword in message_lower for keyword in [
                "아이디어 생성", "아이디어 만들어", "추천해", "제안해", "생각해줘",
                "새로운 아이디어", "다양한 아이디어"
            ]) and any(num in message_lower for num in ["개", "10", "5", "3", "여러"]):
                next_worker = "ideagen"
            
            # 평가 키워드 (명확한 평가 요청)
            elif any(keyword in message_lower for keyword in [
                "평가해", "분석해", "검토해", "좋은지", "어떤 아이디어", "점수", "순위"
            ]):
                next_worker = "ideaeval"
            
            # 융합 키워드 (명확한 융합 요청)
            elif any(keyword in message_lower for keyword in [
                "융합해", "결합해", "섞어", "조합해", "혼합해", "합쳐"
            ]):
                next_worker = "ideafusion"
            
            # 문서화 키워드 (명확한 저장/정리 요청)
            elif any(keyword in message_lower for keyword in [
                "정리해", "문서화해", "저장해", "요약해", "노션", "구글독스", "내보내", "기록해"
            ]):
                next_worker = "documentation"
            
            # 나머지는 모두 interaction으로 (인사, 질문, 기타 등등)
            else:
                next_worker = "interaction"
        
        logger.info(f"🎯 Supervisor 라우팅 결정: {next_worker}")
        
        # 융합 요청 시 분석된 컨텍스트도 함께 전달
        result = {
            "next": next_worker,
            "sender": "supervisor"
        }
        
        if fusion_context and next_worker == "ideafusion":
            result["fusion_context"] = fusion_context
            logger.info("📋 융합 컨텍스트를 IdeaFusion Worker에 전달")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Supervisor 노드 오류: {e}")
        return {
            "next": "interaction",
            "sender": "supervisor"
        }


def _analyze_fusion_request(state: AgentState, user_request: str) -> str:
    """
    융합 요청 분석 - 사용자 요청과 전체 아이디어 리스트를 LLM에게 전달
    복잡한 파싱 로직 제거하고 LLM이 자연어로 이해하도록 단순화
    """
    try:
        # 가장 최근의 아이디어 리스트를 찾기 위해 메시지를 역순으로 검색
        numbered_ideas = {}
        
        # 역순으로 메시지를 검색하여 가장 최근의 번호가 매겨진 아이디어 세트 찾기
        for message in reversed(state["messages"]):
            if isinstance(message, AIMessage):
                content = message.content
                
                # interaction agent의 선택지는 제외
                is_interaction_choices = any(pattern in content.lower() for pattern in [
                    "더 깊이 파고들기", "아이디어 믹스 매치", "최고를 뽑아라", 
                    "새로운 시각", "체계적 정리", "어떤 게 제일 끌리나요",
                    "자, 이제", "어떤 방향", "다음 스텝", "융합 결과", "융합 아이디어"
                ])
                
                if not is_interaction_choices:
                    # 번호가 매겨진 아이디어 추출 (기존 로직 유지)
                    import re
                    patterns = [
                        r'(\d+)\.\s*([^:\n]+?):\s*([^\n]+)',  # "1. 제목: 설명"
                        r'(\d+)\.\s*\*\*([^*]+)\*\*\s*[-:]?\s*([^\n]+)',  # "1. **제목** - 설명"
                        r'(\d+)\.\s*([^-\n]+?)\s*[-:]\s*([^\n]+)',  # "1. 제목 - 설명"
                    ]
                    
                    temp_ideas = {}
                    for pattern in patterns:
                        matches = re.findall(pattern, content)
                        for match in matches:
                            if len(match) == 3:
                                number, title, description = match
                                title = title.strip()
                                description = description.strip()
                                
                                # interaction 선택지가 아닌지 재확인
                                if not any(exclude in title.lower() for exclude in [
                                    "파고들기", "믹스", "뽑아라", "시각", "정리", "깊이", "융합", "확장"
                                ]):
                                    temp_ideas[number.strip()] = {
                                        "title": title,
                                        "description": description
                                    }
                    
                    # 가장 최근의 아이디어 세트를 찾으면 중단
                    if temp_ideas and len(temp_ideas) >= 3:  # 최소 3개 이상의 아이디어가 있으면
                        numbered_ideas = temp_ideas
                        logger.info(f"📋 최근 아이디어 세트 발견: {len(numbered_ideas)}개")
                        break
        
        # 현재 사용자 요청만 추출
        actual_request = user_request
        if "현재 사용자 요청:" in user_request:
            parts = user_request.split("현재 사용자 요청:")
            if len(parts) > 1:
                actual_request = parts[-1].strip()
                logger.info(f"🎯 현재 요청 부분만 추출: '{actual_request}'")
        
        # 🚀 새로운 방식: LLM이 직접 이해하도록 전체 컨텍스트 제공
        all_ideas = [f"   {num}번: **{info['title']}** - {info['description']}" 
                    for num, info in numbered_ideas.items()]
        
        fusion_context = f"""사용자 융합 요청: {actual_request}

사용 가능한 전체 아이디어 리스트:
{chr(10).join(all_ideas) if all_ideas else "번호가 매겨진 아이디어를 찾을 수 없습니다."}

🎯 지시사항: 
- 사용자 요청을 자연어로 이해하여 적절한 아이디어들을 선택하고 융합하세요
- "1 20 25", "18 20번", "첫번째와 마지막", "콜라향수랑 콜라젤리" 등 모든 패턴 지원
- 번호 추출이나 파싱은 LLM이 직접 수행하세요"""
        
        logger.info(f"📋 LLM 자연어 이해 방식으로 융합 컨텍스트 생성 완료")
        return fusion_context
        
    except Exception as e:
        logger.error(f"❌ 융합 분석 오류: {e}")
        return f"융합 분석 중 오류 발생. 사용자 요청: {user_request}"


def route_decision(state: AgentState) -> Literal["ideagen", "ideaeval", "ideafusion", "documentation", "interaction"]:
    """
    조건부 엣지를 위한 라우팅 함수
    """
    next_action = state.get("next", "interaction")
    logger.info(f"🔀 라우팅: {next_action}")
    return next_action
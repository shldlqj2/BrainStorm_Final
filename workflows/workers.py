"""
LangGraph 공식 Supervisor 패턴을 위한 Worker 함수들
각 Worker는 독립적으로 작업을 수행하는 함수입니다.
"""

import os
import sys
import logging
import asyncio
from datetime import datetime
from typing import Dict, Any

# 프로젝트 루트를 sys.path에 추가
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from langchain_core.messages import AIMessage, HumanMessage
from langchain_google_vertexai import ChatVertexAI
from workflows.supervisor_state import AgentState
from mcp_integration.mcp_client import get_mcp_manager
from utils.config import Config

logger = logging.getLogger(__name__)


def optimize_context_for_llm(full_context: str, max_length: int = 2000) -> str:
    """
    LLM을 위한 컨텍스트 최적화 함수
    """
    if len(full_context) <= max_length:
        return full_context
    
    # 중요한 부분 추출
    lines = full_context.split('\n')
    important_lines = []
    
    # 융합 아이디어나 핵심 내용 우선 추출
    for line in lines:
        if any(keyword in line.lower() for keyword in [
            "융합", "아이디어:", "개인 맞춤형", "콜라", "새로운", "혁신", "기능"
        ]):
            important_lines.append(line)
    
    # 최근 대화 부분도 포함
    recent_lines = lines[-20:] if len(lines) > 20 else lines
    important_lines.extend([line for line in recent_lines if line not in important_lines])
    
    # 길이 제한 내에서 최적화된 컨텍스트 구성
    optimized_context = '\n'.join(important_lines)
    
    if len(optimized_context) > max_length:
        # 해시 기반 압축 요약
        import hashlib
        context_hash = hashlib.md5(optimized_context.encode()).hexdigest()[:8]
        
        # 핵심 내용만 추출
        key_parts = []
        for line in important_lines:
            if len(line.strip()) > 10 and any(keyword in line.lower() for keyword in [
                "융합", "아이디어", "맞춤", "콜라", "리필"
            ]):
                key_parts.append(line.strip()[:200])
        
        optimized_context = f"[압축된 컨텍스트 {context_hash}]\n" + '\n'.join(key_parts[:10])
    
    return optimized_context


def ideagen_worker(state: AgentState) -> Dict[str, Any]:
    """
    아이디어 생성 Worker
    독립적으로 아이디어를 생성하는 작업을 수행합니다.
    """
    user_id = state.get("user_id")
    logger.info(f"🚀 IdeaGen Worker 시작 - User: {user_id}")
    
    try:
        # 마지막 사용자 메시지 추출
        last_human_message = None
        for message in reversed(state["messages"]):
            if isinstance(message, HumanMessage):
                last_human_message = message.content
                break
        
        if not last_human_message:
            return {
                "messages": [AIMessage(content="죄송합니다. 아이디어 생성을 위한 주제나 요청을 찾을 수 없습니다.")],
                "sender": "ideagen"
            }
        
        # 🔥 핵심 개선: 융합 기반 확장 요청인지 확인
        is_expansion_request = any(keyword in last_human_message.lower() for keyword in [
            "융합", "기반", "확장", "더 많은", "추가", "발전"
        ])
        
        # 전체 대화 컨텍스트 구성 (융합 기반 확장 시)
        full_context = ""
        if is_expansion_request:
            for message in state["messages"]:
                if isinstance(message, HumanMessage):
                    full_context += f"사용자: {message.content}\n\n"
                elif isinstance(message, AIMessage):
                    content = message.content
                    full_context += f"AI: {content}\n\n"
        
        # 기존 아이디어 번호 분석하여 연속성 유지
        max_number = 0
        for message in state["messages"]:
            if isinstance(message, AIMessage):
                content = message.content
                # interaction agent의 선택지는 제외
                is_interaction_choices = any(pattern in content.lower() for pattern in [
                    "더 깊이 파고들기", "아이디어 믹스 매치", "최고를 뽑아라", 
                    "새로운 시각", "체계적 정리", "어떤 게 제일 끌리나요"
                ])
                
                if not is_interaction_choices:
                    import re
                    # 번호 패턴 찾기
                    numbers = re.findall(r'(\d+)\.', content)
                    for num_str in numbers:
                        try:
                            num = int(num_str)
                            max_number = max(max_number, num)
                        except ValueError:
                            continue
        
        logger.info(f"📊 기존 최대 아이디어 번호: {max_number}")
        
        # LLM 초기화 - Gemini 2.5 Flash Preview 사용 (아이디어 생성 최적화)
        ideagen_llm_config = Config.get_llm_config()
        ideagen_llm_config.update({
            "model": "gemini-2.5-flash-preview-05-20",
            "location": "global"
        })
        llm = ChatVertexAI(**ideagen_llm_config)
        
        # 번호 연속성을 고려한 아이디어 생성 프롬프트
        start_number = max_number + 1 if max_number > 0 else 1
        
        # 🔥 핵심 개선: 컨텍스트 최적화와 융합 기반 확장
        if is_expansion_request and full_context:
            # 컨텍스트 압축 적용
            optimized_context = optimize_context_for_llm(full_context)
            
            prompt = f"""당신은 창의적인 아이디어 확장 전문가입니다.
이전 대화에서 나온 융합된 아이디어나 핵심 결과물을 기반으로 새로운 아이디어들을 생성해주세요.

**최적화된 대화 컨텍스트:**
{optimized_context}

**사용자 현재 요청:** 
{last_human_message}

**지시사항:**
1. 대화에서 가장 최근에 나온 융합 아이디어나 핵심 결과물을 정확히 파악하세요
2. 그 아이디어의 핵심 요소들(기술, 개념, 기능 등)을 기반으로 확장 아이디어를 생성하세요
3. 아이디어 번호는 {start_number}번부터 시작하세요
4. 원본 융합 아이디어의 정신과 방향성을 유지하면서 새로운 관점을 제시하세요

**예시 형식:**
{start_number}. 아이디어 제목 1: 융합 결과물 기반 확장 설명
{start_number + 1}. 아이디어 제목 2: 융합 결과물 기반 확장 설명
{start_number + 2}. 아이디어 제목 3: 융합 결과물 기반 확장 설명

한국어로 응답해주세요."""
        else:
            prompt = f"""당신은 창의적인 아이디어 생성 전문가입니다.
사용자의 요청에 따라 혁신적이고 실용적인 아이디어들을 생성해주세요.

사용자 요청: {last_human_message}

**중요 지침:**
1. 아이디어 번호는 {start_number}번부터 시작하세요 (기존 아이디어와 연속성 유지)
2. 각 아이디어는 간결하고 명확하게 표현하세요
3. 다양한 관점에서 창의적인 아이디어를 제시하세요
4. 번호를 매겨 목록 형태로 정리하세요

예시 형식:
{start_number}. 아이디어 제목 1: 간단한 설명
{start_number + 1}. 아이디어 제목 2: 간단한 설명
{start_number + 2}. 아이디어 제목 3: 간단한 설명

한국어로 응답해주세요."""

        # LLM 호출
        response = llm.invoke([HumanMessage(content=prompt)])
        
        expansion_mode = "융합 기반 확장" if is_expansion_request else "일반 생성"
        logger.info(f"✅ IdeaGen Worker 완료 - 번호 {start_number}부터 시작 ({expansion_mode})")
        return {
            "messages": [AIMessage(content=response.content)],
            "sender": "ideagen"
        }
        
    except Exception as e:
        logger.error(f"❌ IdeaGen Worker 오류: {e}")
        return {
            "messages": [AIMessage(content=f"아이디어 생성 중 오류가 발생했습니다: {str(e)}")],
            "sender": "ideagen"
        }


def ideaeval_worker(state: AgentState) -> Dict[str, Any]:
    """
    아이디어 평가 Worker
    독립적으로 아이디어를 평가하는 작업을 수행합니다.
    히스토리 컨텍스트를 활용하여 이전 아이디어들을 기억합니다.
    """
    user_id = state.get("user_id")
    logger.info(f"🔍 IdeaEval Worker 시작 - User: {user_id}")
    
    try:
        # 전체 대화 컨텍스트 분석
        full_context = ""
        ideas_found = False
        
        for message in state["messages"]:
            if isinstance(message, HumanMessage):
                full_context += f"사용자: {message.content}\n\n"
            elif isinstance(message, AIMessage):
                content = message.content
                full_context += f"AI: {content}\n\n"
                
                # 아이디어가 포함된 메시지인지 확인
                if any(pattern in content.lower() for pattern in [
                    "1.", "2.", "3.", "4.", "5.", "아이디어", "**", "콜라보", "카페",
                    "페스티벌", "병뚜껑", "ar", "아이스크림", "환경", "스포츠"
                ]):
                    ideas_found = True
        
        logger.info(f"💭 평가용 컨텍스트 분석 완료 - 아이디어 발견: {ideas_found}")
        
        if not ideas_found:
            logger.warning("⚠️ 명시적 아이디어 패턴을 찾지 못했지만 컨텍스트 기반으로 진행")
        
        # LLM 초기화 - Gemini 2.5 Pro Preview 사용 (평가 전문성 최적화)
        ideaeval_llm_config = Config.get_llm_config()
        ideaeval_llm_config.update({
            "model": "gemini-2.5-pro-preview-06-05",
            "location": "global"
        })
        llm = ChatVertexAI(**ideaeval_llm_config)
        
        # 개선된 아이디어 평가 프롬프트
        prompt = f"""당신은 전문적인 아이디어 평가 전문가입니다.
이전 대화에서 생성된 모든 아이디어들을 찾아서 체계적으로 평가해주세요.

전체 대화 컨텍스트:
{full_context}

**평가 지시사항:**
위의 대화에서 언급된 모든 아이디어들을 찾아서 평가하세요.
번호가 매겨진 아이디어들이나 구체적으로 설명된 아이디어들을 주목하세요.

**평가 기준 (각 5점 만점):**
1. **창의성** - 얼마나 독창적이고 새로운가?
2. **실용성** - 실제로 구현 가능한가?
3. **시장성** - 상업적 가치와 수익성은?
4. **혁신성** - 기존 방식을 얼마나 개선하는가?
5. **실현 가능성** - 기술적, 비용적 실현 가능성

**출력 형식:**
### 📊 아이디어 평가 결과

**[아이디어 번호]: [아이디어 제목]**
- 창의성: X/5점 - [이유]
- 실용성: Y/5점 - [이유]
- 시장성: Z/5점 - [이유]
- 혁신성: W/5점 - [이유]
- 실현가능성: V/5점 - [이유]
- **종합 점수: XX/25점**
- **핵심 강점:** [주요 장점]
- **개선 방향:** [구체적 개선안]

### 🏆 TOP 3 추천 아이디어
1. [1위 아이디어] - [선정 이유]
2. [2위 아이디어] - [선정 이유]
3. [3위 아이디어] - [선정 이유]

한국어로 상세하고 전문적으로 평가해주세요."""

        # LLM 호출
        response = llm.invoke([HumanMessage(content=prompt)])
        
        logger.info("✅ IdeaEval Worker 완료 (컨텍스트 기반)")
        return {
            "messages": [AIMessage(content=response.content)],
            "sender": "ideaeval"
        }
        
    except Exception as e:
        logger.error(f"❌ IdeaEval Worker 오류: {e}")
        return {
            "messages": [AIMessage(content=f"아이디어 평가 중 오류가 발생했습니다: {str(e)}")],
            "sender": "ideaeval"
        }


def ideafusion_worker(state: AgentState) -> Dict[str, Any]:
    """
    아이디어 융합 Worker - 간소화된 자연어 이해 방식
    복잡한 정규표현식 추출 대신 LLM이 사용자 요청을 직접 이해하고 융합을 수행합니다.
    """
    user_id = state.get("user_id")
    logger.info(f"🔀 IdeaFusion Worker 시작 - User: {user_id}")
    
    try:
        # 마지막 사용자 메시지 추출
        last_human_message = None
        for message in reversed(state["messages"]):
            if isinstance(message, HumanMessage):
                last_human_message = message.content
                break
        
        if not last_human_message:
            return {
                "messages": [AIMessage(content="융합할 아이디어를 요청해주세요.")],
                "sender": "ideafusion"
            }
        
        # 현재 사용자 요청만 추출 (컨텍스트에서 마지막 부분만)
        actual_request = last_human_message
        if "현재 사용자 요청:" in last_human_message:
            parts = last_human_message.split("현재 사용자 요청:")
            if len(parts) > 1:
                actual_request = parts[-1].strip()
                logger.info(f"🎯 Workers - 현재 요청 부분만 추출: '{actual_request}'")
        
        # 전체 대화에서 번호가 매겨진 아이디어들 추출
        numbered_ideas = {}
        
        for message in state["messages"]:
            if isinstance(message, AIMessage):
                content = message.content
                
                # interaction agent의 선택지는 제외하고 실제 아이디어만 추출
                is_interaction_choices = any(pattern in content.lower() for pattern in [
                    "더 깊이 파고들기", "아이디어 믹스 매치", "최고를 뽑아라", 
                    "새로운 시각", "체계적 정리", "어떤 게 제일 끌리나요"
                ])
                
                if not is_interaction_choices:
                    # 번호가 매겨진 아이디어들을 파싱
                    import re
                    patterns = [
                        r'(\d+)\.\s*([^:\n]+?):\s*([^\n]+)',  # "1. 제목: 설명"
                        r'(\d+)\.\s*\*\*([^*]+)\*\*\s*[-:]?\s*([^\n]+)',  # "1. **제목** - 설명"
                        r'(\d+)\.\s*([^\n]+)',  # "1. 제목 및 설명"
                    ]
                    
                    for pattern in patterns:
                        matches = re.findall(pattern, content)
                        for match in matches:
                            if len(match) == 3:
                                number, title, description = match
                            else:
                                number, combined = match[0], match[1]
                                if ':' in combined:
                                    title, description = combined.split(':', 1)
                                elif '-' in combined:
                                    title, description = combined.split('-', 1)
                                else:
                                    title, description = combined, ""
                            
                            # interaction agent 선택지가 아닌 실제 아이디어인지 재확인
                            if not any(exclude in title.lower() for exclude in [
                                "파고들기", "믹스", "뽑아라", "시각", "정리"
                            ]):
                                numbered_ideas[number.strip()] = {
                                    "title": title.strip(),
                                    "description": description.strip()
                                }
        
        logger.info(f"💭 발견된 아이디어: {len(numbered_ideas)}개")
        logger.info(f"📋 사용 가능한 번호: {list(numbered_ideas.keys())}")
        
        # 전체 아이디어 리스트를 문자열로 생성
        ideas_list = ""
        for number, idea in numbered_ideas.items():
            ideas_list += f"{number}. **{idea['title']}**: {idea['description']}\n"
        
        if not ideas_list:
            return {
                "messages": [AIMessage(content="먼저 아이디어를 생성한 후 융합을 요청해주세요.")],
                "sender": "ideafusion"
            }
        
        # LLM 초기화 - Gemini 2.5 Flash Preview 사용 (융합 창의성 최적화)
        ideafusion_llm_config = Config.get_llm_config()
        ideafusion_llm_config.update({
            "model": "gemini-2.5-flash-preview-05-20",
            "location": "global"
        })
        llm = ChatVertexAI(**ideafusion_llm_config)
        
        # 🎯 핵심: LLM이 자연어로 직접 이해하도록 전체 컨텍스트 제공
        prompt = f"""당신은 창의적인 아이디어 융합 전문가입니다.

**사용자 요청:**
{actual_request}

**사용 가능한 모든 아이디어 목록:**
{ideas_list}

**지시사항:**
1. 사용자의 요청을 정확히 이해하고 어떤 아이디어들을 융합할지 결정하세요
2. 사용자가 지정한 번호나 제목, 특성에 맞는 아이디어들을 선택하세요
3. 선택된 아이디어들을 창의적으로 융합하여 새로운 아이디어를 만들어주세요

**예시 요청 이해:**
- "1 20 25 융합" → 1번, 20번, 25번 아이디어 융합
- "18 20번 섞어" → 18번, 20번 아이디어 융합  
- "첫번째와 마지막 결합" → 가장 작은 번호와 가장 큰 번호 융합
- "콜라향수랑 콜라젤리 조합" → 제목에 해당하는 아이디어들 융합
- "비슷한 아이디어들 융합" → 유사성을 판단하여 아이디어들 선택 후 융합

**출력 형식:**
### 🔀 아이디어 융합 결과

**선택된 아이디어:**
[어떤 번호/제목의 아이디어들을 선택했는지 명시]

**융합 아이디어: [새로운 제목]**

**융합 과정:**
[선택된 아이디어들이 어떻게 결합되었는지 설명]

**새로운 기능과 장점:**
- [융합을 통해 생긴 새로운 기능들]
- [기존 아이디어 대비 개선점들]

**실현 방안:**
[구체적인 구현 방법과 단계]

**예상 효과:**
[시장성, 사용자 만족도, 차별화 요소 등]

한국어로 상세하고 창의적으로 응답해주세요."""
        
        # LLM 호출
        response = llm.invoke([HumanMessage(content=prompt)])
        
        logger.info("✅ IdeaFusion Worker 완료 (자연어 이해 방식)")
        return {
            "messages": [AIMessage(content=response.content)],
            "sender": "ideafusion"
        }
        
    except Exception as e:
        logger.error(f"❌ IdeaFusion Worker 오류: {e}")
        return {
            "messages": [AIMessage(content=f"아이디어 융합 중 오류가 발생했습니다: {str(e)}")],
            "sender": "ideafusion"
        }


def documentation_worker(state: AgentState) -> Dict[str, Any]:
    """
    문서화 Worker - Gemini 2.5 Pro Preview 기반 고도화된 브레인스토밍 문서화
    사용자가 보기 좋고 실용적으로 활용할 수 있는 체계적인 문서 생성
    """
    user_id = state.get("user_id")
    
    # 이미 실행 중인 event loop가 있는지 확인
    try:
        loop = asyncio.get_running_loop()
        # 이미 실행 중인 loop가 있으면 task로 실행
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(asyncio.run, async_documentation_worker(state, user_id))
            return future.result()
    except RuntimeError:
        # 실행 중인 loop가 없으면 asyncio.run 사용
        return asyncio.run(async_documentation_worker(state, user_id))


async def async_documentation_worker(state: AgentState, user_id: int = None) -> Dict[str, Any]:
    """
    비동기 Documentation Worker - StateGraph Sub-Graph 실행
    """
    logger.info(f"📋 Documentation Worker 시작 (StateGraph) - User: {user_id}")
    
    try:
        # Documentation Sub-Graph 실행
        from workflows.documentation_graph import run_documentation_graph
        
        # Notion 저장 요청 감지
        last_human_message = None
        for message in reversed(state["messages"]):
            if isinstance(message, HumanMessage):
                last_human_message = message.content
                break
        
        notion_save_requested = False
        if last_human_message and any(keyword in last_human_message.lower() for keyword in
                                    ["노션", "notion"]):
            notion_save_requested = True
            logger.info("🔍 Notion 저장 요청 감지됨 - StateGraph 실행")
        
        if notion_save_requested and user_id:
            # ReAct Agent 기반 문서화 실행
            logger.info(f"🚀 ReAct Documentation Agent 실행 시작 - max_iterations: 15")
            
            try:
                result = await run_documentation_graph(
                    messages=state["messages"],
                    user_id=user_id,
                    max_iterations=15
                )
                
                # ReAct Agent 실행 결과 처리
                if "error" in result:
                    logger.error(f"❌ ReAct Agent 실행 오류: {result['error']}")
                    return {
                        "messages": [AIMessage(content=f"Documentation ReAct Agent 실행 중 오류: {result['error']}")],
                        "sender": "documentation"
                    }
                
            except Exception as e:
                logger.error(f"❌ Documentation Graph 실행 오류: {e}")
                return {
                    "messages": [AIMessage(content="Notion 문서화 중 오류가 발생했습니다. 연결 상태를 확인해주세요.")],
                    "sender": "documentation"
                }
            
            # 성공적인 결과 반환
            final_messages = result.get("messages", [])
            if final_messages:
                final_content = final_messages[-1].content if final_messages else "StateGraph 실행 완료"
            else:
                final_content = "StateGraph 실행 완료 - 결과 확인 필요"
            
            # ReAct Agent 실행 상태 요약
            # 메시지 수 계산
            message_count = len(final_messages) if final_messages else 0
            
            status_summary = f"""
**📊 ReAct Documentation Agent 실행 결과:**
- 최대 반복 횟수: 15회 (도구 사용 강제화를 위해 증가)
- 생성된 메시지 수: {message_count}개
- 실행 상태: {'✅ 성공' if not result.get('error') else '❌ 오류'}
- Agent 타입: LangGraph ReAct Pattern (자동 Notion 도구 사용)

{final_content}
"""
            
            logger.info("✅ ReAct Documentation Agent 완료")
            return {
                "messages": [AIMessage(content=status_summary)],
                "sender": "documentation"
            }
        
        else:
            # 일반 문서화 (StateGraph 없이) - Gemini 2.5 Pro Preview 기반 고도화된 문서화
            logger.info("📝 일반 문서화 모드 - Gemini 2.5 Pro Preview 사용")
            
            # LLM 초기화 (Gemini 2.5 Pro Preview 전용 설정)
            documentation_llm_config = Config.get_llm_config()
            documentation_llm_config.update({
                "model": "gemini-2.5-flash-preview-05-20",
                "location": "global",
                "temperature": 0.3,  # 문서화에 최적화된 낮은 temperature
                "max_output_tokens": 8192
            })
            llm = ChatVertexAI(**documentation_llm_config)
            
            # 대화 히스토리에서 내용 추출 및 분석
            session_content = ""
            ideas_content = []
            evaluations_content = []
            fusions_content = []
            
            for message in state["messages"]:
                if isinstance(message, HumanMessage):
                    session_content += f"사용자: {message.content}\n\n"
                elif isinstance(message, AIMessage):
                    content = message.content
                    session_content += f"AI: {content}\n\n"
                    
                    # 아이디어, 평가, 융합 내용 분류
                    if any(pattern in content.lower() for pattern in ["1.", "2.", "3.", "아이디어"]):
                        ideas_content.append(content)
                    elif any(pattern in content.lower() for pattern in ["평가", "점수", "강점", "약점"]):
                        evaluations_content.append(content)
                    elif any(pattern in content.lower() for pattern in ["융합", "결합", "시너지"]):
                        fusions_content.append(content)
            
            # 현재 시간과 날짜 가져오기
            current_datetime = datetime.now().strftime('%Y년 %m월 %d일 %H:%M:%S')
            
            # 향상된 문서화 프롬프트 (Gemini 2.5 Pro Preview 활용)
            documentation_prompt = f"""당신은 브레인스토밍 세션의 전문 문서화 담당자입니다.
다음 브레인스토밍 과정과 결과를 사용자가 보기 좋고 실용적으로 활용할 수 있는
체계적인 문서로 정리해주세요.
현재 시간은 {current_datetime}입니다. 세션 개요에 이를 사용하세요.

**브레인스토밍 데이터:**
전체 대화 내용: {session_content}

아이디어들: {chr(10).join(ideas_content) if ideas_content else "없음"}
평가 내용: {chr(10).join(evaluations_content) if evaluations_content else "없음"}
융합 과정: {chr(10).join(fusions_content) if fusions_content else "없음"}

**향상된 문서화 구조 (Gemini 2.5 Pro Preview 활용):**
1. 📋 세션 개요 - 주제, 날짜, 핵심 성과
2. 📜 생성된 모든 아이디어 목록
3. 💡 핵심 아이디어 요약 - 최고 평가 아이디어 Top 3, 카테고리별 분류표
4. 🎯 아이디어 상세 분석 - 각 아이디어의 강점, 약점, 특징
5. 🔄 융합/발전 과정 - 아이디어 조합 및 발전 과정
6. 📊 평가 및 우선순위 - 실현가능성, 창의성, 수익성 기준
7. 🚀 실행 계획 제안 - 즉시/단기/장기별 실행 로드맵
8. 📝 후속 고려사항 - 다음 단계 제안


**고품질 문서화 요구사항:**
- 이모지와 헤딩으로 가독성 극대화
- 표, 체크리스트, 강조 등 다양한 마크다운 형식 활용
- 핵심 포인트는 **굵게** 표시
- 실행 가능한 구체적 액션 아이템 포함
- 시각적 구분과 적절한 공백 활용
- Notion, Google Docs에 복사 붙여넣기 최적화

**임무:**
브레인스토밍 내용을 **시각적으로 매력적이고 구조화된 형태로** 작성해주세요.

**중요:** 창의적이고 실용적인 문서를 작성해주세요. Notion과 Google Docs에서 바로 활용할 수 있도록 최적화해주세요.

"""

            # Gemini 2.5 Pro Preview로 향상된 문서 생성
            try:
                response = llm.invoke([HumanMessage(content=documentation_prompt)])
                documentation_content = response.content
                
                logger.info("✅ Gemini 2.5 Pro Preview 문서화 완료")
                
            except Exception as e:
                logger.error(f"❌ Gemini 2.5 Pro Preview 문서화 오류: {e}")
                # 폴백: 기본 문서화
                documentation_content = f"""# 📋 브레인스토밍 세션 문서 (기본 버전)

## 📅 세션 정보
- 날짜: {current_datetime}
- 상태: 완료
- 모델: Gemini 2.5 Pro Preview (오류로 인한 기본 버전)

## 💡 세션 내용
{session_content}

## ⚠️ 알림
Gemini 2.5 Pro Preview 처리 중 오류가 발생했습니다: {str(e)}
다시 시도하거나 "노션에 저장해줘"로 고급 문서화를 요청해보세요.
"""
            
            return {
                "messages": [AIMessage(content=documentation_content)],
                "sender": "documentation"
            }
        
    except Exception as e:
        logger.error(f"❌ Documentation Worker 오류: {e}")
        error_message = f"문서화 중 오류 발생: {str(e)}"
        
        # MCP 관련 오류인지 확인
        if "mcp" in str(e).lower() or "notion" in str(e).lower():
            error_message += "\n\n🔧 MCP 도구 연결이나 Notion API 인증을 확인해주세요."
        
        return {
            "messages": [AIMessage(content=error_message)],
            "sender": "documentation"
        }


def interaction_worker(state: AgentState) -> Dict[str, Any]:
    """
    브레인스토밍 진행자 Interaction Agent - 고도화된 버전
    **핵심 원칙: 다른 Agent의 결과를 100% 그대로 전달 + 친근하고 구체적인 다음 단계 제시**
    
    개선사항:
    1. 원본 결과 완전 보존 (변경 없음)
    2. 이전 Agent 타입별 맞춤형 진행 멘트
    3. 구체적 예시와 매력적인 선택지 제시
    4. 친근한 톤과 이모지 적극 활용
    5. 사용자 참여 유도 및 브레인스토밍 지속
    """
    user_id = state.get("user_id")
    logger.info(f"💬 Interaction Worker 시작 (고도화 버전) - User: {user_id}")
    
    try:
        # 마지막 사용자 메시지 추출
        last_human_message = None
        for message in reversed(state["messages"]):
            if isinstance(message, HumanMessage):
                last_human_message = message.content
                break
        
        # 이전 Worker의 결과 확인 - State의 sender 정보 활용
        previous_agent_result = None
        previous_worker = state.get("sender", "")
        
        # 현재 sender가 interaction이 아니고, 메시지가 있으면 이전 결과로 판단
        if previous_worker and previous_worker != "interaction" and state.get("messages"):
            # 가장 최근 AI 메시지가 다른 Agent의 결과
            for message in reversed(state["messages"]):
                if isinstance(message, AIMessage) and message.content:
                    previous_agent_result = message.content
                    break
        
        # State sender가 없거나 interaction인 경우, 메시지 내용으로 판단
        if not previous_agent_result:
            for message in reversed(state["messages"]):
                if isinstance(message, AIMessage) and message.content:
                    content_lower = message.content.lower()
                    # 다른 Agent의 결과로 보이는 패턴 확인 (진행자 멘트 제외)
                    if any(pattern in content_lower for pattern in [
                        "1. ", "2. ", "3. ", "4. ", "5. ",
                        "평가 기준", "점수", "강점", "약점",
                        "융합", "결합", "시너지",
                        "notion", "문서화", "브레인스토밍 세션"
                    ]) and not any(exclude in content_lower for exclude in [
                        "자, 이제", "어떤 게 제일", "다음 중 어떤 걸", "뭘 해볼까요"
                    ]):
                        previous_agent_result = message.content
                        break
        
        # 상황별 응답 생성
        if not last_human_message:
            # 첫 시작 메시지
            response_content = """안녕하세요! 👋 브레인스토밍 세션의 진행자입니다.

오늘 어떤 주제로 아이디어를 함께 만들어볼까요? 🤔

🎯 **가능한 활동들:**
- **아이디어 생성**: "콜라 마케팅 아이디어 10개 만들어줘" 💡
- **아이디어 평가**: "아이디어들을 평가해줘" 🔍
- **아이디어 융합**: "아이디어들을 융합해서 새로운 것 만들어줘" 🤹
- **문서 정리**: "브레인스토밍 결과를 노션에 저장해줘" 📋

편하게 말씀해주세요! 함께 멋진 아이디어를 만들어봐요! 🚀✨"""
            
        elif previous_agent_result:
            # 🔥 핵심 개선: 다른 Agent의 결과가 있는 경우 - 원본 그대로 전달 + 맞춤형 진행자 멘트
            next_steps_guide = _generate_contextual_next_steps(previous_worker, previous_agent_result)
            
            response_content = f"""{previous_agent_result}

---

{next_steps_guide}"""
            
        else:
            # 일반적인 대화나 질문 처리
            message_lower = last_human_message.lower() if last_human_message else ""
            
            # 인사 처리
            if any(greeting in message_lower for greeting in ["안녕", "hello", "hi", "헬로"]):
                response_content = """안녕하세요! 😊 브레인스토밍 진행자입니다.

반갑습니다! 오늘 함께 창의적인 아이디어들을 만들어보실 준비되셨나요? 🎉

🌟 **어떤 걸 도와드릴까요?**
1. **아이디어 폭풍** ⛈️ - "새로운 앱 아이디어 15개 만들어줘!"
2. **아이디어 검증** 🔍 - "이 아이디어들 중 어떤 게 제일 좋을까?"
3. **아이디어 믹스** 🤹 - "기존 아이디어들을 섞어서 더 멋진 걸 만들어보자!"
4. **결과 정리** 📋 - "브레인스토밍 내용을 깔끔하게 정리해보자!"

어떤 주제든 편하게 말씀해주세요! 함께 놀라운 결과를 만들어봐요! ✨🚀"""

            # 도움말 요청
            elif any(help_word in message_lower for help_word in ["도움", "help", "뭘", "어떻게", "방법"]):
                response_content = """도움이 필요하시군요! 🤗 브레인스토밍 진행자가 친절하게 안내해드릴게요!

**🎯 브레인스토밍 여정 가이드:**

1️⃣ **아이디어 생성** 💡
   🔥 "SNS 마케팅 아이디어 20개 만들어줘!"
   🔥 "친환경 비즈니스 모델 아이디어 추천해줘!"
   
2️⃣ **아이디어 평가** 🏆
   🔥 "이 아이디어들을 실현가능성, 수익성, 창의성으로 평가해줘!"
   🔥 "가장 매력적인 아이디어 TOP 3를 골라줘!"

3️⃣ **아이디어 융합** 🤹‍♂️
   🔥 "1번과 5번 아이디어를 융합해서 완전 새로운 걸 만들어줘!"
   🔥 "상위 아이디어들을 섞어 혁신적인 솔루션 만들어줘!"

4️⃣ **결과 정리** 📚
   🔥 "브레인스토밍 내용을 구조화해서 노션에 저장해줘!"
   🔥 "세션 결과를 보고서 형태로 정리해줘!"

어떤 단계가 제일 궁금하세요? 바로 시작해봐요! 🚀💪"""

            else:
                # 기타 일반적인 질문이나 요청 - 친근한 응답
                response_content = f"""네, "{last_human_message}" 요청을 확인했습니다! 👍

브레인스토밍 세션을 시작해보겠습니다! 🎉

🎯 **어떤 방향으로 진행해볼까요?**
1. **아이디어 대량 생산** 💡 - "구체적인 주제 + 개수 지정해주세요!"
2. **아이디어 심층 분석** 🔍 - "기존 아이디어들 평가하고 싶어요!"
3. **아이디어 창조적 융합** 🤹 - "여러 아이디어를 섞어 새로운 걸 만들어요!"
4. **체계적 정리 & 저장** 📋 - "결과를 깔끔하게 문서화해요!"

구체적으로 말씀해주시면 바로 달려가겠습니다! 🏃‍♂️💨"""

        logger.info("✅ Interaction Worker 완료 (고도화된 원본 결과 전달 + 맞춤형 진행)")
        return {
            "messages": [AIMessage(content=response_content)],
            "sender": "interaction"
        }
        
    except Exception as e:
        logger.error(f"❌ Interaction Worker 오류: {e}")
        
        # 에러 상황에서도 친근하고 구체적인 메시지
        error_message = """아이고! 😅 진행자가 잠시 헤맸네요!

🔄 **다시 한번 시도해보실까요?**
1. **아이디어 생성** 💡 - "모바일 앱 아이디어 10개 만들어줘!"
2. **아이디어 평가** 🏆 - "이 아이디어들을 5점 만점으로 평가해줘!"
3. **아이디어 융합** 🤹 - "아이디어 1번과 3번을 융합해서 새로운 걸 만들어줘!"
4. **결과 정리** 📋 - "브레인스토밍 결과를 노션에 저장해줘!"

다시 한번 말씀해주시면 더욱 완벽하게 도와드릴게요! 💪✨"""
        
        return {
            "messages": [AIMessage(content=error_message)],
            "sender": "interaction"
        }


def _generate_contextual_next_steps(previous_worker: str, previous_result: str) -> str:
    """
    이전 Worker 타입에 따른 맞춤형 다음 단계 제시
    구체적 예시와 친근한 톤으로 사용자 참여 유도
    """
    
    if previous_worker == "ideagen":
        # 아이디어 생성 후 맞춤 진행
        return """자, 이제 이 훌륭한 아이디어들을 가지고 뭘 해볼까요? 🤔
몇 가지 재미있는 선택지를 준비해봤어요!

1. **더 깊이 파고들기!** ⛏️
   "가장 마음에 드는 아이디어 3개를 골라서 더 구체적으로 발전시켜줘!"

2. **아이디어 믹스 매치!** 🤹
   "2번과 5번 아이디어를 융합해서 완전 새로운 걸 만들어줘!"

3. **최고를 뽑아라!** 🏆
   "이 아이디어들을 실현가능성, 수익성, 창의성 기준으로 평가해줘!"

4. **새로운 시각!** 👁️‍🗨️
   "같은 주제로 완전히 다른 관점의 아이디어 10개 더 만들어줘!"

5. **체계적 정리!** 📋
   "이 아이디어들을 카테고리별로 정리해서 노션에 저장해줘!"

어떤 게 제일 끌리나요? 아니면 다른 의견이 있으신가요? 🗣️ 여러분의 생각을 들려주세요! 😉"""

    elif previous_worker == "ideaeval":
        # 아이디어 평가 후 맞춤 진행
        return """평가 결과가 나왔네요! 🎯 이제 이 분석을 바탕으로 뭘 해볼까요?

1. **상위 아이디어 발전시키기** 🚀
   "가장 높은 점수 받은 아이디어들을 구체적인 실행 계획으로 만들어줘!"

2. **약점 보완 작전** 💪
   "낮은 점수 받은 아이디어들의 문제점을 개선해서 재평가해줘!"

3. **강력한 조합 만들기** ⚡
   "상위 3개 아이디어의 장점만 모아서 슈퍼 아이디어 만들어줘!"

4. **새로운 기준 평가** 🔄
   "이번엔 트렌드 적합성, 차별화 정도로 다시 평가해줄래?"

5. **실행 로드맵 작성** 🗺️
   "최고 아이디어를 실제로 구현하는 단계별 계획 만들어줘!"

6. **완벽한 문서화** 📚
   "평가 결과와 개선방안을 포함해서 노션에 체계적으로 저장해줘!"

어떤 방향이 가장 흥미로우신가요? 😊 평가 결과를 어떻게 활용해보고 싶으세요? 🤔"""

    elif previous_worker == "ideafusion":
        # 아이디어 융합 후 맞춤 진행
        return """와! 🤩 멋진 융합 아이디어들이 탄생했네요! 이제 이 창작물들을 어떻게 활용해볼까요?

1. **융합의 융합!** 🌪️
   "이 융합 아이디어들끼리 또 섞어서 궁극의 아이디어 만들어줘!"

2. **현실성 검증** 🔍
   "이 융합 아이디어들을 실현가능성, 비용, 기술적 난이도로 평가해줘!"

3. **세부 전략 수립** 📋
   "가장 매력적인 융합 아이디어의 구체적 실행방안 만들어줘!"

4. **다각도 확장** 🎯
   "이 융합 아이디어를 B2B, B2C, B2G 버전으로 각각 발전시켜줘!"

5. **경쟁 우위 분석** ⚔️
   "기존 시장 대비 이 융합 아이디어들의 차별점과 강점 분석해줘!"

6. **완성본 저장** 💎
   "융합 과정과 결과물을 스토리텔링 형태로 노션에 저장해줘!"

융합의 마법이 어디까지 이어질지 정말 궁금하네요! 🪄✨ 어떤 모험을 선택하시겠어요? 😄"""

    elif previous_worker == "documentation":
        # 문서화 후 맞춤 진행
        return """문서 정리가 완료되었네요! 📝✨ 이제 이 체계적인 정리를 바탕으로 뭘 더 해볼까요?

1. **새로운 인사이트 발굴** 🔮
   "정리된 내용을 보고 놓친 아이디어나 새로운 관점 찾아줘!"

2. **실행 계획 수립** 🎯
   "문서화된 아이디어들 중 우선순위를 정해서 실행 로드맵 만들어줘!"

3. **아이디어 확장** 🌱
   "문서의 핵심 아이디어들을 각각 5개씩 더 발전시켜줘!"

4. **다음 세션 준비** 🔄
   "이번 결과를 바탕으로 다음 브레인스토밍 주제 추천해줘!"

5. **시각적 정리** 🎨
   "문서 내용을 마인드맵이나 플로우차트 형태로 재구성해줘!"

6. **성과 분석** 📊
   "이번 브레인스토밍 세션의 성과와 개선점 분석해줘!"

체계적으로 정리된 지금이 새로운 도약의 기회예요! 🚀 어떤 방향으로 나아가보고 싶으세요? 😊"""

    else:
        # 기본 친근한 진행 멘트
        return """좋은 결과가 나왔네요! 🎉 이제 뭘 해볼까요?

🌟 **다음 스텝 추천:**
1. **아이디어 추가 생성** 💡 - "관련 주제로 아이디어 더 만들어보기!"
2. **체계적 평가** 🏆 - "기준을 정해서 아이디어들 분석해보기!"
3. **창의적 융합** 🤹 - "아이디어들을 섞어서 새로운 걸 만들어보기!"
4. **완벽한 정리** 📋 - "결과를 구조화해서 노션에 저장하기!"

어떤 것이 가장 흥미로우신가요? 아니면 다른 아이디어가 있으신가요? 🤔✨"""
"""
LangGraph 공식 Supervisor 패턴 기반 브레인스토밍 API 엔드포인트
- Supervisor: 오직 라우팅만 담당
- Workers: 각각 독립적으로 작업 수행
- MCP 도구: Documentation Worker에서만 사용
"""

from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional
import logging
import asyncio
import json
import time
from datetime import datetime
from typing import Dict, Optional

# 공식 Supervisor 패턴 워크플로우 임포트
from workflows.official_supervisor import OfficialSupervisorWorkflow

# 데이터베이스 및 사용자 인증 관련 모듈
from database.models import ChatHistory, BrainstormingSession, DatabaseManager
from web.shared import user_service_instance
from web.auth import get_current_user_unified, get_user_id_from_auth

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/brainstorm", tags=["brainstorming"])
security = HTTPBearer(auto_error=False)

# 공식 Supervisor 패턴 워크플로우 인스턴스 생성 (사용자별로 관리)
workflow_instances: Dict[int, OfficialSupervisorWorkflow] = {}

# 전역 진행 상황 저장소
user_progress: Dict[int, Dict[str, Any]] = {}

# 사용자별 진행 중인 태스크 관리
user_tasks: Dict[int, Optional[asyncio.Task]] = {}

def get_workflow_for_user(user_id: int) -> OfficialSupervisorWorkflow:
    """
    사용자별 공식 Supervisor 패턴 워크플로우 인스턴스 반환
    MCP 통합을 위해 사용자 컨텍스트가 필요
    """
    if user_id not in workflow_instances:
        try:
            workflow_instances[user_id] = OfficialSupervisorWorkflow(user_id=user_id)
            logger.info(f"✅ 사용자 {user_id}의 공식 Supervisor 워크플로우 인스턴스 생성 성공")
        except Exception as e:
            logger.error(f"❌ 사용자 {user_id}의 워크플로우 인스턴스 생성 실패: {e}")
            # 폴백: 기본 워크플로우 생성
            workflow_instances[user_id] = OfficialSupervisorWorkflow()
    
    return workflow_instances[user_id]

# --- 의존성 주입 및 헬퍼 함수 ---

def get_current_user_brainstorm(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> int:
    """현재 사용자 ID 가져오기 (통합 인증 지원)"""
    user_data = get_current_user_unified(request, credentials)
    return get_user_id_from_auth(user_data)

def save_chat_message(session_id: str, user_id: int, message_type: str, content: str):
    """대화 메시지를 데이터베이스에 저장"""
    try:
        db_manager = DatabaseManager()
        chat_history = ChatHistory(db_manager)
        
        success = chat_history.save_message(
            session_id=session_id,
            user_id=user_id,
            message_type=message_type,
            message_content=content,
            message_data={}, # 단순화된 API에서는 별도 데이터 없음
            agent_type="OfficialSupervisor" if message_type == "assistant" else "user"
        )
        
        if success:
            logger.info(f"대화 메시지 저장 완료: {message_type} (세션: {session_id})")
            # 세션 업데이트 (마지막 활동 시간)
            update_session_activity(session_id, user_id)
        else:
            logger.error(f"대화 메시지 저장 실패: {message_type} (세션: {session_id})")
            
    except Exception as e:
        logger.error(f"대화 메시지 저장 중 예외 발생: {e}", exc_info=True)

def create_or_get_session(session_id: str, user_id: int, first_message: str = "") -> bool:
    """브레인스토밍 세션 생성 또는 조회"""
    try:
        db_manager = DatabaseManager()
        brainstorm_session = BrainstormingSession(db_manager)
        
        # 기존 세션 확인
        existing_session = brainstorm_session.get_session(session_id, user_id)
        if existing_session:
            logger.info(f"기존 세션 확인됨: {session_id}")
            return True
        
        # 새 세션 생성 - 첫 메시지에서 주제 추출
        topic = extract_topic_from_message(first_message) if first_message else "브레인스토밍 세션"
        
        # 세션 생성 (ID를 직접 지정)
        success = create_session_with_id(session_id, user_id, topic)
        if success:
            logger.info(f"새 브레인스토밍 세션 생성 완료: {session_id}, 주제: {topic}")
            return True
        else:
            logger.error(f"브레인스토밍 세션 생성 실패: {session_id}")
            return False
            
    except Exception as e:
        logger.error(f"세션 생성/조회 중 예외 발생: {e}", exc_info=True)
        return False

def create_session_with_id(session_id: str, user_id: int, topic: str) -> bool:
    """특정 ID로 브레인스토밍 세션 생성"""
    try:
        db_manager = DatabaseManager()
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO brainstorming_sessions (id, user_id, topic, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, user_id, topic, datetime.now().isoformat(), datetime.now().isoformat())
            )
            return True
            
    except Exception as e:
        logger.error(f"세션 생성 실패: {e}")
        return False

def update_session_activity(session_id: str, user_id: int) -> bool:
    """세션의 마지막 활동 시간 업데이트"""
    try:
        db_manager = DatabaseManager()
        brainstorm_session = BrainstormingSession(db_manager)
        
        return brainstorm_session.update_session(
            session_id, user_id, updated_at=datetime.now().isoformat()
        )
        
    except Exception as e:
        logger.error(f"세션 활동 시간 업데이트 실패: {e}")
        return False

def extract_topic_from_message(message: str) -> str:
    """메시지에서 브레인스토밍 주제 추출"""
    # 간단한 키워드 기반 주제 추출
    if len(message) > 100:
        # 긴 메시지의 경우 처음 50자 + "..."
        return message[:50] + "..."
    else:
        # 짧은 메시지는 그대로 사용
        return message

# --- Pydantic 모델 ---

class ChatMessage(BaseModel):
    session_id: str
    message: str

class DocumentationRequest(BaseModel):
    session_id: str
    platform: Optional[str] = None  # "notion", "google_docs", 또는 None (채팅 정리)
    format: Optional[str] = "general"  # 문서 형식

# --- 진행 상황 추적 함수들 ---

def update_user_progress(user_id: int, message: str, progress: int, tool_name: str = None):
    """사용자 진행 상황 업데이트"""
    if user_id in user_progress:
        user_progress[user_id].update({
            "message": message,
            "progress": progress,
            "current_tool": tool_name,
            "timestamp": time.time()
        })
        logger.info(f"🔄 User {user_id} Progress: {progress}% - {message}")

def setup_tool_monitoring(user_id: int):
    """도구 사용 모니터링 설정"""
    
    # 로깅 핸들러 추가하여 도구 호출 감지
    class ToolProgressHandler(logging.Handler):
        def emit(self, record):
            if hasattr(record, 'getMessage'):
                message = record.getMessage()
                
                # Notion 도구 감지
                if "notion_search" in message.lower():
                    update_user_progress(user_id, "Notion Search를 통해 페이지를 찾는 중...", 50, "notion_search")
                elif "notion_append_block" in message.lower():
                    update_user_progress(user_id, "Notion에 내용을 추가하는 중...", 70, "notion_append_block")
                elif "notion_create_page" in message.lower():
                    update_user_progress(user_id, "Notion에 새 페이지를 생성하는 중...", 60, "notion_create_page")
                elif "notion_query_database" in message.lower():
                    update_user_progress(user_id, "Notion 데이터베이스를 조회하는 중...", 55, "notion_query_database")
                
                # 기타 워크플로우 단계 감지
                elif "ideagen worker" in message.lower():
                    update_user_progress(user_id, "💡 창의적인 아이디어를 생성하는 중...", 40, "ideagen")
                elif "ideaeval worker" in message.lower():
                    update_user_progress(user_id, "📊 아이디어를 평가하는 중...", 45, "ideaeval")
                elif "ideafusion worker" in message.lower():
                    update_user_progress(user_id, "🔀 아이디어를 융합하는 중...", 50, "ideafusion")
                elif "documentation worker" in message.lower():
                    update_user_progress(user_id, "📝 문서를 생성하는 중...", 55, "documentation")
    
    # 핸들러 추가
    tool_handler = ToolProgressHandler()
    logging.getLogger('mcp_integration').addHandler(tool_handler)
    logging.getLogger('workflows').addHandler(tool_handler)

async def execute_workflow_with_progress(workflow_instance, messages, user_id, session_id):
    """워크플로우 실행 중 진행 상황 모니터링"""
    
    # 워크플로우 실행 전 도구 사용 모니터링 설정
    setup_tool_monitoring(user_id)
    
    try:
        # 워크플로우 실행 - 메시지 형식 조정
        if isinstance(messages, list) and len(messages) > 0:
            # 최신 메시지 추출
            latest_message = messages[-1].get('content', '') if isinstance(messages[-1], dict) else str(messages[-1])
        else:
            latest_message = str(messages)
            
        response = await workflow_instance.invoke(
            message=latest_message,
            thread_id=session_id,
            user_id=user_id
        )
        return response
    except Exception as e:
        logger.error(f"워크플로우 실행 오류: {e}")
        raise e

# --- API 엔드포인트 ---
@router.post("/chat/cancel")
async def cancel_brainstorm(
    request: Request,
    user_id: int = Depends(get_current_user_brainstorm)
):
    """브레인스토밍 요청 취소"""
    
    if user_id in user_tasks and user_tasks[user_id] and not user_tasks[user_id].done():
        user_tasks[user_id].cancel()
        logger.info(f"사용자 {user_id}의 브레인스토밍 요청 취소됨")
        
        # 진행 상황 정리
        if user_id in user_progress:
            del user_progress[user_id]
        
        return {"success": True, "message": "요청이 취소되었습니다."}
    else:
        return {"success": False, "message": "취소할 요청이 없습니다."}

@router.post("/chat")
async def chat_with_supervisor(
    chat_message: ChatMessage,
    request: Request,
    user_id: int = Depends(get_current_user_brainstorm)
):
    """
    Azure Cloud 환경에 최적화된 브레인스토밍 API
    - 스트리밍 응답 형식 표준화
    - 클라이언트 파싱 로직 불일치 해결
    - 안정적인 동기 응답으로 폴백
    """
    session_id = chat_message.session_id
    user_message = chat_message.message

    if not session_id or not user_message:
        raise HTTPException(status_code=400, detail="session_id and message are required.")

    # 스트리밍 응답 지원 여부 확인
    accept_header = request.headers.get("accept", "")
    use_streaming = "text/stream" in accept_header or "application/x-ndjson" in accept_header
    
    if use_streaming:
        # 스트리밍 응답
        async def generate_response():
            try:
                # 1. 시작 신호
                yield "data: " + json.dumps({
                    "type": "start",
                    "message": "브레인스토밍을 시작합니다..."
                }) + "\n\n"
                
                # 2. 실제 처리
                response = await process_brainstorm_sync(chat_message, user_id)
                
                # 3. 완료 신호
                yield "data: " + json.dumps({
                    "type": "complete",
                    "data": response
                }) + "\n\n"
                
                # 4. 스트림 종료
                yield "data: [DONE]\n\n"
                
            except Exception as e:
                logger.error(f"스트리밍 브레인스토밍 오류: {e}")
                yield "data: " + json.dumps({
                    "type": "error",
                    "message": f"처리 중 오류가 발생했습니다: {str(e)}"
                }) + "\n\n"
        
        return StreamingResponse(
            generate_response(),
            media_type="text/stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
                "Access-Control-Allow-Headers": "*"
            }
        )
    else:
        # 일반 동기 응답 (폴백)
        try:
            return await process_brainstorm_sync(chat_message, user_id)
        except Exception as e:
            logger.error(f"브레인스토밍 처리 오류: {e}")
            raise HTTPException(status_code=500, detail=str(e))

async def process_brainstorm_sync(chat_message: ChatMessage, user_id: int):
    """동기식 브레인스토밍 처리 - 진행 상황 추적 포함"""
    
    session_id = chat_message.session_id
    user_message = chat_message.message
    
    # 진행 상황 초기화
    user_progress[user_id] = {
        "status": "processing",
        "message": "브레인스토밍을 시작합니다...",
        "current_tool": None,
        "progress": 0
    }
    
    # 현재 태스크를 추적
    current_task = asyncio.current_task()
    user_tasks[user_id] = current_task
    
    try:
        # 1. 세션 처리
        update_user_progress(user_id, "세션을 확인하는 중...", 10)
        create_or_get_session(session_id, user_id, user_message)
        
        # 2. 히스토리 로드
        update_user_progress(user_id, "대화 히스토리를 불러오는 중...", 20)
        db_manager = DatabaseManager()
        chat_history = ChatHistory(db_manager)
        previous_messages = chat_history.get_session_history(session_id, user_id)
        recent_history = previous_messages[-20:] if len(previous_messages) > 20 else previous_messages
        
        logger.info(f"📋 히스토리 컨텍스트 로드: {len(recent_history)}개 메시지 (세션: {session_id})")
        
        # 3. 워크플로우 실행
        update_user_progress(user_id, "AI 워크플로우를 실행하는 중...", 30)
        workflow = get_workflow_for_user(user_id)
        
        # 사용자 메시지 저장
        save_chat_message(session_id, user_id, "user", user_message)

        # 컨텍스트 메시지 생성
        if recent_history:
            context_summary = _build_context_summary(recent_history)
            contextual_message = f"""이전 대화 컨텍스트:
{context_summary}

현재 사용자 요청:
{user_message}

위의 대화 컨텍스트를 참고하여 현재 요청에 응답해주세요. 이전에 생성된 아이디어나 내용을 기억하고 있어야 합니다."""
        else:
            contextual_message = user_message
        
        # 워크플로우 실행 (진행 상황 모니터링 포함)
        response_message = await execute_workflow_with_progress(
            workflow,
            contextual_message,
            user_id,
            session_id
        )

        if not isinstance(response_message, str):
            logger.error(f"워크플로우가 예상치 못한 타입을 반환했습니다: {type(response_message)}")
            response_message = str(response_message)

        # 4. 응답 처리
        update_user_progress(user_id, "응답을 처리하는 중...", 90)
        
        # 응답 저장
        save_chat_message(session_id, user_id, "assistant", response_message)

        # 5. 완료
        update_user_progress(user_id, "완료!", 100)
        
        logger.info(f"✅ 동기식 응답 완료 - User: {user_id}, Session: {session_id}")

        # 최종 응답 반환
        return {
            "response": response_message,
            "session_id": session_id,
            "success": True,
            "workflow_type": "official_supervisor_pattern",
            "context_messages": len(recent_history)
        }
        
    except Exception as e:
        logger.error(f"브레인스토밍 처리 오류: {e}")
        update_user_progress(user_id, f"오류 발생: {str(e)}", -1)
        raise e
    finally:
        # 진행 상황 정리
        if user_id in user_progress:
            del user_progress[user_id]
        
        # 태스크 정리
        if user_id in user_tasks:
            del user_tasks[user_id]

# 기존 동기식 엔드포인트도 유지 (호환성을 위해)
@router.post("/chat-sync")
async def chat_with_supervisor_sync(
    chat_message: ChatMessage,
    user_id: int = Depends(get_current_user_brainstorm)
):
    """
    기존 동기식 브레인스토밍 API (호환성 유지)
    """
    session_id = chat_message.session_id
    user_message = chat_message.message

    if not session_id or not user_message:
        raise HTTPException(status_code=400, detail="session_id and message are required.")

    try:
        # 세션 생성 또는 확인
        create_or_get_session(session_id, user_id, user_message)
        
        # 히스토리 컨텍스트 로드
        db_manager = DatabaseManager()
        chat_history = ChatHistory(db_manager)
        previous_messages = chat_history.get_session_history(session_id, user_id)
        recent_history = previous_messages[-20:] if len(previous_messages) > 20 else previous_messages
        
        logger.info(f"📋 히스토리 컨텍스트 로드: {len(recent_history)}개 메시지 (세션: {session_id})")
        
        # 워크플로우 가져오기
        workflow = get_workflow_for_user(user_id)
        
        # 사용자 메시지 저장
        save_chat_message(session_id, user_id, "user", user_message)

        # 컨텍스트 메시지 생성
        if recent_history:
            context_summary = _build_context_summary(recent_history)
            contextual_message = f"""이전 대화 컨텍스트:
{context_summary}

현재 사용자 요청:
{user_message}

위의 대화 컨텍스트를 참고하여 현재 요청에 응답해주세요. 이전에 생성된 아이디어나 내용을 기억하고 있어야 합니다."""
        else:
            contextual_message = user_message
        
        # 워크플로우 실행
        response_message = await workflow.invoke(
            message=contextual_message,
            thread_id=session_id,
            user_id=user_id
        )

        if not isinstance(response_message, str):
            logger.error(f"워크플로우가 예상치 못한 타입을 반환했습니다: {type(response_message)}")
            response_message = str(response_message)

        logger.info(f"✅ 동기식 응답 완료 - User: {user_id}, Session: {session_id}")

        # 응답 저장
        save_chat_message(session_id, user_id, "assistant", response_message)

        # 최종 응답 반환
        return {
            "response": response_message,
            "session_id": session_id,
            "success": True,
            "workflow_type": "official_supervisor_pattern",
            "context_messages": len(recent_history)
        }

    except Exception as e:
        logger.error(f"❌ 동기식 처리 중 심각한 오류 발생 (User {user_id}): {e}", exc_info=True)
        error_message = f"죄송합니다. 요청 처리 중 오류가 발생했습니다."
        save_chat_message(session_id, user_id, "error", f"System Error: {e}")
        raise HTTPException(status_code=500, detail=error_message)


def _build_context_summary(messages: list) -> str:
    """
    이전 대화 내역을 요약하여 컨텍스트 문자열 생성
    
    Args:
        messages: 이전 대화 메시지 리스트
        
    Returns:
        str: 컨텍스트 요약 문자열
    """
    context_parts = []
    
    for msg in messages:
        role = "사용자" if msg["message_type"] == "user" else "AI"
        content = msg["message_content"]
        
        # 너무 긴 메시지는 요약
        if len(content) > 200:
            content = content[:200] + "..."
            
        context_parts.append(f"{role}: {content}")
    
    return "\n".join(context_parts)


@router.post("/documentation")
async def create_documentation(
    doc_request: DocumentationRequest,
    user_id: int = Depends(get_current_user_brainstorm)
):
    """
    브레인스토밍 세션의 내용을 문서화합니다.
    공식 Supervisor 패턴의 Documentation Worker를 통해 MCP 도구 사용
    """
    session_id = doc_request.session_id
    platform = doc_request.platform
    doc_format = doc_request.format

    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required.")

    try:
        # 세션의 대화 내역 가져오기
        db_manager = DatabaseManager()
        chat_history = ChatHistory(db_manager)
        messages = chat_history.get_session_history(session_id, user_id)
        
        if not messages:
            raise HTTPException(status_code=404, detail="해당 세션의 대화 내역을 찾을 수 없습니다.")
        
        # CursorAI 수준의 스마트한 문서화 요청 메시지 생성
        if platform == "notion":
            doc_request_message = "브레인스토밍 결과를 Notion에 자동으로 저장해줘. 기존 워크스페이스를 먼저 확인하고 적절한 페이지에 추가하거나 새로 생성해줘."
        elif platform == "google_docs":
            doc_request_message = "브레인스토밍 결과를 Google Drive에 전문적인 문서로 자동 생성해줘."
        else:
            doc_request_message = "브레인스토밍 결과를 체계적이고 실행 가능한 문서로 정리해줘."
        
        # 공식 Supervisor 패턴 워크플로우를 통해 문서화 처리
        workflow = get_workflow_for_user(user_id)
        
        logger.info(f"📋 문서화 요청 처리 시작 - User: {user_id}, Session: {session_id}, Platform: {platform}")
        
        response_message = await workflow.invoke(
            message=doc_request_message,
            thread_id=session_id,
            user_id=user_id
        )
        
        # 문서화 결과를 대화 기록에 저장
        save_chat_message(session_id, user_id, "documentation", response_message)
        
        response_data = {
            "success": True,
            "documentation_response": response_message,
            "session_id": session_id,
            "platform": platform,
            "workflow_type": "official_supervisor_pattern"
        }
        
        logger.info(f"✅ 문서화 처리 완료 - User: {user_id}, Session: {session_id}")
        
        return response_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"문서화 처리 중 오류 (User {user_id}): {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"문서화 처리 중 오류가 발생했습니다: {str(e)}")


@router.get("/documentation/options")
async def get_documentation_options(
    user_id: int = Depends(get_current_user_brainstorm)
):
    """
    사용자가 사용할 수 있는 문서화 옵션을 반환합니다.
    공식 Supervisor 패턴의 MCP 통합 상태 포함
    """
    try:
        from mcp_integration.mcp_client import get_mcp_manager
        
        # MCP 연결 상태 확인
        mcp_manager = get_mcp_manager(user_id)
        await mcp_manager.initialize()
        connected_services = await mcp_manager.get_connected_services()
        
        # MCP 도구 정보 가져오기
        mcp_tools_info = await mcp_manager.get_available_tools_info()
        
        options = {
            "success": True,
            "workflow_type": "official_supervisor_pattern",
            "mcp_status": {
                "connected_services": connected_services,
                "available_tools": len(mcp_tools_info),
                "tools_info": mcp_tools_info[:5],  # 처음 5개만 표시
                "integration_location": "Documentation Worker Only"
            },
            "available_options": [
                {
                    "name": "chat_summary",
                    "display_name": "📋 채팅 내용 정리",
                    "description": "현재 대화의 아이디어들을 체계적이고 실행 가능한 문서로 자동 정리",
                    "available": True,
                    "requirements": "없음",
                    "worker": "documentation",
                    "autonomy_level": "기본"
                },
                {
                    "name": "notion",
                    "display_name": "🔗 Notion 자동 저장",
                    "description": "CursorAI처럼 스마트하게 기존 워크스페이스 탐색 → 적절한 페이지에 추가 또는 새 페이지 생성",
                    "available": "notion" in connected_services,
                    "requirements": "Notion API 키 필요" if "notion" not in connected_services else "✅ 자율적 실행 준비 완료",
                    "mcp_integrated": "notion" in connected_services,
                    "worker": "documentation",
                    "autonomy_level": "CursorAI 수준",
                    "smart_features": [
                        "기존 페이지 자동 탐지",
                        "워크스페이스 구조 분석",
                        "최적 위치 자동 선택",
                        "구조화된 문서 생성"
                    ]
                },
                {
                    "name": "google_docs",
                    "display_name": "📄 Google Drive 자동 생성",
                    "description": "Google Drive에 전문적인 브레인스토밍 문서를 자율적으로 생성",
                    "available": "google_drive" in connected_services,
                    "requirements": "Google Drive 서비스 계정 파일 필요" if "google_drive" not in connected_services else "✅ 자율적 실행 준비 완료",
                    "mcp_integrated": "google_drive" in connected_services,
                    "worker": "documentation",
                    "autonomy_level": "고급",
                    "smart_features": [
                        "전문적 문서 구조",
                        "자동 제목 생성",
                        "체계적 내용 구성"
                    ]
                }
            ]
        }
        
        return options
        
    except Exception as e:
        logger.error(f"문서화 옵션 조회 중 오류 (User {user_id}): {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="문서화 옵션 조회 중 오류가 발생했습니다")


@router.get("/workflow/status")
async def get_workflow_status(
    user_id: int = Depends(get_current_user_brainstorm)
):
    """
    공식 Supervisor 패턴 워크플로우 상태를 조회합니다.
    """
    try:
        workflow = get_workflow_for_user(user_id)
        
        from mcp_integration.mcp_client import get_mcp_manager
        
        mcp_manager = get_mcp_manager(user_id)
        await mcp_manager.initialize()
        
        # 연결된 서비스
        connected_services = await mcp_manager.get_connected_services()
        
        # 사용 가능한 도구
        tools_info = await mcp_manager.get_available_tools_info()
        
        # 지원되는 서비스
        supported_services = mcp_manager.get_supported_services()
        
        status = {
            "success": True,
            "workflow_type": "official_supervisor_pattern",
            "user_id": user_id,
            "workflow_components": {
                "supervisor": {
                    "description": "오직 라우팅만 담당",
                    "responsibilities": ["Worker 선택", "요청 분석", "조건부 엣지"]
                },
                "workers": {
                    "ideagen": {
                        "description": "아이디어 생성 전담",
                        "mcp_integrated": False
                    },
                    "ideaeval": {
                        "description": "아이디어 평가 전담", 
                        "mcp_integrated": False
                    },
                    "ideafusion": {
                        "description": "아이디어 융합 전담",
                        "mcp_integrated": False
                    },
                    "documentation": {
                        "description": "문서화 전담 (MCP 도구 통합)",
                        "mcp_integrated": True,
                        "connected_services": connected_services
                    }
                }
            },
            "mcp_integration": {
                "supported_services": supported_services,
                "connected_services": connected_services,
                "available_tools": len(tools_info),
                "tools_detail": tools_info,
                "integration_status": {
                    service: {
                        "connected": service in connected_services,
                        "api_key_configured": mcp_manager.has_api_key(service),
                        "error_message": None if mcp_manager.has_api_key(service) else mcp_manager.get_error_message(service)
                    }
                    for service in supported_services
                }
            }
        }
        
        return status
        
    except Exception as e:
        logger.error(f"워크플로우 상태 조회 중 오류 (User {user_id}): {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="워크플로우 상태 조회 중 오류가 발생했습니다")


@router.get("/progress")
async def get_user_progress(
    user_id: int = Depends(get_current_user_brainstorm)
):
    """사용자 진행 상황 조회"""
    
    if user_id in user_progress:
        return user_progress[user_id]
    else:
        return {"status": "idle", "message": "", "progress": 0, "current_tool": None}


@router.get("/chat/history/{session_id}")
async def get_chat_history(request: Request, session_id: str, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """특정 세션의 전체 대화 내역을 가져옵니다."""
    user_id = get_current_user_brainstorm(request, credentials)
    
    try:
        db_manager = DatabaseManager()
        chat_history = ChatHistory(db_manager)
        messages = chat_history.get_session_history(session_id, user_id)
        
        # 프론트엔드 호환 형식으로 변환
        formatted_messages = []
        for msg in messages:
            formatted_messages.append({
                "role": msg["message_type"],  # 'user' 또는 'assistant'
                "content": msg["message_content"],
                "timestamp": msg["created_at"],
                "data": msg.get("message_data"),  # 추가 데이터 (아이디어 등)
                "agent_type": msg.get("agent_type")
            })
        
        logger.info(f"히스토리 로드 완료: 세션 {session_id}, {len(formatted_messages)}개 메시지")
        
        return {
            "success": True,
            "messages": formatted_messages,
            "total_messages": len(formatted_messages),
            "workflow_type": "official_supervisor_pattern"
        }
        
    except Exception as e:
        logger.error(f"대화 내역 조회 오류: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="대화 내역 조회 중 오류가 발생했습니다")

@router.get("/sessions")
async def get_user_sessions(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """사용자의 모든 브레인스토밍 세션 목록을 가져옵니다 (상세 정보 포함, 안정성 강화)."""
    try:
        user_id = get_current_user_brainstorm(request, credentials)
        logger.info(f"📋 세션 목록 조회 시작 - User: {user_id}")
        
    except Exception as auth_error:
        logger.error(f"인증 오류: {auth_error}")
        return {
            "success": False,
            "sessions": [],
            "total_sessions": 0,
            "error": "인증이 필요합니다.",
            "workflow_type": "official_supervisor_pattern"
        }
    
    try:
        db_manager = DatabaseManager()
        sessions = []
        
        # 브레인스토밍 세션과 채팅 히스토리 결합 조회
        try:
            with db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        bs.id as session_id,
                        bs.topic,
                        bs.status,
                        bs.created_at,
                        bs.updated_at,
                        COUNT(ch.id) as message_count,
                        MIN(ch.created_at) as first_message_time,
                        MAX(ch.created_at) as last_message_time
                    FROM brainstorming_sessions bs
                    LEFT JOIN chat_history ch ON bs.id = ch.session_id AND ch.user_id = bs.user_id
                    WHERE bs.user_id = ?
                    GROUP BY bs.id, bs.topic, bs.status, bs.created_at, bs.updated_at
                    ORDER BY bs.updated_at DESC
                    """,
                    (user_id,)
                )
                
                for row in cursor.fetchall():
                    try:
                        session_data = {
                            "session_id": row[0],
                            "topic": row[1] or "브레인스토밍 세션",
                            "status": row[2] or "active",
                            "created_at": row[3],
                            "updated_at": row[4],
                            "message_count": row[5] or 0,
                            "first_message_time": row[6],
                            "last_message_time": row[7],
                            "duration_minutes": calculate_session_duration(row[6], row[7]) if row[6] and row[7] else 0
                        }
                        sessions.append(session_data)
                        
                    except Exception as session_error:
                        logger.warning(f"세션 {row[0] if row else 'unknown'} 처리 중 오류: {session_error}")
                        continue
        
        except Exception as db_error:
            logger.warning(f"브레인스토밍 세션 테이블 조회 실패: {db_error}")
        
        # 세션이 없거나 오류가 발생한 경우 채팅 히스토리에서만 조회 (기존 데이터 호환성)
        if not sessions:
            try:
                logger.info("채팅 히스토리 기반 세션 조회 시도")
                chat_history = ChatHistory(db_manager)
                sessions_summary = chat_history.get_user_sessions(user_id)
                
                # 기존 형식을 새 형식으로 변환
                for session in sessions_summary:
                    try:
                        session_data = {
                            "session_id": session.get("session_id", "unknown"),
                            "topic": "브레인스토밍 세션",  # 기본 주제
                            "status": "active",
                            "created_at": session.get("start_time"),
                            "updated_at": session.get("last_activity"),
                            "message_count": session.get("message_count", 0),
                            "first_message_time": session.get("start_time"),
                            "last_message_time": session.get("last_activity"),
                            "duration_minutes": calculate_session_duration(
                                session.get("start_time"),
                                session.get("last_activity")
                            ) if session.get("start_time") and session.get("last_activity") else 0
                        }
                        sessions.append(session_data)
                        
                    except Exception as legacy_session_error:
                        logger.warning(f"레거시 세션 변환 중 오류: {legacy_session_error}")
                        continue
                        
            except Exception as chat_history_error:
                logger.warning(f"채팅 히스토리 조회 실패: {chat_history_error}")
        
        logger.info(f"✅ 세션 목록 조회 완료 - User: {user_id}, Sessions: {len(sessions)}개")
        
        return {
            "success": True,
            "sessions": sessions,
            "total_sessions": len(sessions),
            "workflow_type": "official_supervisor_pattern"
        }
        
    except Exception as e:
        logger.error(f"❌ 세션 목록 조회 중 심각한 오류 (User {user_id if 'user_id' in locals() else 'unknown'}): {e}", exc_info=True)
        
        # 오류 발생 시에도 빈 응답 반환 (클라이언트가 처리할 수 있도록)
        return {
            "success": False,
            "sessions": [],
            "total_sessions": 0,
            "error": f"세션 목록 조회 중 오류가 발생했습니다: {str(e)}",
            "workflow_type": "official_supervisor_pattern"
        }

def calculate_session_duration(start_time: str, end_time: str) -> int:
    """세션 지속 시간을 분 단위로 계산"""
    try:
        from datetime import datetime
        start = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
        end = datetime.fromisoformat(end_time.replace('Z', '+00:00'))
        duration = end - start
        return int(duration.total_seconds() / 60)
    except Exception:
        return 0

@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    """브레인스토밍 세션 삭제 (세션 정보와 채팅 히스토리 모두 삭제)"""
    user_id = get_current_user_brainstorm(request, credentials)
    
    try:
        db_manager = DatabaseManager()
        
        # 세션 소유권 확인 (브레인스토밍 세션 또는 채팅 히스토리 확인)
        brainstorm_session = BrainstormingSession(db_manager)
        chat_history = ChatHistory(db_manager)
        
        # 먼저 브레인스토밍 세션 테이블에서 확인
        session_info = brainstorm_session.get_session(session_id, user_id)
        
        # 브레인스토밍 세션이 없으면 채팅 히스토리에서 확인 (기존 데이터 호환성)
        if not session_info:
            chat_messages = chat_history.get_session_history(session_id, user_id)
            if not chat_messages:
                raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
            logger.info(f"기존 채팅 히스토리 세션 발견: {session_id} (메시지 {len(chat_messages)}개)")
        
        # 채팅 히스토리 삭제
        chat_deleted = chat_history.delete_session_history(session_id, user_id)
        
        # 세션 정보 삭제 (있는 경우)
        session_deleted = brainstorm_session.delete_session(session_id, user_id)
        
        # 세션 상태 삭제 (있는 경우)
        from database.models import SessionState
        session_state = SessionState(db_manager)
        state_deleted = session_state.delete_state(session_id)
        
        if session_deleted or chat_deleted or state_deleted:
            logger.info(f"세션 삭제 완료: {session_id} (사용자: {user_id}) - 세션: {session_deleted}, 채팅: {chat_deleted}, 상태: {state_deleted}")
            return {
                "success": True,
                "message": "세션이 성공적으로 삭제되었습니다.",
                "session_id": session_id,
                "deleted_items": {
                    "session": session_deleted,
                    "chat_history": chat_deleted,
                    "session_state": state_deleted
                }
            }
        else:
            raise HTTPException(status_code=500, detail="세션 삭제에 실패했습니다.")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"세션 삭제 오류: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="세션 삭제 중 오류가 발생했습니다")

@router.put("/sessions/{session_id}/status")
async def update_session_status(
    session_id: str,
    status: str,
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    """브레인스토밍 세션 상태 업데이트 (active, completed, archived)"""
    user_id = get_current_user_brainstorm(request, credentials)
    
    valid_statuses = ["active", "completed", "archived"]
    if status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"올바르지 않은 상태입니다. 허용된 상태: {', '.join(valid_statuses)}"
        )
    
    try:
        db_manager = DatabaseManager()
        brainstorm_session = BrainstormingSession(db_manager)
        
        # 세션 존재 및 소유권 확인
        session_info = brainstorm_session.get_session(session_id, user_id)
        if not session_info:
            raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
        
        # 상태 업데이트
        update_data = {"status": status}
        if status == "completed":
            update_data["completed_at"] = datetime.now().isoformat()
            
        success = brainstorm_session.update_session(session_id, user_id, **update_data)
        
        if success:
            logger.info(f"세션 상태 업데이트 완료: {session_id} -> {status}")
            return {
                "success": True,
                "message": f"세션 상태가 '{status}'로 변경되었습니다.",
                "session_id": session_id,
                "new_status": status
            }
        else:
            raise HTTPException(status_code=500, detail="세션 상태 업데이트에 실패했습니다.")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"세션 상태 업데이트 오류: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="세션 상태 업데이트 중 오류가 발생했습니다")

# 정리 함수 (애플리케이션 종료 시 호출)
async def cleanup_workflows():
    """모든 워크플로우 인스턴스 정리"""
    global workflow_instances
    
    for user_id, workflow in workflow_instances.items():
        try:
            # 워크플로우에 정리 메서드가 있다면 호출
            if hasattr(workflow, 'cleanup'):
                await workflow.cleanup()
        except Exception as e:
            logger.error(f"워크플로우 정리 중 오류 (User {user_id}): {e}")
    
    workflow_instances.clear()
    logger.info("모든 공식 Supervisor 패턴 워크플로우 인스턴스가 정리되었습니다.")

# ==========================================================================================
# 공식 Supervisor 패턴으로 완전히 재구성 완료
# - Supervisor: 오직 라우팅만 담당
# - Workers: 각각 독립적으로 작업 수행 (IdeaGen, IdeaEval, IdeaFusion, Documentation)
# - MCP 도구: Documentation Worker에서만 사용
# - StateGraph: 공식 패턴에 따른 노드 구성
# - 조건부 엣지: Supervisor 결정에 따른 라우팅
# ==========================================================================================
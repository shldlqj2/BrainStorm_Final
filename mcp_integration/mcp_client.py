"""
MCP (Model Context Protocol) 클라이언트 관리
올바른 MCP 사용 패턴: LLM이 자동으로 적절한 도구를 선택하여 사용
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
import os
import json
from langchain_core.tools import Tool
from langchain_google_vertexai import ChatVertexAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import StdioConnection
from services.user_service import ApiKeyService
from database.models import DatabaseManager, ApiKey

logger = logging.getLogger(__name__)


class MCPClientManager:
    """
    MCP 클라이언트 관리자 - 올바른 MCP 사용 패턴 구현
    
    핵심 철학:
    1. MCP 연결 관리와 도구 제공에만 집중
    2. LLM이 자동으로 적절한 도구를 선택하여 사용
    3. 수동 도구 호출 로직 제거
    """
    
    def __init__(self, user_id: Optional[int] = None):
        """
        MCP 클라이언트 매니저 초기화
        
        Args:
            user_id: 사용자 ID (API 키 로딩용)
        """
        self.user_id = user_id
        self.client: Optional[MultiServerMCPClient] = None
        self.api_key_service = ApiKeyService()
        self.db_manager = DatabaseManager()
        self.api_key_model = ApiKey(self.db_manager)
        self._is_initialized = False
        self._tools_cache: Optional[List[Tool]] = None
        
    async def initialize(self):
        """클라이언트 초기화"""
        if self._is_initialized and self.client:
            return
            
        connections = {}
        
        # Notion MCP 서버 설정
        notion_config = await self._get_notion_connection_config()
        if notion_config:
            connections["notion"] = notion_config
            
        # Google Drive MCP 서버 설정
        google_drive_config = await self._get_google_drive_connection_config()
        if google_drive_config:
            connections["google_drive"] = google_drive_config
        
        if connections:
            try:
                logger.info(f"🔍 MCP 클라이언트 초기화 시도 - 연결 설정: {list(connections.keys())}")
                self.client = MultiServerMCPClient(connections)
                self._is_initialized = True
                # 캐시 초기화
                self._tools_cache = None
                logger.info(f"✅ MCP 클라이언트 초기화 완료: {list(connections.keys())}")
            except Exception as e:
                logger.error(f"❌ MCP 클라이언트 초기화 실패: {e}")
                self.client = None
        else:
            logger.info("⚠️ 설정된 MCP 서버가 없습니다.")
            
    async def _get_notion_connection_config(self) -> Optional[Dict[str, Any]]:
        """
        커스텀 Notion MCP 서버 연결 설정 (사용자 검증 완료된 서버)
        """
        if not self.user_id:
            return None
            
        # API 키 조회
        notion_api_key = self.api_key_service.get_api_key(self.user_id, "notion")
        
        # 백업: notion_api_key 이름으로도 시도
        if not notion_api_key:
            notion_api_key = self.api_key_service.get_api_key(self.user_id, "notion_api_key")
            
        if not notion_api_key:
            logger.info("Notion API 키가 설정되지 않았습니다.")
            return None
        
        # 커스텀 MCP 서버 설정 (사용자 검증 완료)
        return {
            "transport": "stdio",
            "command": "node",
            "args": ["/home/azureuser/mcp-notion-server/build/index.js"],
            "env": {
                "NOTION_API_TOKEN": notion_api_key
            },
            "cwd": None,
            "encoding": "utf-8",
            "encoding_error_handler": "strict",
            "session_kwargs": None
        }
    
    async def _get_google_drive_connection_config(self) -> Optional[Dict[str, Any]]:
        """
        Google Drive MCP 서버 연결 설정
        """
        if not self.user_id:
            return None
        
        # 서비스 계정 파일 경로 조회
        service_file_path = self.api_key_model.get_service_file_path(self.user_id, "google_drive")
        if not service_file_path or not os.path.exists(service_file_path):
            logger.info("Google Drive 서비스 계정 파일이 설정되지 않았습니다.")
            return None
        
        return {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@google/drive-mcp-server"],
            "env": {
                "GOOGLE_APPLICATION_CREDENTIALS": service_file_path
            },
            "cwd": None,
            "encoding": "utf-8",
            "encoding_error_handler": "strict",
            "session_kwargs": None
        }
    
    def update_user_id(self, user_id: int):
        """
        사용자 ID 업데이트 및 클라이언트 재초기화
        
        Args:
            user_id: 새로운 사용자 ID
        """
        self.user_id = user_id
        self.client = None
        self._is_initialized = False
        self._tools_cache = None
        logger.info(f"사용자 ID {user_id}로 MCP 클라이언트 설정 업데이트")
    
    async def get_tools_for_llm(self) -> List[Tool]:
        """
        LLM에 바인딩할 수 있는 도구 목록 반환 (커스텀 MCP 서버 - 필터링 불필요)
        
        Returns:
            List[Tool]: LangChain Tool 객체 목록 (사용자 검증 완료된 안정적인 도구들)
        """
        if not await self._ensure_initialized():
            return []
            
        # 캐시된 도구가 있으면 반환
        if self._tools_cache is not None:
            return self._tools_cache
            
        try:
            all_tools = await self.client.get_tools()
            if not all_tools:
                self._tools_cache = []
                return self._tools_cache
            
            # 커스텀 MCP 서버는 사용자가 검증 완료했으므로 모든 도구 사용
            self._tools_cache = all_tools
            logger.info(f"✅ 커스텀 MCP 도구 {len(all_tools)}개 로드 완료 (스키마 호환성 검증됨)")
            
            for tool in all_tools:
                logger.info(f"📋 도구 로드: {getattr(tool, 'name', 'Unknown')}")
            
            return self._tools_cache
        except Exception as e:
            logger.error(f"MCP 도구 목록 조회 실패: {e}")
            return []
    
    
    async def bind_to_llm(self, llm: ChatVertexAI) -> ChatVertexAI:
        """
        LLM에 커스텀 MCP 도구들을 바인딩 (안정화된 스키마)
        
        Args:
            llm: ChatVertexAI 인스턴스
            
        Returns:
            ChatVertexAI: MCP 도구가 바인딩된 LLM
        """
        tools = await self.get_tools_for_llm()
        
        if not tools:
            logger.warning("바인딩할 MCP 도구가 없습니다.")
            return llm
        
        try:
            # 커스텀 MCP 서버의 안정적인 도구들을 LLM에 바인딩
            bound_llm = llm.bind_tools(tools)
            logger.info(f"✅ 커스텀 MCP 도구 {len(tools)}개 LLM 바인딩 완료")
            return bound_llm
        except Exception as e:
            logger.error(f"❌ LLM 도구 바인딩 실패: {e}")
            return llm
    
    async def _ensure_initialized(self) -> bool:
        """클라이언트가 초기화되었는지 확인하고 필요시 초기화"""
        if not self._is_initialized:
            await self.initialize()
        return self.client is not None
    
    def has_api_key(self, service_name: str) -> bool:
        """
        특정 서비스의 API 키/파일 존재 여부 확인
        
        Args:
            service_name: 서비스 이름 ("notion", "google_drive" 등)
            
        Returns:
            bool: API 키/파일 존재 여부
        """
        if not self.user_id:
            return False
        
        if service_name == "notion":
            api_key = self.api_key_service.get_api_key(self.user_id, service_name)
            if not api_key:
                api_key = self.api_key_service.get_api_key(self.user_id, "notion_api_key")
            return api_key is not None and api_key.strip() != ""
        elif service_name == "google_drive":
            service_file_path = self.api_key_model.get_service_file_path(self.user_id, service_name)
            return service_file_path is not None and os.path.exists(service_file_path)
        
        return False
    
    def get_error_message(self, service_name: str) -> str:
        """
        API 키/파일이 없을 때 반환할 에러 메시지
        
        Args:
            service_name: 서비스 이름
            
        Returns:
            str: 에러 메시지
        """
        if service_name == "notion":
            return "설정에서 Notion API 키를 입력해주세요."
        elif service_name == "google_drive":
            return "설정에서 Google Drive 서비스 계정 JSON 파일을 업로드해주세요."
        else:
            return f"설정에서 {service_name.title()} 설정을 완료해주세요."
    
    def get_supported_services(self) -> List[str]:
        """
        지원되는 MCP 서비스 목록 반환
        
        Returns:
            List[str]: 지원되는 서비스 목록
        """
        return ["notion", "google_drive"]
    
    async def get_connected_services(self) -> List[str]:
        """
        현재 연결된 MCP 서비스 목록 반환
        
        Returns:
            List[str]: 연결된 서비스 목록
        """
        if not await self._ensure_initialized():
            return []
        
        connected = []
        
        # API 키 존재 여부로 연결 상태 확인
        if self.has_api_key("notion"):
            connected.append("notion")
        
        if self.has_api_key("google_drive"):
            connected.append("google_drive")
        
        return connected
    
    async def get_available_tools_info(self) -> List[Dict[str, Any]]:
        """
        사용 가능한 MCP 도구 정보 반환 (디버깅용)
        
        Returns:
            List[Dict[str, Any]]: 도구 정보 목록
        """
        tools = await self.get_tools_for_llm()
        
        tool_info = []
        for tool in tools:
            info = {
                "name": getattr(tool, 'name', 'Unknown'),
                "description": getattr(tool, 'description', ''),
                "type": type(tool).__name__
            }
            tool_info.append(info)
        
        return tool_info
    
    async def list_tools(self) -> List[Any]:
        """
        사용 가능한 MCP 도구 목록 반환 (원본 객체)
        
        Returns:
            List[Any]: 도구 객체 목록
        """
        if not await self._ensure_initialized():
            return []
            
        try:
            tools = await self.client.get_tools()
            return tools if tools else []
        except Exception as e:
            logger.error(f"MCP 도구 목록 조회 실패: {e}")
            return []
    
    async def verify_tool_execution(self, llm_response: Any) -> Dict[str, Any]:
        """
        LLM 응답에서 도구 실행 결과 검증
        
        Args:
            llm_response: LLM 응답 객체
            
        Returns:
            Dict[str, Any]: 도구 실행 정보
        """
        verification_result = {
            "tools_called": False,
            "tool_count": 0,
            "tools_used": [],
            "has_errors": False,
            "error_messages": [],
            "successful_calls": 0
        }
        
        try:
            # LLM 응답에서 도구 호출 정보 추출
            if hasattr(llm_response, 'tool_calls') and llm_response.tool_calls:
                verification_result["tools_called"] = True
                verification_result["tool_count"] = len(llm_response.tool_calls)
                
                for tool_call in llm_response.tool_calls:
                    tool_info = {
                        "name": getattr(tool_call, 'name', 'unknown'),
                        "args": getattr(tool_call, 'args', {}),
                        "id": getattr(tool_call, 'id', 'no_id')
                    }
                    verification_result["tools_used"].append(tool_info)
                    verification_result["successful_calls"] += 1
                    
                logger.info(f"🔧 도구 실행 확인: {verification_result['tool_count']}개 도구 호출됨")
                
            # 응답 내용에서 도구 실행 결과 키워드 검색
            if hasattr(llm_response, 'content') and llm_response.content:
                content_lower = llm_response.content.lower()
                notion_keywords = ['notion', 'page', 'url', 'created', 'updated', 'database']
                
                if any(keyword in content_lower for keyword in notion_keywords):
                    logger.info("🔍 응답에서 Notion 관련 키워드 발견")
                    
        except Exception as e:
            logger.error(f"도구 실행 검증 중 오류: {e}")
            verification_result["has_errors"] = True
            verification_result["error_messages"].append(str(e))
        
        return verification_result
    
    async def close(self):
        """클라이언트 연결 종료"""
        if self.client:
            try:
                self.client = None
                self._is_initialized = False
                self._tools_cache = None
                logger.info("MCP 클라이언트 연결 종료")
            except Exception as e:
                logger.error(f"MCP 클라이언트 종료 중 오류: {e}")


# 전역 MCP 매니저 인스턴스들
_mcp_managers: Dict[int, MCPClientManager] = {}


def get_mcp_manager(user_id: int) -> MCPClientManager:
    """
    사용자별 MCP 매니저 인스턴스 반환
    
    Args:
        user_id: 사용자 ID
        
    Returns:
        MCPClientManager: MCP 매니저 인스턴스
    """
    global _mcp_managers
    
    if user_id not in _mcp_managers:
        _mcp_managers[user_id] = MCPClientManager(user_id)
    
    return _mcp_managers[user_id]


async def cleanup_mcp_managers():
    """모든 MCP 매니저 정리"""
    global _mcp_managers
    
    for manager in _mcp_managers.values():
        await manager.close()
    
    _mcp_managers.clear()
    logger.info("모든 MCP 매니저가 정리되었습니다.")
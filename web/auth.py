"""
통합 인증 모듈
Unified authentication module supporting both cookie and Bearer token authentication
"""

from fastapi import HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional, Union, Dict, Any
import logging

logger = logging.getLogger(__name__)

class UnifiedAuth:
    """쿠키와 Bearer 토큰을 모두 지원하는 통합 인증 클래스"""
    
    def __init__(self):
        self.security = HTTPBearer(auto_error=False)
    
    def get_current_user(self, request: Request, credentials: Optional[HTTPAuthorizationCredentials] = None) -> Union[int, Dict[str, Any]]:
        """
        현재 사용자 정보 가져오기 (쿠키 또는 Bearer 토큰 지원)
        
        Args:
            request: FastAPI Request 객체
            credentials: Bearer 토큰 (선택사항)
            
        Returns:
            Union[int, Dict[str, Any]]: 사용자 ID 또는 사용자 정보
            
        Raises:
            HTTPException: 인증 실패 시
        """
        from web.shared import user_service_instance
        
        token = None
        auth_method = None
        
        # 1. Bearer 토큰 확인 (우선순위)
        if credentials and credentials.credentials:
            token = credentials.credentials
            auth_method = "bearer"
        
        # 2. 쿠키에서 토큰 확인 (fallback)
        elif request.cookies.get("access_token"):
            token = request.cookies.get("access_token")
            auth_method = "cookie"
        
        if not token:
            logger.warning("인증 토큰이 제공되지 않음")
            raise HTTPException(status_code=401, detail="Authentication required")
        
        try:
            user_data = user_service_instance.validate_session(token)
            if user_data is None:
                logger.warning(f"유효하지 않은 세션: {auth_method} 방식")
                raise HTTPException(status_code=401, detail="Invalid session")
            
            logger.debug(f"인증 성공: {auth_method} 방식, 사용자 ID: {user_data}")
            return user_data
            
        except Exception as e:
            logger.error(f"세션 검증 실패 ({auth_method}): {e}")
            raise HTTPException(status_code=401, detail="Authentication failed")

# 전역 인증 인스턴스
unified_auth = UnifiedAuth()

def get_current_user_unified(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = None) -> Union[int, Dict[str, Any]]:
    """
    통합 인증 함수 - Dependency로 사용 가능
    
    Args:
        request: FastAPI Request 객체
        credentials: Bearer 토큰 (선택사항)
        
    Returns:
        Union[int, Dict[str, Any]]: 사용자 ID 또는 사용자 정보
    """
    return unified_auth.get_current_user(request, credentials)

def get_user_id_from_auth(user_data: Union[int, Dict[str, Any]]) -> int:
    """
    인증 결과에서 사용자 ID 추출
    
    Args:
        user_data: 인증 결과 (int 또는 Dict)
        
    Returns:
        int: 사용자 ID
    """
    if isinstance(user_data, int):
        return user_data
    elif isinstance(user_data, dict) and "id" in user_data:
        return user_data["id"]
    else:
        raise HTTPException(status_code=500, detail="Invalid user data format")
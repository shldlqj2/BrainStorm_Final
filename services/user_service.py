"""
사용자 관리 및 API 키 관리 서비스
User management and API key management service
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
import secrets
import hashlib

from database.models import DatabaseManager, User, ApiKey

logger = logging.getLogger(__name__)


class UserService:
    """사용자 관리 서비스"""
    
    def __init__(self, db_path: str = "database/brainstorm.db"):
        self.db_manager = DatabaseManager(db_path)
        self.user_model = User(self.db_manager)
        self.api_key_model = ApiKey(self.db_manager)
        self._active_sessions: Dict[str, Dict[str, Any]] = {}
    
    def register_user(self, username: str, email: str, password: str = None) -> Optional[Dict[str, Any]]:
        """
        사용자 등록
        
        Args:
            username: 사용자명
            email: 이메일
            password: 비밀번호 (선택사항)
            
        Returns:
            Optional[Dict[str, Any]]: 등록된 사용자 정보 또는 None
        """
        try:
            # 사용자 생성
            user_id = self.user_model.create_user(username, email, password)
            
            if user_id:
                user_info = self.user_model.get_user_by_id(user_id)
                if user_info:
                    logger.info(f"사용자 등록 완료: {username}")
                    return {
                        "id": user_info["id"],
                        "username": user_info["username"],
                        "email": user_info["email"],
                        "created_at": user_info["created_at"]
                    }
            
            return None
            
        except Exception as e:
            logger.error(f"사용자 등록 실패: {e}")
            return None
    
    def authenticate_user(self, username: str, password: str = None) -> Optional[Dict[str, Any]]:
        """
        사용자 인증 (사용자명 또는 이메일로)
        
        Args:
            username: 사용자명 또는 이메일
            password: 비밀번호 (선택사항)
            
        Returns:
            Optional[Dict[str, Any]]: 인증된 사용자 정보 또는 None
        """
        try:
            user_info = self.user_model.get_user_by_username_or_email(username)
            
            if not user_info:
                logger.warning(f"존재하지 않는 사용자: {username}")
                return None
            
            # 비밀번호가 설정된 경우 검증
            if password:
                if not self.user_model.verify_password(username, password):
                    logger.warning(f"잘못된 비밀번호: {username}")
                    return None
            
            # 마지막 로그인 시간 업데이트
            self._update_last_login(user_info["id"])
            
            logger.info(f"사용자 인증 성공: {username}")
            return user_info
            
        except Exception as e:
            logger.error(f"사용자 인증 실패: {e}")
            return None
    
    def create_session(self, user_id: int) -> str:
        """
        사용자 세션 생성
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            str: 세션 토큰
        """
        session_token = secrets.token_urlsafe(32)
        
        self._active_sessions[session_token] = {
            "user_id": user_id,
            "created_at": datetime.now().isoformat(),
            "last_accessed": datetime.now().isoformat()
        }
        
        logger.info(f"세션 생성: 사용자 ID {user_id}")
        return session_token
    
    def validate_session(self, session_token: str) -> Optional[int]:
        """
        세션 유효성 검증
        
        Args:
            session_token: 세션 토큰
            
        Returns:
            Optional[int]: 사용자 ID 또는 None
        """
        if session_token in self._active_sessions:
            session_info = self._active_sessions[session_token]
            session_info["last_accessed"] = datetime.now().isoformat()
            return session_info["user_id"]
        
        return None
    
    def end_session(self, session_token: str) -> bool:
        """
        세션 종료
        
        Args:
            session_token: 세션 토큰
            
        Returns:
            bool: 종료 성공 여부
        """
        if session_token in self._active_sessions:
            user_id = self._active_sessions[session_token]["user_id"]
            del self._active_sessions[session_token]
            logger.info(f"세션 종료: 사용자 ID {user_id}")
            return True
        
        return False
    
    def get_user_info(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        사용자 정보 조회
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            Optional[Dict[str, Any]]: 사용자 정보 또는 None
        """
        return self.user_model.get_user_by_id(user_id)
    
    def _update_last_login(self, user_id: int):
        """마지막 로그인 시간 업데이트"""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE users SET last_login = ? WHERE id = ?",
                    (datetime.now().isoformat(), user_id)
                )
        except Exception as e:
            logger.error(f"마지막 로그인 시간 업데이트 실패: {e}")


class ApiKeyService:
    """API 키 관리 서비스"""
    
    # 지원되는 서비스 목록 - MCP 클라이언트와 키 이름 통일
    SUPPORTED_SERVICES = {
        "notion": {
            "name": "Notion",
            "description": "Notion API 통합",
            "key_format": "ntn_",
            "validation_pattern": r"^ntn_[A-Za-z0-9]{43}$"
        },
        "notion_api_key": {  # 기존 호환성을 위해 유지
            "name": "Notion (Legacy)",
            "description": "Notion API 통합 (레거시)",
            "key_format": "ntn_",
            "validation_pattern": r"^ntn_[A-Za-z0-9]{43}$"
        },
        "google_docs": {
            "name": "Google Docs",
            "description": "Google Docs API 통합",
            "key_format": "AIza",
            "validation_pattern": r"^AIza[A-Za-z0-9_-]{35}$"
        }
    }
    
    def __init__(self, db_path: str = "database/brainstorm.db"):
        self.db_manager = DatabaseManager(db_path)
        self.api_key_model = ApiKey(self.db_manager)
    
    def store_api_key(self, user_id: int, service_name: str, api_key: str) -> bool:
        """
        API 키 저장
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            api_key: API 키
            
        Returns:
            bool: 저장 성공 여부
        """
        # 서비스 지원 여부 확인
        if service_name not in self.SUPPORTED_SERVICES:
            logger.error(f"지원되지 않는 서비스: {service_name}")
            return False
        
        # API 키 형식 검증
        if not self._validate_api_key_format(service_name, api_key):
            logger.error(f"잘못된 API 키 형식: {service_name}")
            return False
        
        # API 키 저장
        success = self.api_key_model.store_api_key(user_id, service_name, api_key)
        
        if success:
            logger.info(f"API 키 저장 성공: {service_name} (사용자 ID: {user_id})")
        
        return success
    
    def get_api_key(self, user_id: int, service_name: str) -> Optional[str]:
        """
        API 키 조회
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            Optional[str]: API 키 또는 None
        """
        if service_name not in self.SUPPORTED_SERVICES:
            logger.error(f"지원되지 않는 서비스: {service_name}")
            return None
        
        api_key = self.api_key_model.get_api_key(user_id, service_name)
        
        if api_key:
            # 마지막 사용 시간 업데이트
            self._update_last_used(user_id, service_name)
        
        return api_key
    
    def get_all_api_keys(self, user_id: int) -> Dict[str, str]:
        """
        사용자의 모든 API 키 조회
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            Dict[str, str]: 서비스별 API 키 딕셔너리
        """
        return self.api_key_model.get_user_api_keys(user_id)
    
    def delete_api_key(self, user_id: int, service_name: str) -> bool:
        """
        API 키 삭제
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            bool: 삭제 성공 여부
        """
        if service_name not in self.SUPPORTED_SERVICES:
            logger.error(f"지원되지 않는 서비스: {service_name}")
            return False
        
        return self.api_key_model.delete_api_key(user_id, service_name)
    
    def get_configured_services(self, user_id: int) -> List[Dict[str, Any]]:
        """
        사용자가 설정한 서비스 목록 조회
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            List[Dict[str, Any]]: 설정된 서비스 정보 목록
        """
        user_keys = self.api_key_model.get_user_api_keys(user_id)
        configured_services = []
        
        for service_name in user_keys.keys():
            if service_name in self.SUPPORTED_SERVICES:
                service_info = self.SUPPORTED_SERVICES[service_name].copy()
                service_info["service_name"] = service_name
                service_info["is_configured"] = True
                configured_services.append(service_info)
        
        return configured_services
    
    def get_supported_services(self) -> List[Dict[str, Any]]:
        """
        지원되는 모든 서비스 목록 조회
        
        Returns:
            List[Dict[str, Any]]: 지원 서비스 정보 목록
        """
        services = []
        for service_name, service_info in self.SUPPORTED_SERVICES.items():
            service_data = service_info.copy()
            service_data["service_name"] = service_name
            services.append(service_data)
        
        return services
    
    def _validate_api_key_format(self, service_name: str, api_key: str) -> bool:
        """
        API 키 형식 검증
        
        Args:
            service_name: 서비스 이름
            api_key: API 키
            
        Returns:
            bool: 형식 유효성
        """
        if not api_key or not isinstance(api_key, str):
            return False
        
        service_info = self.SUPPORTED_SERVICES.get(service_name)
        if not service_info:
            return False
        
        # 기본적인 길이 및 형식 검증
        if service_name == "notion":
            return api_key.startswith("ntn_") and len(api_key) == 47
        elif service_name == "google_docs":
            return api_key.startswith("AIza") and len(api_key) == 39
        
        return False
    
    def _update_last_used(self, user_id: int, service_name: str):
        """API 키 마지막 사용 시간 업데이트"""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE api_keys SET last_used = ? WHERE user_id = ? AND service_name = ?",
                    (datetime.now().isoformat(), user_id, service_name)
                )
        except Exception as e:
            logger.error(f"API 키 마지막 사용 시간 업데이트 실패: {e}")
    
    def test_api_key(self, user_id: int, service_name: str) -> Dict[str, Any]:
        """
        API 키 테스트
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            Dict[str, Any]: 테스트 결과
        """
        api_key = self.get_api_key(user_id, service_name)
        
        if not api_key:
            return {
                "success": False,
                "error": "API 키가 설정되지 않았습니다."
            }
        
        # 실제 API 테스트는 각 서비스별로 구현 필요
        # 현재는 형식 검증만 수행
        if self._validate_api_key_format(service_name, api_key):
            return {
                "success": True,
                "message": "API 키 형식이 유효합니다."
            }
        else:
            return {
                "success": False,
                "error": "API 키 형식이 잘못되었습니다."
            }


# 보안 관련 유틸리티
class SecurityUtils:
    """보안 관련 유틸리티 함수들"""
    
    @staticmethod
    def generate_secure_token(length: int = 32) -> str:
        """안전한 토큰 생성"""
        return secrets.token_urlsafe(length)
    
    @staticmethod
    def hash_data(data: str) -> str:
        """데이터 해시화"""
        return hashlib.sha256(data.encode()).hexdigest()
    
    @staticmethod
    def verify_hash(data: str, hash_value: str) -> bool:
        """해시 검증"""
        return SecurityUtils.hash_data(data) == hash_value
    
    @staticmethod
    def sanitize_input(input_str: str) -> str:
        """입력값 sanitization"""
        if not isinstance(input_str, str):
            return ""
        
        # 기본적인 HTML/SQL 인젝션 방지
        dangerous_chars = ['<', '>', '"', "'", '&', ';', '--']
        sanitized = input_str
        
        for char in dangerous_chars:
            sanitized = sanitized.replace(char, '')
        
        return sanitized.strip()
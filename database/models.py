"""
SQLite3 기반 사용자 정보 및 API 키 관리 모델
User information and API key management models based on SQLite3
"""

import sqlite3
import hashlib
import secrets
import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from cryptography.fernet import Fernet
import base64
import logging

logger = logging.getLogger(__name__)


class DatabaseManager:
    """데이터베이스 연결 및 기본 작업 관리"""
    
    def __init__(self, db_path: str = "database/brainstorm.db"):
        self.db_path = db_path
        self.encryption_key = self._get_or_create_encryption_key()
        self.cipher_suite = Fernet(self.encryption_key)
    
    def _get_or_create_encryption_key(self) -> bytes:
        """암호화 키 생성 또는 로드"""
        try:
            with open("database/.encryption_key", "rb") as f:
                return f.read()
        except FileNotFoundError:
            key = Fernet.generate_key()
            import os
            os.makedirs("database", exist_ok=True)
            with open("database/.encryption_key", "wb") as f:
                f.write(key)
            return key
    
    def get_connection(self) -> sqlite3.Connection:
        """데이터베이스 연결 반환"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # 딕셔너리 형태로 결과 반환
        return conn
    
    def encrypt_data(self, data: str) -> str:
        """데이터 암호화"""
        if not data:
            return ""
        encrypted_data = self.cipher_suite.encrypt(data.encode())
        return base64.b64encode(encrypted_data).decode()
    
    def decrypt_data(self, encrypted_data: str) -> str:
        """데이터 복호화"""
        if not encrypted_data:
            return ""
        try:
            decoded_data = base64.b64decode(encrypted_data.encode())
            decrypted_data = self.cipher_suite.decrypt(decoded_data)
            return decrypted_data.decode()
        except Exception as e:
            logger.error(f"데이터 복호화 실패: {e}")
            return ""


class User:
    """사용자 모델"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def create_user(self, username: str, email: str, password: str = None) -> Optional[int]:
        """
        새 사용자 생성
        
        Args:
            username: 사용자명
            email: 이메일
            password: 비밀번호 (선택사항)
            
        Returns:
            Optional[int]: 생성된 사용자 ID 또는 None
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # 이메일 중복 확인만 수행 (이름은 중복 허용)
                cursor.execute(
                    "SELECT id FROM users WHERE email = ?",
                    (email,)
                )
                if cursor.fetchone():
                    logger.warning(f"이미 존재하는 이메일: {email}")
                    return None
                
                # 비밀번호 해시화 (제공된 경우)
                password_hash = None
                if password:
                    password_hash = hashlib.sha256(password.encode()).hexdigest()
                
                # 사용자 생성
                cursor.execute(
                    """
                    INSERT INTO users (username, email, password_hash, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (username, email, password_hash, datetime.now().isoformat())
                )
                
                user_id = cursor.lastrowid
                logger.info(f"사용자 생성 완료: {username} (ID: {user_id})")
                return user_id
                
        except Exception as e:
            logger.error(f"사용자 생성 실패: {e}")
            return None
    
    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """ID로 사용자 조회"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, username, email, created_at FROM users WHERE id = ?",
                    (user_id,)
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"사용자 조회 실패: {e}")
            return None
    
    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """사용자명으로 사용자 조회"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, username, email, created_at FROM users WHERE username = ?",
                    (username,)
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"사용자 조회 실패: {e}")
            return None
    
    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """이메일로 사용자 조회"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, username, email, created_at FROM users WHERE email = ?",
                    (email,)
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"사용자 조회 실패: {e}")
            return None
    
    def get_user_by_username_or_email(self, identifier: str) -> Optional[Dict[str, Any]]:
        """사용자명 또는 이메일로 사용자 조회"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, username, email, created_at FROM users WHERE username = ? OR email = ?",
                    (identifier, identifier)
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"사용자 조회 실패: {e}")
            return None
    
    def verify_password(self, identifier: str, password: str) -> bool:
        """비밀번호 검증 (사용자명 또는 이메일로)"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT password_hash FROM users WHERE username = ? OR email = ?",
                    (identifier, identifier)
                )
                row = cursor.fetchone()
                
                if not row or not row['password_hash']:
                    return False
                
                password_hash = hashlib.sha256(password.encode()).hexdigest()
                return password_hash == row['password_hash']
                
        except Exception as e:
            logger.error(f"비밀번호 검증 실패: {e}")
            return False


class ApiKey:
    """API 키 및 서비스 파일 모델"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def store_api_key(self, user_id: int, service_name: str, api_key: str) -> bool:
        """
        API 키 저장 (암호화)
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름 (notion, google_docs)
            api_key: API 키
            
        Returns:
            bool: 저장 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # 암호화된 API 키
                encrypted_key = self.db.encrypt_data(api_key)
                
                # 기존 키 확인 및 업데이트 또는 새로 생성
                cursor.execute(
                    "SELECT id FROM api_keys WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                existing = cursor.fetchone()
                
                if existing:
                    # 업데이트
                    cursor.execute(
                        """
                        UPDATE api_keys 
                        SET api_key = ?, updated_at = ?
                        WHERE user_id = ? AND service_name = ?
                        """,
                        (encrypted_key, datetime.now().isoformat(), user_id, service_name)
                    )
                    logger.info(f"API 키 업데이트 완료: {service_name} (사용자 ID: {user_id})")
                else:
                    # 새로 생성
                    cursor.execute(
                        """
                        INSERT INTO api_keys (user_id, service_name, api_key, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (user_id, service_name, encrypted_key, 
                         datetime.now().isoformat(), datetime.now().isoformat())
                    )
                    logger.info(f"API 키 저장 완료: {service_name} (사용자 ID: {user_id})")
                
                return True
                
        except Exception as e:
            logger.error(f"API 키 저장 실패: {e}")
            return False
    
    def get_api_key(self, user_id: int, service_name: str) -> Optional[str]:
        """
        API 키 조회 (복호화)
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            Optional[str]: 복호화된 API 키 또는 None
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT api_key FROM api_keys WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                row = cursor.fetchone()
                
                if row and row['api_key']:
                    return self.db.decrypt_data(row['api_key'])
                
                return None
                
        except Exception as e:
            logger.error(f"API 키 조회 실패: {e}")
            return None
    
    def get_user_api_keys(self, user_id: int) -> Dict[str, str]:
        """
        사용자의 모든 API 키 조회
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            Dict[str, str]: 서비스명을 키로 하는 API 키 딕셔너리
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT service_name, api_key FROM api_keys WHERE user_id = ?",
                    (user_id,)
                )
                rows = cursor.fetchall()
                
                api_keys = {}
                for row in rows:
                    service_name = row['service_name']
                    encrypted_key = row['api_key']
                    if encrypted_key:
                        api_keys[service_name] = self.db.decrypt_data(encrypted_key)
                
                return api_keys
                
        except Exception as e:
            logger.error(f"사용자 API 키 조회 실패: {e}")
            return {}
    
    def delete_api_key(self, user_id: int, service_name: str) -> bool:
        """
        API 키 삭제
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            bool: 삭제 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM api_keys WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                
                if cursor.rowcount > 0:
                    logger.info(f"API 키 삭제 완료: {service_name} (사용자 ID: {user_id})")
                    return True
                else:
                    logger.warning(f"삭제할 API 키가 없음: {service_name} (사용자 ID: {user_id})")
                    return False
                
        except Exception as e:
            logger.error(f"API 키 삭제 실패: {e}")
            return False
    
    def store_service_file(self, user_id: int, service_name: str, file_path: str, file_metadata: Dict[str, Any] = None) -> bool:
        """
        서비스 파일 경로 저장 (Google Drive 서비스 계정 등)
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름 (google_drive)
            file_path: 파일 경로
            file_metadata: 파일 메타데이터
            
        Returns:
            bool: 저장 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # 암호화된 파일 경로
                encrypted_path = self.db.encrypt_data(file_path)
                metadata_json = json.dumps(file_metadata or {})
                
                # 기존 파일 확인 및 업데이트 또는 새로 생성
                cursor.execute(
                    "SELECT id FROM service_files WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                existing = cursor.fetchone()
                
                if existing:
                    # 업데이트
                    cursor.execute(
                        """
                        UPDATE service_files
                        SET file_path = ?, metadata = ?, updated_at = ?
                        WHERE user_id = ? AND service_name = ?
                        """,
                        (encrypted_path, metadata_json, datetime.now().isoformat(), user_id, service_name)
                    )
                    logger.info(f"서비스 파일 업데이트 완료: {service_name} (사용자 ID: {user_id})")
                else:
                    # 새로 생성
                    cursor.execute(
                        """
                        INSERT INTO service_files (user_id, service_name, file_path, metadata, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (user_id, service_name, encrypted_path, metadata_json,
                         datetime.now().isoformat(), datetime.now().isoformat())
                    )
                    logger.info(f"서비스 파일 저장 완료: {service_name} (사용자 ID: {user_id})")
                
                return True
                
        except Exception as e:
            logger.error(f"서비스 파일 저장 실패: {e}")
            return False
    
    def get_service_file_path(self, user_id: int, service_name: str) -> Optional[str]:
        """
        서비스 파일 경로 조회 (복호화)
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            Optional[str]: 복호화된 파일 경로 또는 None
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT file_path FROM service_files WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                row = cursor.fetchone()
                
                if row and row['file_path']:
                    return self.db.decrypt_data(row['file_path'])
                
                return None
                
        except Exception as e:
            logger.error(f"서비스 파일 경로 조회 실패: {e}")
            return None
    
    def get_service_file_metadata(self, user_id: int, service_name: str) -> Dict[str, Any]:
        """
        서비스 파일 메타데이터 조회
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            Dict[str, Any]: 파일 메타데이터
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT metadata FROM service_files WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                row = cursor.fetchone()
                
                if row and row['metadata']:
                    return json.loads(row['metadata'])
                
                return {}
                
        except Exception as e:
            logger.error(f"서비스 파일 메타데이터 조회 실패: {e}")
            return {}
    
    def delete_service_file(self, user_id: int, service_name: str) -> bool:
        """
        서비스 파일 삭제
        
        Args:
            user_id: 사용자 ID
            service_name: 서비스 이름
            
        Returns:
            bool: 삭제 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM service_files WHERE user_id = ? AND service_name = ?",
                    (user_id, service_name)
                )
                
                if cursor.rowcount > 0:
                    logger.info(f"서비스 파일 삭제 완료: {service_name} (사용자 ID: {user_id})")
                    return True
                else:
                    logger.warning(f"삭제할 서비스 파일이 없음: {service_name} (사용자 ID: {user_id})")
                    return False
                
        except Exception as e:
            logger.error(f"서비스 파일 삭제 실패: {e}")
            return False


# 보안 유틸리티 함수들
def generate_session_token() -> str:
    """세션 토큰 생성"""
    return secrets.token_urlsafe(32)


def hash_password(password: str) -> str:
    """비밀번호 해시화"""
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password_hash(password: str, password_hash: str) -> bool:
    """비밀번호 해시 검증"""
    return hash_password(password) == password_hash


class BrainstormingSession:
    """브레인스토밍 세션 모델"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def create_session(self, user_id: int, topic: str, status: str = "active") -> Optional[str]:
        """
        새 브레인스토밍 세션 생성
        
        Args:
            user_id: 사용자 ID
            topic: 브레인스토밍 주제
            status: 세션 상태 (기본값: "active")
            
        Returns:
            Optional[str]: 생성된 세션 ID 또는 None
        """
        try:
            import uuid
            session_id = str(uuid.uuid4())
            
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO brainstorming_sessions (id, user_id, topic, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (session_id, user_id, topic, status, datetime.now().isoformat(), datetime.now().isoformat())
                )
                
                logger.info(f"브레인스토밍 세션 생성 완료: {session_id} (사용자 ID: {user_id})")
                return session_id
                
        except Exception as e:
            logger.error(f"브레인스토밍 세션 생성 실패: {e}")
            return None
    
    def get_session(self, session_id: str, user_id: int) -> Optional[Dict[str, Any]]:
        """세션 조회"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT id, user_id, topic, status, created_at, updated_at, completed_at, session_data
                    FROM brainstorming_sessions
                    WHERE id = ? AND user_id = ?
                    """,
                    (session_id, user_id)
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"세션 조회 실패: {e}")
            return None
    
    def update_session(self, session_id: str, user_id: int, **kwargs) -> bool:
        """세션 업데이트"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # 업데이트할 필드들 구성
                update_fields = []
                update_values = []
                
                for field, value in kwargs.items():
                    if field in ['topic', 'status', 'completed_at', 'session_data', 'updated_at']:
                        update_fields.append(f"{field} = ?")
                        update_values.append(value)
                
                if not update_fields:
                    # updated_at은 항상 업데이트
                    update_fields.append("updated_at = ?")
                    update_values.append(datetime.now().isoformat())
                elif 'updated_at' not in kwargs:
                    # updated_at이 명시적으로 전달되지 않았으면 추가
                    update_fields.append("updated_at = ?")
                    update_values.append(datetime.now().isoformat())
                
                update_values.extend([session_id, user_id])
                
                query = f"""
                    UPDATE brainstorming_sessions
                    SET {', '.join(update_fields)}
                    WHERE id = ? AND user_id = ?
                """
                
                cursor.execute(query, update_values)
                return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"세션 업데이트 실패: {e}")
            return False
    
    def delete_session(self, session_id: str, user_id: int) -> bool:
        """세션 삭제 (관련 채팅 히스토리와 세션 상태도 함께 삭제)"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # 트랜잭션 시작
                cursor.execute("BEGIN")
                
                try:
                    # 먼저 세션 소유권 확인
                    cursor.execute(
                        "SELECT id FROM brainstorming_sessions WHERE id = ? AND user_id = ?",
                        (session_id, user_id)
                    )
                    if not cursor.fetchone():
                        logger.warning(f"삭제할 세션이 없음: {session_id} (사용자: {user_id})")
                        cursor.execute("ROLLBACK")
                        return False
                    
                    # 1. 채팅 히스토리 삭제
                    cursor.execute(
                        "DELETE FROM chat_history WHERE session_id = ? AND user_id = ?",
                        (session_id, user_id)
                    )
                    chat_deleted_count = cursor.rowcount
                    
                    # 2. 세션 상태 삭제
                    cursor.execute(
                        "DELETE FROM session_states WHERE session_id = ?",
                        (session_id,)
                    )
                    state_deleted_count = cursor.rowcount
                    
                    # 3. 브레인스토밍 세션 삭제
                    cursor.execute(
                        "DELETE FROM brainstorming_sessions WHERE id = ? AND user_id = ?",
                        (session_id, user_id)
                    )
                    session_deleted_count = cursor.rowcount
                    
                    # 트랜잭션 커밋
                    cursor.execute("COMMIT")
                    
                    logger.info(f"세션 삭제 완료: {session_id} (채팅: {chat_deleted_count}개, 상태: {state_deleted_count}개, 세션: {session_deleted_count}개)")
                    return True
                    
                except Exception as e:
                    # 오류 발생 시 롤백
                    cursor.execute("ROLLBACK")
                    raise e
                    
        except Exception as e:
            logger.error(f"세션 삭제 실패: {e}")
            return False
    
    def get_user_sessions(self, user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        """사용자의 모든 세션 조회"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT id, topic, status, created_at, updated_at, completed_at
                    FROM brainstorming_sessions
                    WHERE user_id = ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (user_id, limit)
                )
                
                sessions = []
                for row in cursor.fetchall():
                    sessions.append(dict(row))
                
                return sessions
                
        except Exception as e:
            logger.error(f"사용자 세션 목록 조회 실패: {e}")
            return []


class SessionState:
    """세션 상태 모델"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def save_state(self, session_id: str, state_data: Dict[str, Any]) -> bool:
        """세션 상태 저장"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # 상태 데이터를 JSON으로 직렬화
                state_json = json.dumps(state_data, default=str)
                
                cursor.execute(
                    """
                    INSERT OR REPLACE INTO session_states (session_id, state_data, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (session_id, state_json, datetime.now().isoformat())
                )
                
                logger.info(f"세션 상태 저장 완료: {session_id}")
                return True
                
        except Exception as e:
            logger.error(f"세션 상태 저장 실패: {e}")
            return False
    
    def load_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """세션 상태 로드"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT state_data FROM session_states WHERE session_id = ?",
                    (session_id,)
                )
                row = cursor.fetchone()
                
                if row and row['state_data']:
                    return json.loads(row['state_data'])
                
                return None
                
        except Exception as e:
            logger.error(f"세션 상태 로드 실패: {e}")
            return None
    
    def delete_state(self, session_id: str) -> bool:
        """세션 상태 삭제"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM session_states WHERE session_id = ?",
                    (session_id,)
                )
                
                if cursor.rowcount > 0:
                    logger.info(f"세션 상태 삭제 완료: {session_id}")
                    return True
                else:
                    logger.warning(f"삭제할 세션 상태가 없음: {session_id}")
                    return False
                    
        except Exception as e:
            logger.error(f"세션 상태 삭제 실패: {e}")
            return False


class UserSettings:
    """사용자 설정 모델"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def save_setting(self, user_id: int, setting_key: str, setting_value: str) -> bool:
        """
        사용자 설정 저장
        
        Args:
            user_id: 사용자 ID
            setting_key: 설정 키
            setting_value: 설정 값
            
        Returns:
            bool: 저장 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute(
                    """
                    INSERT OR REPLACE INTO user_settings
                    (user_id, setting_key, setting_value, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (user_id, setting_key, setting_value, datetime.now().isoformat())
                )
                
                logger.info(f"사용자 설정 저장 완료: {setting_key} (사용자 ID: {user_id})")
                return True
                
        except Exception as e:
            logger.error(f"사용자 설정 저장 실패: {e}")
            return False
    
    def get_setting(self, user_id: int, setting_key: str, default_value: str = None) -> Optional[str]:
        """
        사용자 설정 조회
        
        Args:
            user_id: 사용자 ID
            setting_key: 설정 키
            default_value: 기본값
            
        Returns:
            Optional[str]: 설정 값 또는 기본값
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT setting_value FROM user_settings WHERE user_id = ? AND setting_key = ?",
                    (user_id, setting_key)
                )
                row = cursor.fetchone()
                
                if row and row['setting_value']:
                    return row['setting_value']
                
                return default_value
                
        except Exception as e:
            logger.error(f"사용자 설정 조회 실패: {e}")
            return default_value
    
    def get_all_settings(self, user_id: int) -> Dict[str, str]:
        """
        사용자의 모든 설정 조회
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            Dict[str, str]: 설정 키-값 딕셔너리
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT setting_key, setting_value FROM user_settings WHERE user_id = ?",
                    (user_id,)
                )
                rows = cursor.fetchall()
                
                settings = {}
                for row in rows:
                    settings[row['setting_key']] = row['setting_value']
                
                return settings
                
        except Exception as e:
            logger.error(f"사용자 설정 전체 조회 실패: {e}")
            return {}
    
    def delete_setting(self, user_id: int, setting_key: str) -> bool:
        """
        사용자 설정 삭제
        
        Args:
            user_id: 사용자 ID
            setting_key: 설정 키
            
        Returns:
            bool: 삭제 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM user_settings WHERE user_id = ? AND setting_key = ?",
                    (user_id, setting_key)
                )
                
                if cursor.rowcount > 0:
                    logger.info(f"사용자 설정 삭제 완료: {setting_key} (사용자 ID: {user_id})")
                    return True
                else:
                    logger.warning(f"삭제할 설정이 없음: {setting_key} (사용자 ID: {user_id})")
                    return False
                    
        except Exception as e:
            logger.error(f"사용자 설정 삭제 실패: {e}")
            return False


class ChatHistory:
    """대화 내역 모델"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def save_message(self, session_id: str, user_id: int, message_type: str,
                    message_content: str, message_data: Dict[str, Any] = None,
                    agent_type: str = None) -> bool:
        """
        대화 메시지 저장
        
        Args:
            session_id: 세션 ID
            user_id: 사용자 ID
            message_type: 메시지 타입 ('user' 또는 'assistant')
            message_content: 메시지 내용
            message_data: 추가 데이터 (생성된 아이디어, 융합 결과 등)
            agent_type: 에이전트 타입 ('supervisor', 'ideagen', 'ideafusion' 등)
            
        Returns:
            bool: 저장 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                message_data_json = json.dumps(message_data, default=str) if message_data else None
                
                cursor.execute(
                    """
                    INSERT INTO chat_history
                    (session_id, user_id, message_type, message_content, message_data, agent_type, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (session_id, user_id, message_type, message_content,
                     message_data_json, agent_type, datetime.now().isoformat())
                )
                
                logger.info(f"대화 메시지 저장 완료: {message_type} (세션: {session_id})")
                return True
                
        except Exception as e:
            logger.error(f"대화 메시지 저장 실패: {e}")
            return False
    
    def get_session_history(self, session_id: str, user_id: int) -> List[Dict[str, Any]]:
        """
        특정 세션의 대화 내역 조회
        
        Args:
            session_id: 세션 ID
            user_id: 사용자 ID
            
        Returns:
            List[Dict[str, Any]]: 대화 메시지 리스트
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT message_type, message_content, message_data, agent_type, created_at
                    FROM chat_history
                    WHERE session_id = ? AND user_id = ?
                    ORDER BY created_at ASC
                    """,
                    (session_id, user_id)
                )
                
                messages = []
                for row in cursor.fetchall():
                    message_data = json.loads(row[2]) if row[2] else None
                    messages.append({
                        "message_type": row[0],  # API와 일치하는 키 이름
                        "message_content": row[1],  # API와 일치하는 키 이름
                        "message_data": message_data,  # API와 일치하는 키 이름
                        "agent_type": row[3],  # API와 일치하는 키 이름
                        "created_at": row[4],  # API와 일치하는 키 이름
                        # 기존 호환성을 위한 별칭
                        "type": row[0],
                        "content": row[1],
                        "data": message_data,
                        "agent": row[3],
                        "timestamp": row[4]
                    })
                
                return messages
                
        except Exception as e:
            logger.error(f"대화 내역 조회 실패: {e}")
            return []
    
    def get_user_sessions(self, user_id: int) -> List[Dict[str, Any]]:
        """
        사용자의 모든 브레인스토밍 세션 목록
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            List[Dict[str, Any]]: 세션 정보 리스트
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT DISTINCT session_id, MIN(created_at) as start_time,
                           MAX(created_at) as last_activity,
                           COUNT(*) as message_count
                    FROM chat_history
                    WHERE user_id = ?
                    GROUP BY session_id
                    ORDER BY last_activity DESC
                    """,
                    (user_id,)
                )
                
                sessions = []
                for row in cursor.fetchall():
                    sessions.append({
                        "session_id": row[0],
                        "start_time": row[1],
                        "last_activity": row[2],
                        "message_count": row[3]
                    })
                
                return sessions
                
        except Exception as e:
            logger.error(f"세션 목록 조회 실패: {e}")
            return []
    
    def delete_session_history(self, session_id: str, user_id: int) -> bool:
        """
        특정 세션의 대화 내역 삭제
        
        Args:
            session_id: 세션 ID
            user_id: 사용자 ID
            
        Returns:
            bool: 삭제 성공 여부
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM chat_history WHERE session_id = ? AND user_id = ?",
                    (session_id, user_id)
                )
                
                if cursor.rowcount > 0:
                    logger.info(f"대화 내역 삭제 완료: {session_id}")
                    return True
                else:
                    logger.warning(f"삭제할 대화 내역이 없음: {session_id}")
                    return False
                    
        except Exception as e:
            logger.error(f"대화 내역 삭제 실패: {e}")
            return False
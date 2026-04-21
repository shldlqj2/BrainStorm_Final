"""
파일 업로드 및 관리 유틸리티
Google Drive 서비스 계정 JSON 파일 업로드 처리
"""

import os
import json
import uuid
import logging
from typing import Dict, Any, Optional, Tuple
from werkzeug.utils import secure_filename
from werkzeug.datastructures import FileStorage

logger = logging.getLogger(__name__)

class FileManager:
    """파일 업로드 및 관리를 담당하는 클래스"""
    
    def __init__(self, upload_base_path: str = "uploads"):
        """
        FileManager 초기화
        
        Args:
            upload_base_path: 업로드 파일 기본 경로
        """
        self.upload_base_path = upload_base_path
        self.max_file_size = 5 * 1024 * 1024  # 5MB
        self.allowed_extensions = {'.json'}
        
        # 업로드 디렉토리 생성
        os.makedirs(self.upload_base_path, exist_ok=True)
    
    def get_user_upload_directory(self, user_id: int) -> str:
        """
        사용자별 업로드 디렉토리 경로 반환
        
        Args:
            user_id: 사용자 ID
            
        Returns:
            str: 사용자별 디렉토리 경로
        """
        user_dir = os.path.join(self.upload_base_path, f"user_{user_id}")
        os.makedirs(user_dir, exist_ok=True)
        return user_dir
    
    def validate_file(self, file: FileStorage) -> Tuple[bool, str]:
        """
        업로드된 파일 검증
        
        Args:
            file: 업로드된 파일
            
        Returns:
            Tuple[bool, str]: (검증 성공 여부, 에러 메시지)
        """
        if not file:
            return False, "파일이 선택되지 않았습니다."
        
        if not file.filename:
            return False, "파일명이 없습니다."
        
        # 파일 확장자 검증
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in self.allowed_extensions:
            return False, f"지원되지 않는 파일 형식입니다. 허용된 확장자: {', '.join(self.allowed_extensions)}"
        
        # 파일 크기 검증 (읽기 전에 체크하기 어려우므로 내용 읽은 후 검증)
        file.seek(0, 2)  # 파일 끝으로 이동
        file_size = file.tell()
        file.seek(0)  # 파일 시작으로 되돌리기
        
        if file_size > self.max_file_size:
            return False, f"파일 크기가 너무 큽니다. 최대 크기: {self.max_file_size // (1024*1024)}MB"
        
        if file_size == 0:
            return False, "빈 파일입니다."
        
        return True, ""
    
    def validate_json_content(self, file_content: bytes) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        JSON 파일 내용 검증
        
        Args:
            file_content: 파일 내용 (바이트)
            
        Returns:
            Tuple[bool, str, Optional[Dict]]: (검증 성공 여부, 메시지, 파싱된 JSON)
        """
        try:
            # JSON 파싱
            json_data = json.loads(file_content.decode('utf-8'))
            
            # Google 서비스 계정 JSON 파일 검증
            required_fields = ['type', 'project_id', 'private_key_id', 'private_key', 'client_email']
            missing_fields = [field for field in required_fields if field not in json_data]
            
            if missing_fields:
                return False, f"Google 서비스 계정 JSON 파일에 필수 필드가 누락되었습니다: {', '.join(missing_fields)}", None
            
            if json_data.get('type') != 'service_account':
                return False, "Google 서비스 계정 JSON 파일이 아닙니다.", None
            
            return True, "유효한 Google 서비스 계정 JSON 파일입니다.", json_data
            
        except json.JSONDecodeError as e:
            return False, f"JSON 파일 형식이 올바르지 않습니다: {str(e)}", None
        except UnicodeDecodeError:
            return False, "파일 인코딩이 올바르지 않습니다. UTF-8 형식의 파일을 업로드해주세요.", None
        except Exception as e:
            return False, f"파일 검증 중 오류가 발생했습니다: {str(e)}", None
    
    def save_service_account_file(self, user_id: int, file: FileStorage, service_name: str = "google_drive") -> Tuple[bool, str, Optional[str]]:
        """
        Google Drive 서비스 계정 JSON 파일 저장
        
        Args:
            user_id: 사용자 ID
            file: 업로드된 파일
            service_name: 서비스 이름
            
        Returns:
            Tuple[bool, str, Optional[str]]: (저장 성공 여부, 메시지, 저장된 파일 경로)
        """
        try:
            # 파일 검증
            is_valid, error_msg = self.validate_file(file)
            if not is_valid:
                return False, error_msg, None
            
            # 파일 내용 읽기
            file_content = file.read()
            file.seek(0)  # 파일 포인터 재설정
            
            # JSON 내용 검증
            is_json_valid, json_msg, json_data = self.validate_json_content(file_content)
            if not is_json_valid:
                return False, json_msg, None
            
            # 사용자 디렉토리 생성
            user_dir = self.get_user_upload_directory(user_id)
            
            # 안전한 파일명 생성
            original_filename = secure_filename(file.filename)
            file_uuid = str(uuid.uuid4())
            filename = f"{service_name}_{file_uuid}_{original_filename}"
            file_path = os.path.join(user_dir, filename)
            
            # 기존 파일 삭제 (동일한 서비스의 이전 파일)
            self._cleanup_old_service_files(user_dir, service_name)
            
            # 파일 저장
            with open(file_path, 'wb') as f:
                f.write(file_content)
            
            # 파일 권한 설정 (소유자만 읽기 가능)
            os.chmod(file_path, 0o600)
            
            logger.info(f"서비스 계정 파일 저장 완료: {file_path} (사용자 ID: {user_id})")
            
            return True, f"Google Drive 서비스 계정 파일이 성공적으로 업로드되었습니다.", file_path
            
        except Exception as e:
            logger.error(f"파일 저장 중 오류: {e}")
            return False, f"파일 저장 중 오류가 발생했습니다: {str(e)}", None
    
    def _cleanup_old_service_files(self, user_dir: str, service_name: str):
        """
        기존 서비스 파일들 정리
        
        Args:
            user_dir: 사용자 디렉토리
            service_name: 서비스 이름
        """
        try:
            for filename in os.listdir(user_dir):
                if filename.startswith(f"{service_name}_") and filename.endswith('.json'):
                    old_file_path = os.path.join(user_dir, filename)
                    os.remove(old_file_path)
                    logger.info(f"기존 서비스 파일 삭제: {old_file_path}")
        except Exception as e:
            logger.warning(f"기존 파일 정리 중 오류: {e}")
    
    def delete_service_file(self, file_path: str) -> bool:
        """
        서비스 파일 삭제
        
        Args:
            file_path: 삭제할 파일 경로
            
        Returns:
            bool: 삭제 성공 여부
        """
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"서비스 파일 삭제 완료: {file_path}")
                return True
            else:
                logger.warning(f"삭제할 파일이 존재하지 않음: {file_path}")
                return False
        except Exception as e:
            logger.error(f"파일 삭제 중 오류: {e}")
            return False
    
    def get_file_metadata(self, file_path: str) -> Dict[str, Any]:
        """
        파일 메타데이터 조회
        
        Args:
            file_path: 파일 경로
            
        Returns:
            Dict[str, Any]: 파일 메타데이터
        """
        try:
            if not os.path.exists(file_path):
                return {}
            
            stat = os.stat(file_path)
            return {
                "file_size": stat.st_size,
                "created_at": stat.st_ctime,
                "modified_at": stat.st_mtime,
                "file_name": os.path.basename(file_path)
            }
        except Exception as e:
            logger.error(f"파일 메타데이터 조회 중 오류: {e}")
            return {}
    
    def validate_service_account_file(self, file_path: str) -> Tuple[bool, str]:
        """
        저장된 서비스 계정 파일 유효성 검증
        
        Args:
            file_path: 파일 경로
            
        Returns:
            Tuple[bool, str]: (유효성, 메시지)
        """
        try:
            if not os.path.exists(file_path):
                return False, "파일이 존재하지 않습니다."
            
            with open(file_path, 'rb') as f:
                file_content = f.read()
            
            is_valid, message, _ = self.validate_json_content(file_content)
            return is_valid, message
            
        except Exception as e:
            return False, f"파일 검증 중 오류: {str(e)}"


# 전역 파일 매니저 인스턴스
file_manager = FileManager()
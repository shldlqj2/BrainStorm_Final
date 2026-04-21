"""
사용자 설정 관리 API 엔드포인트
"""

from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from typing import Dict, List, Any, Optional
import json
import logging
from datetime import datetime

from database.models import DatabaseManager, UserSettings, ApiKey
from database.init_db import DatabaseInitializer
from web.auth import get_current_user_unified, get_user_id_from_auth

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings", tags=["settings"])
security = HTTPBearer(auto_error=False)

@router.get("")
async def get_user_settings(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """현재 사용자의 모든 설정 조회"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        db_manager = DatabaseManager()
        user_settings = UserSettings(db_manager)
        api_key_manager = ApiKey(db_manager)
        
        # 일반 설정 조회
        settings = user_settings.get_all_settings(user_id)
        
        # API 키 정보 조회 (값은 마스킹)
        api_keys = api_key_manager.get_user_api_keys(user_id)
        masked_api_keys = {}
        for service, key in api_keys.items():
            if key:
                masked_api_keys[service] = f"{'*' * (len(key) - 8)}{key[-8:]}" if len(key) > 8 else "설정됨"
            else:
                masked_api_keys[service] = None
        
        # 기본 설정값 설정
        default_settings = {
            "language": "ko",
            "theme": "light",
            "default_idea_count": "10",
            "generation_style": "creative",
            "auto_save": "true",
            "notification_enabled": "true"
        }
        
        # 기본값과 병합
        for key, default_value in default_settings.items():
            if key not in settings:
                settings[key] = default_value
        
        return {
            "success": True,
            "settings": settings,
            "api_keys": masked_api_keys
        }
        
    except Exception as e:
        logger.error(f"설정 조회 오류: {e}")
        raise HTTPException(status_code=500, detail="설정 조회 중 오류가 발생했습니다")

@router.post("")
async def save_user_settings(request: Request, settings_data: Dict[str, Any], credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """사용자 설정 저장"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        db_manager = DatabaseManager()
        user_settings = UserSettings(db_manager)
        
        settings = settings_data.get("settings", {})
        
        # 각 설정을 개별적으로 저장
        saved_count = 0
        for key, value in settings.items():
            if user_settings.save_setting(user_id, key, str(value)):
                saved_count += 1
        
        return {
            "success": True,
            "message": f"{saved_count}개의 설정이 저장되었습니다",
            "saved_count": saved_count
        }
        
    except Exception as e:
        logger.error(f"설정 저장 오류: {e}")
        raise HTTPException(status_code=500, detail="설정 저장 중 오류가 발생했습니다")

@router.put("/api-keys")
async def update_api_keys(request: Request, api_data: Dict[str, Any], credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """API 키 업데이트"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        db_manager = DatabaseManager()
        api_key_manager = ApiKey(db_manager)
        
        api_keys = api_data.get("api_keys", {})
        
        # 각 API 키를 개별적으로 저장
        saved_count = 0
        for service_name, api_key in api_keys.items():
            if api_key and api_key.strip():  # 빈 값이 아닌 경우만 저장
                if api_key_manager.store_api_key(user_id, service_name, api_key.strip()):
                    saved_count += 1
        
        return {
            "success": True,
            "message": f"{saved_count}개의 API 키가 업데이트되었습니다",
            "saved_count": saved_count
        }
        
    except Exception as e:
        logger.error(f"API 키 업데이트 오류: {e}")
        raise HTTPException(status_code=500, detail="API 키 업데이트 중 오류가 발생했습니다")

@router.delete("/api-keys/{service_name}")
async def delete_api_key(request: Request, service_name: str, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """특정 서비스의 API 키 삭제"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        db_manager = DatabaseManager()
        api_key_manager = ApiKey(db_manager)
        
        if api_key_manager.delete_api_key(user_id, service_name):
            return {
                "success": True,
                "message": f"{service_name} API 키가 삭제되었습니다"
            }
        else:
            return {
                "success": False,
                "message": "삭제할 API 키를 찾을 수 없습니다"
            }
        
    except Exception as e:
        logger.error(f"API 키 삭제 오류: {e}")
        raise HTTPException(status_code=500, detail="API 키 삭제 중 오류가 발생했습니다")

@router.get("/profile")
async def get_user_profile(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """사용자 프로필 조회"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        db_manager = DatabaseManager()
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, username, email, created_at, last_login FROM users WHERE id = ?",
                (user_id,)
            )
            user_row = cursor.fetchone()
            
            if not user_row:
                raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
            
            # 브레인스토밍 세션 통계
            cursor.execute(
                "SELECT COUNT(*) FROM brainstorming_sessions WHERE user_id = ?",
                (user_id,)
            )
            session_count = cursor.fetchone()[0]
            
            # 최근 활동 조회
            cursor.execute(
                """
                SELECT created_at FROM brainstorming_sessions 
                WHERE user_id = ? 
                ORDER BY created_at DESC 
                LIMIT 1
                """,
                (user_id,)
            )
            last_session = cursor.fetchone()
            last_activity = last_session[0] if last_session else None
            
            return {
                "success": True,
                "profile": {
                    "id": user_row[0],
                    "username": user_row[1],
                    "email": user_row[2],
                    "created_at": user_row[3],
                    "last_login": user_row[4],
                    "session_count": session_count,
                    "last_activity": last_activity
                }
            }
        
    except Exception as e:
        logger.error(f"프로필 조회 오류: {e}")
        raise HTTPException(status_code=500, detail="프로필 조회 중 오류가 발생했습니다")

@router.put("/profile")
async def update_user_profile(request: Request, profile_data: Dict[str, Any], credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """사용자 프로필 업데이트"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        db_manager = DatabaseManager()
        
        username = profile_data.get("username")
        email = profile_data.get("email")
        
        if not username or not email:
            raise HTTPException(status_code=400, detail="사용자명과 이메일이 필요합니다")
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            
            # 중복 확인 (자신 제외)
            cursor.execute(
                "SELECT id FROM users WHERE (username = ? OR email = ?) AND id != ?",
                (username, email, user_id)
            )
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="이미 사용 중인 사용자명 또는 이메일입니다")
            
            # 프로필 업데이트
            cursor.execute(
                "UPDATE users SET username = ?, email = ?, updated_at = ? WHERE id = ?",
                (username, email, datetime.now().isoformat(), user_id)
            )
            
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
            
            return {
                "success": True,
                "message": "프로필이 업데이트되었습니다"
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"프로필 업데이트 오류: {e}")
        raise HTTPException(status_code=500, detail="프로필 업데이트 중 오류가 발생했습니다")

@router.put("/password")
async def change_password(request: Request, password_data: Dict[str, Any], credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """비밀번호 변경"""
    user_data = get_current_user_unified(request, credentials)
    user_id = get_user_id_from_auth(user_data)
    
    try:
        current_password = password_data.get("current_password")
        new_password = password_data.get("new_password")
        
        if not current_password or not new_password:
            raise HTTPException(status_code=400, detail="현재 비밀번호와 새 비밀번호가 필요합니다")
        
        if len(new_password) < 6:
            raise HTTPException(status_code=400, detail="새 비밀번호는 최소 6자 이상이어야 합니다")
        
        db_manager = DatabaseManager()
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            
            # 현재 비밀번호 확인
            cursor.execute(
                "SELECT password_hash, username FROM users WHERE id = ?",
                (user_id,)
            )
            user_row = cursor.fetchone()
            
            if not user_row:
                raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
            
            # 비밀번호 검증
            import hashlib
            current_hash = hashlib.sha256(current_password.encode()).hexdigest()
            if current_hash != user_row[0]:
                raise HTTPException(status_code=400, detail="현재 비밀번호가 올바르지 않습니다")
            
            # 새 비밀번호 해시 생성 및 업데이트
            new_hash = hashlib.sha256(new_password.encode()).hexdigest()
            cursor.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (new_hash, datetime.now().isoformat(), user_id)
            )
            
            return {
                "success": True,
                "message": "비밀번호가 변경되었습니다"
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"비밀번호 변경 오류: {e}")
        raise HTTPException(status_code=500, detail="비밀번호 변경 중 오류가 발생했습니다")
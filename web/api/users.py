"""
사용자 관리 및 API 키 관리 FastAPI 엔드포인트
User management and API key management FastAPI endpoints
"""

from fastapi import APIRouter, HTTPException, Depends, status, UploadFile, File, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict, Any
import logging
import os

from services.user_service import UserService, ApiKeyService, SecurityUtils
from database.models import DatabaseManager, ApiKey
from utils.file_manager import file_manager

logger = logging.getLogger(__name__)

# FastAPI 라우터 설정
router = APIRouter(prefix="/users", tags=["users"])
security = HTTPBearer()

# 서비스 인스턴스
user_service = UserService()
api_key_service = ApiKeyService()
db_manager = DatabaseManager()
api_key_model = ApiKey(db_manager)

# 전역 UserService 인스턴스 가져오기 함수
def get_user_service():
    from web.shared import user_service_instance
    return user_service_instance


# Pydantic 모델들
class UserRegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: Optional[str] = None


class UserLoginRequest(BaseModel):
    username: str
    password: Optional[str] = None


class ApiKeyRequest(BaseModel):
    service_name: str
    api_key: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    created_at: str


class ApiKeyResponse(BaseModel):
    service_name: str
    is_configured: bool
    last_used: Optional[str] = None


class SessionResponse(BaseModel):
    session_token: str
    user_info: UserResponse


class FileUploadResponse(BaseModel):
    success: bool
    message: str
    file_path: Optional[str] = None


class ServiceFileResponse(BaseModel):
    service_name: str
    is_configured: bool
    file_name: Optional[str] = None
    uploaded_at: Optional[str] = None


# 인증 의존성
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    """
    현재 로그인한 사용자 ID 반환
    
    Args:
        credentials: Bearer 토큰
        
    Returns:
        int: 사용자 ID
        
    Raises:
        HTTPException: 인증 실패 시
    """
    session_token = credentials.credentials
    user_id = user_service.validate_session(session_token)
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 세션입니다."
        )
    
    return user_id


# 쿠키 기반 인증 의존성
async def get_current_user_from_cookie(request: Request) -> int:
    """
    쿠키에서 현재 로그인한 사용자 ID 반환
    
    Args:
        request: FastAPI Request 객체
        
    Returns:
        int: 사용자 ID
        
    Raises:
        HTTPException: 인증 실패 시
    """
    from web.shared import user_service_instance
    
    # 쿠키에서 토큰 가져오기
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="인증 토큰이 없습니다."
        )
    
    # 세션 검증
    user_id = user_service_instance.validate_session(token)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 세션입니다."
        )
    
    return user_id


@router.post("/register", response_model=UserResponse)
async def register_user(request: UserRegisterRequest):
    """
    사용자 등록
    
    Args:
        request: 사용자 등록 요청
        
    Returns:
        UserResponse: 등록된 사용자 정보
        
    Raises:
        HTTPException: 등록 실패 시
    """
    try:
        # 입력값 sanitization
        username = SecurityUtils.sanitize_input(request.username)
        email = SecurityUtils.sanitize_input(request.email)
        
        if not username or not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="사용자명과 이메일은 필수입니다."
            )
        
        # 사용자 등록
        user_info = user_service.register_user(username, email, request.password)
        
        if not user_info:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="사용자 등록에 실패했습니다. 이미 등록된 이메일일 수 있습니다."
            )
        
        logger.info(f"새 사용자 등록: {username}")
        return UserResponse(**user_info)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"사용자 등록 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/login")
async def login_user(request: UserLoginRequest):
    """
    사용자 로그인
    
    Args:
        request: 로그인 요청
        
    Returns:
        JSONResponse: 세션 토큰과 사용자 정보 (쿠키 포함)
        
    Raises:
        HTTPException: 로그인 실패 시
    """
    try:
        # 전역 UserService 인스턴스 사용
        global_user_service = get_user_service()
        
        # 입력값 sanitization
        username = SecurityUtils.sanitize_input(request.username)
        
        if not username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="사용자명은 필수입니다."
            )
        
        # 사용자 인증
        user_info = global_user_service.authenticate_user(username, request.password)
        
        if not user_info:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="잘못된 사용자명 또는 비밀번호입니다."
            )
        
        # 세션 생성
        session_token = global_user_service.create_session(user_info["id"])
        
        logger.info(f"사용자 로그인: {username}")
        
        # JSON 응답 생성
        response_data = {
            "session_token": session_token,
            "user_info": user_info
        }
        
        # JSONResponse 생성하고 쿠키 설정
        response = JSONResponse(content=response_data)
        response.set_cookie(
            key="access_token",
            value=session_token,
            httponly=True,
            secure=False,  # 개발 환경에서는 False, 프로덕션에서는 True
            samesite="lax",
            max_age=30 * 24 * 60 * 60  # 30일
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"로그인 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/logout")
async def logout_user(current_user_id: int = Depends(get_current_user),
                     credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    사용자 로그아웃
    
    Args:
        current_user_id: 현재 사용자 ID
        credentials: Bearer 토큰
        
    Returns:
        dict: 로그아웃 결과
    """
    try:
        session_token = credentials.credentials
        success = user_service.end_session(session_token)
        
        if success:
            logger.info(f"사용자 로그아웃: 사용자 ID {current_user_id}")
            return {"message": "로그아웃이 완료되었습니다."}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="로그아웃에 실패했습니다."
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"로그아웃 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/logout-cookie")
async def logout_user_cookie(request: Request):
    """
    쿠키 기반 사용자 로그아웃
    
    Args:
        request: FastAPI Request 객체
        
    Returns:
        JSONResponse: 로그아웃 결과 (쿠키 삭제 포함)
    """
    try:
        from web.shared import user_service_instance
        from fastapi.responses import JSONResponse
        
        # 쿠키에서 토큰 가져오기
        token = request.cookies.get("access_token")
        if not token:
            # 토큰이 없어도 쿠키 삭제 응답 반환
            response = JSONResponse(content={"message": "로그아웃이 완료되었습니다.", "success": True})
            response.delete_cookie("access_token")
            return response
        
        # 세션 검증 및 사용자 ID 가져오기
        user_data = user_service_instance.validate_session(token)
        if user_data:
            # 세션 종료
            user_service_instance.end_session(token)
            logger.info(f"쿠키 기반 로그아웃 완료: 사용자 ID {user_data}")
        
        # 성공 응답과 함께 쿠키 삭제
        response = JSONResponse(content={"message": "로그아웃이 완료되었습니다.", "success": True})
        response.delete_cookie(
            key="access_token",
            httponly=True,
            secure=False,  # 개발 환경에서는 False, 프로덕션에서는 True
            samesite="lax"
        )
        
        return response
            
    except Exception as e:
        logger.error(f"쿠키 기반 로그아웃 오류: {e}")
        # 에러가 발생해도 쿠키는 삭제
        response = JSONResponse(
            content={"message": "로그아웃이 완료되었습니다.", "success": True},
            status_code=200
        )
        response.delete_cookie("access_token")
        return response


@router.get("/profile", response_model=UserResponse)
async def get_user_profile(request: Request,
                          current_user_id: int = Depends(get_current_user_from_cookie)):
    """
    사용자 프로필 조회 (쿠키 기반 인증)
    
    Args:
        request: FastAPI Request 객체
        current_user_id: 현재 사용자 ID
        
    Returns:
        UserResponse: 사용자 정보
        
    Raises:
        HTTPException: 조회 실패 시
    """
    try:
        from web.shared import user_service_instance
        
        user_info = user_service_instance.get_user_info(current_user_id)
        
        if not user_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="사용자를 찾을 수 없습니다."
            )
        
        return UserResponse(**user_info)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"프로필 조회 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/api-keys")
async def store_api_key(request_data: ApiKeyRequest,
                       request: Request,
                       current_user_id: int = Depends(get_current_user_from_cookie)):
    """
    API 키 저장
    
    Args:
        request: API 키 저장 요청
        current_user_id: 현재 사용자 ID
        
    Returns:
        dict: 저장 결과
        
    Raises:
        HTTPException: 저장 실패 시
    """
    try:
        # 입력값 sanitization
        service_name = SecurityUtils.sanitize_input(request_data.service_name)
        api_key = SecurityUtils.sanitize_input(request_data.api_key)
        
        if not service_name or not api_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="서비스명과 API 키는 필수입니다."
            )
        
        # API 키 저장
        success = api_key_service.store_api_key(current_user_id, service_name, api_key)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="API 키 저장에 실패했습니다. 지원되지 않는 서비스이거나 잘못된 형식일 수 있습니다."
            )
        
        logger.info(f"API 키 저장: 사용자 ID {current_user_id}, 서비스 {service_name}")
        return {"message": f"{service_name} API 키가 성공적으로 저장되었습니다."}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"API 키 저장 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.get("/api-keys", response_model=List[ApiKeyResponse])
async def get_api_keys(request: Request,
                      current_user_id: int = Depends(get_current_user_from_cookie)):
    """
    사용자의 API 키 목록 조회
    
    Args:
        current_user_id: 현재 사용자 ID
        
    Returns:
        List[ApiKeyResponse]: API 키 상태 목록
    """
    try:
        configured_services = api_key_service.get_configured_services(current_user_id)
        supported_services = api_key_service.get_supported_services()
        
        api_key_responses = []
        
        # 지원되는 모든 서비스에 대해 상태 확인
        for service in supported_services:
            service_name = service["service_name"]
            is_configured = any(s["service_name"] == service_name for s in configured_services)
            
            api_key_responses.append(ApiKeyResponse(
                service_name=service_name,
                is_configured=is_configured
            ))
        
        return api_key_responses
        
    except Exception as e:
        logger.error(f"API 키 목록 조회 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.delete("/api-keys/{service_name}")
async def delete_api_key(service_name: str,
                        request: Request,
                        current_user_id: int = Depends(get_current_user_from_cookie)):
    """
    API 키 삭제
    
    Args:
        service_name: 서비스명
        current_user_id: 현재 사용자 ID
        
    Returns:
        dict: 삭제 결과
        
    Raises:
        HTTPException: 삭제 실패 시
    """
    try:
        # 입력값 sanitization
        service_name = SecurityUtils.sanitize_input(service_name)
        
        if not service_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="서비스명은 필수입니다."
            )
        
        # API 키 삭제
        success = api_key_service.delete_api_key(current_user_id, service_name)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="삭제할 API 키를 찾을 수 없습니다."
            )
        
        logger.info(f"API 키 삭제: 사용자 ID {current_user_id}, 서비스 {service_name}")
        return {"message": f"{service_name} API 키가 성공적으로 삭제되었습니다."}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"API 키 삭제 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/api-keys/{service_name}/test")
async def test_api_key(service_name: str,
                      request: Request,
                      current_user_id: int = Depends(get_current_user_from_cookie)):
    """
    API 키 테스트
    
    Args:
        service_name: 서비스명
        current_user_id: 현재 사용자 ID
        
    Returns:
        dict: 테스트 결과
    """
    try:
        # 입력값 sanitization
        service_name = SecurityUtils.sanitize_input(service_name)
        
        if not service_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="서비스명은 필수입니다."
            )
        
        # API 키 테스트
        test_result = api_key_service.test_api_key(current_user_id, service_name)
        
        if test_result["success"]:
            return {"message": test_result.get("message", "API 키가 유효합니다.")}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=test_result.get("error", "API 키 테스트에 실패했습니다.")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"API 키 테스트 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/upload-gdrive-credentials", response_model=FileUploadResponse)
async def upload_google_drive_credentials(
    request: Request,
    current_user_id: int = Depends(get_current_user_from_cookie),
    file: UploadFile = File(...)
):
    """
    Google Drive 서비스 계정 JSON 파일 업로드
    
    Args:
        current_user_id: 현재 사용자 ID
        file: 업로드할 JSON 파일
        
    Returns:
        FileUploadResponse: 업로드 결과
        
    Raises:
        HTTPException: 업로드 실패 시
    """
    try:
        # 파일 업로드 및 저장
        success, message, file_path = file_manager.save_service_account_file(
            current_user_id, file, "google_drive"
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=message
            )
        
        # 데이터베이스에 파일 경로 저장
        file_metadata = file_manager.get_file_metadata(file_path)
        file_metadata["original_filename"] = file.filename
        
        db_success = api_key_model.store_service_file(
            current_user_id, "google_drive", file_path, file_metadata
        )
        
        if not db_success:
            # 파일 저장은 성공했지만 DB 저장 실패시 파일 삭제
            file_manager.delete_service_file(file_path)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="데이터베이스 저장 중 오류가 발생했습니다."
            )
        
        logger.info(f"Google Drive 서비스 계정 파일 업로드 완료: 사용자 ID {current_user_id}")
        
        return FileUploadResponse(
            success=True,
            message=message,
            file_path=file_path
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"파일 업로드 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.get("/service-files", response_model=List[ServiceFileResponse])
async def get_service_files(request: Request,
                           current_user_id: int = Depends(get_current_user_from_cookie)):
    """
    사용자의 서비스 파일 목록 조회 (쿠키 기반 인증)
    
    Args:
        request: FastAPI Request 객체
        current_user_id: 현재 사용자 ID
        
    Returns:
        List[ServiceFileResponse]: 서비스 파일 상태 목록
    """
    try:
        service_files = []
        
        # Google Drive 서비스 파일 확인
        google_drive_path = api_key_model.get_service_file_path(current_user_id, "google_drive")
        google_drive_metadata = api_key_model.get_service_file_metadata(current_user_id, "google_drive")
        
        service_files.append(ServiceFileResponse(
            service_name="google_drive",
            is_configured=google_drive_path is not None and os.path.exists(google_drive_path) if google_drive_path else False,
            file_name=google_drive_metadata.get("original_filename") if google_drive_metadata else None,
            uploaded_at=google_drive_metadata.get("created_at") if google_drive_metadata else None
        ))
        
        return service_files
        
    except Exception as e:
        logger.error(f"서비스 파일 목록 조회 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.delete("/service-files/{service_name}")
async def delete_service_file(
    service_name: str,
    request: Request,
    current_user_id: int = Depends(get_current_user_from_cookie)
):
    """
    서비스 파일 삭제
    
    Args:
        service_name: 서비스명
        current_user_id: 현재 사용자 ID
        
    Returns:
        dict: 삭제 결과
        
    Raises:
        HTTPException: 삭제 실패 시
    """
    try:
        # 입력값 sanitization
        service_name = SecurityUtils.sanitize_input(service_name)
        
        if not service_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="서비스명은 필수입니다."
            )
        
        # 파일 경로 조회
        file_path = api_key_model.get_service_file_path(current_user_id, service_name)
        
        if not file_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="삭제할 서비스 파일을 찾을 수 없습니다."
            )
        
        # 실제 파일 삭제
        file_manager.delete_service_file(file_path)
        
        # 데이터베이스에서 삭제
        success = api_key_model.delete_service_file(current_user_id, service_name)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="삭제할 서비스 파일을 찾을 수 없습니다."
            )
        
        logger.info(f"서비스 파일 삭제: 사용자 ID {current_user_id}, 서비스 {service_name}")
        return {"message": f"{service_name} 서비스 파일이 성공적으로 삭제되었습니다."}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"서비스 파일 삭제 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.post("/service-files/{service_name}/test")
async def test_service_file(
    service_name: str,
    request: Request,
    current_user_id: int = Depends(get_current_user_from_cookie)
):
    """
    서비스 파일 테스트
    
    Args:
        service_name: 서비스명
        current_user_id: 현재 사용자 ID
        
    Returns:
        dict: 테스트 결과
    """
    try:
        # 입력값 sanitization
        service_name = SecurityUtils.sanitize_input(service_name)
        
        if not service_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="서비스명은 필수입니다."
            )
        
        # 파일 경로 조회
        file_path = api_key_model.get_service_file_path(current_user_id, service_name)
        
        if not file_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="테스트할 서비스 파일을 찾을 수 없습니다."
            )
        
        # 파일 유효성 검증
        is_valid, message = file_manager.validate_service_account_file(file_path)
        
        if is_valid:
            return {"message": "서비스 파일이 유효합니다."}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"서비스 파일이 유효하지 않습니다: {message}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"서비스 파일 테스트 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.get("/check-email")
async def check_email_availability(email: str):
    """
    이메일 중복 검사
    
    Args:
        email: 검사할 이메일 주소
        
    Returns:
        dict: 이메일 사용 가능 여부
    """
    try:
        # 입력값 sanitization
        email = SecurityUtils.sanitize_input(email)
        
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="이메일 주소는 필수입니다."
            )
        
        # 이메일 형식 검증
        import re
        email_pattern = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not re.match(email_pattern, email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="올바른 이메일 형식이 아닙니다."
            )
        
        # 중복 검사
        user_info = user_service.user_model.get_user_by_email(email)
        
        return {
            "email": email,
            "available": user_info is None,
            "message": "사용 가능한 이메일입니다." if user_info is None else "이미 등록된 이메일입니다."
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"이메일 중복 검사 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )


@router.get("/services")
async def get_supported_services():
    """
    지원되는 서비스 목록 조회
    
    Returns:
        dict: 지원되는 서비스 목록
    """
    try:
        services = api_key_service.get_supported_services()
        return {"services": services}
        
    except Exception as e:
        logger.error(f"서비스 목록 조회 오류: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="서버 오류가 발생했습니다."
        )
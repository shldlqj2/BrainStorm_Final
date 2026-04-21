"""
FastAPI 메인 애플리케이션 - BrainStorm
"""

from fastapi import FastAPI, HTTPException, Depends, Request, Cookie
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import uvicorn
import logging
from typing import Optional, Dict, Any, List
import jwt
from datetime import datetime, timedelta
import os
import asyncio
import gc
import psutil

from database.init_db import DatabaseInitializer
from web.api.users import router as user_router
from web.api.brainstorm import router as brainstorm_router
from web.api.settings import router as settings_router
from utils.config import Config
from utils.logger import main_logger, activity_logger, performance_logger
from services.user_service import UserService
from web.shared import user_service_instance

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# JWT 설정
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-here")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

security = HTTPBearer(auto_error=False)

# 템플릿 설정
templates = Jinja2Templates(directory="web/templates")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """애플리케이션 생명주기 관리"""
    # 시작 시 데이터베이스 초기화
    logger.info("데이터베이스 초기화 중...")
    db_init = DatabaseInitializer()
    if not db_init.check_database_exists():
        db_init.initialize_database()
    else:
        db_init.migrate_database()
    logger.info("애플리케이션 시작됨")
    
    yield
    
    # 종료 시 정리 작업
    logger.info("애플리케이션 종료됨")

# FastAPI 앱 생성 - Azure Cloud 환경 최적화
app = FastAPI(
    title="BrainStorm",
    description="AI 브레인스토밍 플랫폼",
    version="1.0.0",
    lifespan=lifespan,
    middleware=[]  # 빈 미들웨어 리스트로 시작
)

# Azure Cloud 환경 최적화 설정
def optimize_for_azure():
    """Azure VM 환경 최적화"""
    # 가비지 컬렉션 최적화
    gc.set_threshold(700, 10, 10)
    
    # 메모리 사용량 모니터링
    try:
        process = psutil.Process()
        memory_info = process.memory_info()
        logger.info(f"💾 메모리 사용량: {memory_info.rss / 1024 / 1024:.2f} MB")
    except Exception as e:
        logger.warning(f"메모리 모니터링 실패: {e}")
    
    # 환경별 설정
    if os.getenv('CLOUD_ENVIRONMENT') == 'azure':
        # Azure 특화 설정
        os.environ['PYTHONHASHSEED'] = '0'
        os.environ['TOKENIZERS_PARALLELISM'] = 'false'
        logger.info("🌐 Azure 클라우드 환경 최적화 완료")

# 최적화 실행
optimize_for_azure()

# 성능 최적화 미들웨어 추가
app.add_middleware(GZipMiddleware, minimum_size=1000)

# 정적 파일 서빙
app.mount("/static", StaticFiles(directory="web/static"), name="static")

# JWT 토큰 생성
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# 세션 토큰 검증 (optional)
def get_current_user_optional(request: Request):
    """선택적 사용자 인증 (쿠키에서 세션 토큰 확인)"""
    token = request.cookies.get("access_token")
    logger.info(f"쿠키에서 토큰 확인: {token is not None}")
    if not token:
        logger.info("토큰이 없습니다.")
        return None
    
    try:
        user_id = user_service_instance.validate_session(token)
        logger.info(f"세션 검증 결과: user_id={user_id}")
        return user_id
    except Exception as e:
        logger.error(f"세션 검증 오류: {e}")
        return None

# 세션 토큰 검증 (required)
def get_current_user(request: Request):
    """필수 사용자 인증"""
    user_id = get_current_user_optional(request)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user_id

# 라우터 등록
app.include_router(user_router, prefix="/api")
app.include_router(brainstorm_router, prefix="/api")
app.include_router(settings_router, prefix="/api")

# Azure 환경 고려한 CORS 설정 개선
try:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 프로덕션에서는 특정 도메인으로 제한
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"]
    )
    logger.info("✅ CORS 미들웨어 설정 완료 (Azure 최적화)")
except Exception as e:
    logger.error(f"❌ CORS 미들웨어 설정 오류: {e}")

# 타임아웃 및 성능 최적화 미들웨어
@app.middleware("http")
async def timeout_middleware(request: Request, call_next):
    """Azure Cloud 환경에 맞는 타임아웃 미들웨어"""
    try:
        # 브레인스토밍 요청에 대해 더 긴 타임아웃 설정
        if "/api/brainstorm/chat" in str(request.url):
            timeout = 300  # 5분
        elif "/api/brainstorm/documentation" in str(request.url):
            timeout = 180  # 3분
        else:
            timeout = 60   # 1분
            
        return await asyncio.wait_for(call_next(request), timeout=timeout)
    except asyncio.TimeoutError:
        logger.error(f"⏰ 요청 타임아웃 발생: {request.url}")
        return JSONResponse(
            status_code=408,
            content={
                "detail": "요청 처리 시간이 초과되었습니다. 잠시 후 다시 시도해주세요.",
                "timeout_seconds": timeout,
                "suggestion": "네트워크 상태를 확인하고 다시 시도해주세요."
            }
        )
    except Exception as e:
        logger.error(f"❌ 미들웨어 처리 오류: {e}")
        return JSONResponse(
            status_code=500,
            content={"detail": "서버 처리 중 오류가 발생했습니다."}
        )

# 웹 페이지 라우트들
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """메인 페이지"""
    user_id = get_current_user_optional(request)
    return templates.TemplateResponse("main.html", {
        "request": request,
        "user": user_id
    })

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """로그인 페이지"""
    user_id = get_current_user_optional(request)
    if user_id:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    """회원가입 페이지"""
    user_id = get_current_user_optional(request)
    if user_id:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("register.html", {"request": request})

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """대시보드 페이지"""
    user_id = get_current_user(request)
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user_id": user_id
    })

@app.get("/chat", response_class=HTMLResponse)
async def chat_new(request: Request):
    """새 브레인스토밍 세션 페이지"""
    user_id = get_current_user(request)
    return templates.TemplateResponse("chat.html", {
        "request": request,
        "user_id": user_id
    })

@app.get("/chat/{session_id}", response_class=HTMLResponse)
async def chat_session(request: Request, session_id: int):
    """기존 브레인스토밍 세션 페이지"""
    user_id = get_current_user(request)
    return templates.TemplateResponse("chat.html", {
        "request": request,
        "user_id": user_id,
        "session_id": session_id
    })

@app.get("/sessions", response_class=HTMLResponse)
async def sessions_page(request: Request):
    """세션 목록 페이지"""
    user_id = get_current_user(request)
    return templates.TemplateResponse("sessions.html", {
        "request": request,
        "user_id": user_id
    })

@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """설정 페이지"""
    user_id = get_current_user(request)
    return templates.TemplateResponse("settings.html", {
        "request": request,
        "user_id": user_id,
        "title": "설정"
    })

# API 엔드포인트들 (브레인스토밍 관련)
@app.get("/api/dashboard")
async def get_dashboard_data(request: Request):
    """대시보드 데이터 조회"""
    user_id = get_current_user(request)
    
    try:
        # 데이터베이스에서 사용자 통계 조회
        from database.models import DatabaseManager
        db_manager = DatabaseManager()
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            
            # 총 세션 수
            cursor.execute('SELECT COUNT(*) FROM brainstorm_sessions WHERE user_id = ?', (user_id,))
            total_sessions = cursor.fetchone()[0]
            
            # 총 아이디어 수 (대략적 계산)
            cursor.execute('''
                SELECT COUNT(*) * 3 FROM brainstorm_sessions WHERE user_id = ?
            ''', (user_id,))
            total_ideas = cursor.fetchone()[0]
            
            # 최근 세션들
            cursor.execute('''
                SELECT session_id, topic, created_at, updated_at
                FROM brainstorm_sessions
                WHERE user_id = ?
                ORDER BY updated_at DESC
                LIMIT 5
            ''', (user_id,))
            
            recent_sessions = []
            for row in cursor.fetchall():
                recent_sessions.append({
                    "id": row[0],
                    "topic": row[1],
                    "created_at": row[2],
                    "updated_at": row[3]
                })
        
        activity_logger.log_user_action(user_id, "dashboard_viewed")
        
        return {
            "total_sessions": total_sessions,
            "total_ideas": total_ideas,
            "recent_sessions": recent_sessions
        }
        
    except Exception as e:
        main_logger.error("대시보드 데이터 조회 오류", error=e, user_id=user_id)
        return {
            "total_sessions": 0,
            "total_ideas": 0,
            "recent_sessions": []
        }

@app.get("/api/api-keys")
async def get_api_keys(request: Request):
    """API 키 상태 조회"""
    user_id = get_current_user(request)
    
    try:
        # MCP 매니저를 통해 API 키 상태 확인
        from agents.documentation_agent import DocumentationAgent
        config = Config()
        doc_agent = DocumentationAgent(config)
        
        status = doc_agent.get_api_key_status(user_id)
        return status
        
    except Exception as e:
        main_logger.error("API 키 상태 조회 오류", error=e, user_id=user_id)
        return {
            "notion": False,
            "google_docs": False
        }

@app.post("/api/api-keys")
async def save_api_key(request: Request, key_data: dict):
    """API 키 저장"""
    user_id = get_current_user(request)
    service = key_data.get("service")
    api_key = key_data.get("api_key")
    
    try:
        # MCP 매니저를 통해 API 키 저장
        from mcp_integration.mcp_client import get_mcp_manager
        
        mcp_manager = get_mcp_manager(user_id)
        success = mcp_manager.save_api_key(service, api_key)
        
        if success:
            activity_logger.log_user_action(
                user_id,
                "api_key_saved",
                {"service": service}
            )
            return {"message": "API 키가 저장되었습니다."}
        else:
            raise Exception("API 키 저장 실패")
            
    except Exception as e:
        main_logger.error("API 키 저장 오류", error=e, user_id=user_id)
        raise HTTPException(status_code=500, detail="API 키 저장 중 오류가 발생했습니다.")

@app.get("/health")
async def health_check():
    """헬스 체크 엔드포인트"""
    return {"status": "healthy", "timestamp": datetime.utcnow()}

if __name__ == "__main__":
    # Azure VM 환경에 최적화된 서버 설정
    uvicorn.run(
        "web.app:app",
        host="0.0.0.0",
        port=8000,
        # 클라우드 환경 최적화 설정
        workers=1,  # Azure VM 리소스에 맞게 조정
        timeout_keep_alive=75,
        timeout_graceful_shutdown=30,
        access_log=True,
        # HTTP 설정 최적화
        loop="asyncio",
        http="h11",
        # 웹소켓 지원
        ws_ping_interval=20,
        ws_ping_timeout=10,
        reload=True,
        log_level="info"
    )
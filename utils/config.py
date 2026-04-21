"""
멀티에이전트 브레인스토밍 시스템 설정
"""

import os
from dotenv import load_dotenv
from typing import Dict, Any

# .env 파일 로드
load_dotenv()

class Config:
    """시스템 설정 클래스"""
    
    # Google Cloud 설정
    GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "./VertexAI_Secret.json")
    PROJECT_ID = os.getenv("PROJECT_ID", "langchain-api-459312")
    LOCATION = os.getenv("LOCATION", "global")  # Gemini 2.5 Pro Preview는 global location에서만 사용 가능
    
    # 모델 설정
    MODEL_NAME = os.getenv("MODEL_NAME", "gemini-2.5-pro-preview-06-05") # Gemini 2.5 Pro Preview로 업그레이드
    TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))
    MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "8192"))
    
    # 브레인스토밍 세션 설정
    MAX_IDEAS_PER_AGENT = int(os.getenv("MAX_IDEAS_PER_AGENT", "5"))
    SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", "60"))
    ENABLE_MEMORY = os.getenv("ENABLE_MEMORY", "true").lower() == "true"
    MAX_FUSED_IDEAS_PER_RUN = int(os.getenv("MAX_FUSED_IDEAS_PER_RUN", "3")) # 아이디어 융합 시 생성할 최대 아이디어 수
    
    # 품질 관리 설정
    MIN_IDEAS_THRESHOLD = int(os.getenv("MIN_IDEAS_THRESHOLD", "3"))
    QUALITY_CHECK_ENABLED = os.getenv("QUALITY_CHECK_ENABLED", "true").lower() == "true"
    
    # 개발 설정
    DEBUG_MODE = os.getenv("DEBUG_MODE", "false").lower() == "true"
    DEVELOPMENT_MODE = os.getenv("DEVELOPMENT_MODE", "true").lower() == "true"
    
    # 로깅 설정
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", "logs/brainstorm.log")
    
    # Phase 2 - 웹 서버 설정
    API_HOST = os.getenv("API_HOST", "0.0.0.0")
    API_PORT = int(os.getenv("API_PORT", "8000"))
    ENABLE_WEB_INTERFACE = os.getenv("ENABLE_WEB_INTERFACE", "true").lower() == "true"
    
    # Phase 2 - MCP 설정
    ENABLE_MCP = os.getenv("ENABLE_MCP", "true").lower() == "true"
    MCP_MEMORY_BANK_ENABLED = os.getenv("MCP_MEMORY_BANK_ENABLED", "true").lower() == "true"
    MCP_KNOWLEDGE_GRAPH_ENABLED = os.getenv("MCP_KNOWLEDGE_GRAPH_ENABLED", "false").lower() == "true"
    MCP_GOOGLE_DOCS_ENABLED = os.getenv("MCP_GOOGLE_DOCS_ENABLED", "false").lower() == "true"
    
    # Phase 2 - 시각화 설정
    ENABLE_VISUALIZATION = os.getenv("ENABLE_VISUALIZATION", "true").lower() == "true"
    MINDMAP_AUTO_GENERATE = os.getenv("MINDMAP_AUTO_GENERATE", "true").lower() == "true"
    ANALYTICS_ENABLED = os.getenv("ANALYTICS_ENABLED", "true").lower() == "true"
    
    # LangGraph 설정 추가
    LANGGRAPH_RECURSION_LIMIT = int(os.getenv("LANGGRAPH_RECURSION_LIMIT", "50"))
    LANGGRAPH_MAX_EXECUTION_TIME = int(os.getenv("LANGGRAPH_MAX_EXECUTION_TIME", "300"))
    LANGGRAPH_ENABLE_DEBUGGING = os.getenv("LANGGRAPH_ENABLE_DEBUGGING", "true").lower() == "true"
    
    # 데이터베이스 설정
    DATABASE_PATH = os.getenv("DATABASE_PATH", "database/brainstorm.db")
    DATABASE_BACKUP_DIR = os.getenv("DATABASE_BACKUP_DIR", "database/backups")
    DATABASE_AUTO_BACKUP = os.getenv("DATABASE_AUTO_BACKUP", "true").lower() == "true"
    
    # 암호화 설정
    ENCRYPTION_KEY_PATH = os.getenv("ENCRYPTION_KEY_PATH", "database/.encryption_key")
    API_KEY_ENCRYPTION_ENABLED = os.getenv("API_KEY_ENCRYPTION_ENABLED", "true").lower() == "true"
    
    # 사용자 세션 설정
    SESSION_TIMEOUT_HOURS = int(os.getenv("SESSION_TIMEOUT_HOURS", "24"))
    MAX_SESSIONS_PER_USER = int(os.getenv("MAX_SESSIONS_PER_USER", "5"))
    
    # API 키 관리 설정
    API_KEY_VALIDATION_ENABLED = os.getenv("API_KEY_VALIDATION_ENABLED", "true").lower() == "true"
    API_KEY_TEST_ON_SAVE = os.getenv("API_KEY_TEST_ON_SAVE", "false").lower() == "true"
    
    @classmethod
    def get_llm_config(cls) -> Dict[str, Any]:
        """LLM 설정 반환"""
        return {
            "model": cls.MODEL_NAME,
            "temperature": cls.TEMPERATURE,
            "max_output_tokens": cls.MAX_OUTPUT_TOKENS,
            "project": cls.PROJECT_ID,
            "location": cls.LOCATION
        }
    
    @classmethod
    def get_database_config(cls) -> Dict[str, Any]:
        """데이터베이스 설정 반환"""
        return {
            "path": cls.DATABASE_PATH,
            "backup_dir": cls.DATABASE_BACKUP_DIR,
            "auto_backup": cls.DATABASE_AUTO_BACKUP,
            "encryption_key_path": cls.ENCRYPTION_KEY_PATH,
            "encryption_enabled": cls.API_KEY_ENCRYPTION_ENABLED
        }
    
    @classmethod
    def validate_config(cls) -> bool:
        """설정 유효성 검사"""
        try:
            # 필수 파일 존재 확인
            if not os.path.exists(cls.GOOGLE_APPLICATION_CREDENTIALS):
                print(f"오류: Google 인증 파일을 찾을 수 없습니다: {cls.GOOGLE_APPLICATION_CREDENTIALS}")
                return False
            
            # 로그 디렉토리 생성
            os.makedirs(os.path.dirname(cls.LOG_FILE), exist_ok=True)
            
            # 데이터베이스 디렉토리 생성
            os.makedirs(os.path.dirname(cls.DATABASE_PATH), exist_ok=True)
            
            # 백업 디렉토리 생성
            if cls.DATABASE_AUTO_BACKUP:
                os.makedirs(cls.DATABASE_BACKUP_DIR, exist_ok=True)
            
            return True
        except Exception as e:
            print(f"설정 검증 중 오류 발생: {e}")
            return False
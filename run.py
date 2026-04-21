#!/usr/bin/env python3
"""
BrainStorm 웹 애플리케이션 실행 스크립트
"""

import sys
import os
import asyncio
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
sys.path.insert(0, str(Path(__file__).parent))

def main():
    """메인 실행 함수"""
    print("🧠 BrainStorm 웹 애플리케이션을 시작합니다...")
    
    try:
        # 환경 변수 설정
        os.environ.setdefault("PYTHONPATH", str(Path(__file__).parent))
        
        # 데이터베이스 초기화
        print("📊 데이터베이스 초기화 중...")
        from database.init_db import DatabaseInitializer
        
        db_init = DatabaseInitializer()
        if not db_init.check_database_exists():
            print("🔧 데이터베이스를 생성합니다...")
            db_init.initialize_database()
        else:
            print("✅ 데이터베이스가 이미 존재합니다.")
        
        # 로그 디렉토리 생성
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        print("📝 로그 디렉토리 준비 완료")
        
        # 웹 애플리케이션 시작
        print("🚀 웹 서버를 시작합니다...")
        print("📱 브라우저에서 http://localhost:8000 으로 접속하세요")
        print("🛑 종료하려면 Ctrl+C를 누르세요")
        
        import uvicorn
        
        uvicorn.run(
            "web.app:app",
            host="0.0.0.0",
            port=8000,
            reload=True,
            reload_dirs=["web", "agents", "workflows", "utils"],
            log_level="info"
        )
        
    except ImportError as e:
        print(f"❌ 필수 모듈이 설치되지 않았습니다: {e}")
        print("💡 다음 명령어로 의존성을 설치하세요:")
        print("pip install -r requirements.txt")
        sys.exit(1)
        
    except KeyboardInterrupt:
        print("\n🛑 서버가 종료되었습니다.")
        sys.exit(0)
        
    except Exception as e:
        print(f"❌ 애플리케이션 시작 중 오류 발생: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
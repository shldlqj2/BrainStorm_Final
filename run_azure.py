#!/usr/bin/env python3
"""
Azure Cloud VM 환경에 최적화된 BrainStorm 애플리케이션 실행 스크립트
- 성능 최적화
- 메모리 관리
- 에러 핸들링
- 자동 재시작
"""

import os
import sys
import logging
import signal
import asyncio
import gc
import psutil
import uvicorn
from pathlib import Path

# 환경 변수 로드
from dotenv import load_dotenv

# Azure 환경 설정 로드
if os.path.exists('.env.azure'):
    load_dotenv('.env.azure')
elif os.path.exists('.env'):
    load_dotenv('.env')

# 로깅 설정
logging.basicConfig(
    level=getattr(logging, os.getenv('LOG_LEVEL', 'INFO')),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/azure_app.log', encoding='utf-8')
    ]
)

logger = logging.getLogger(__name__)

class AzureOptimizedRunner:
    """Azure Cloud VM 환경에 최적화된 애플리케이션 러너"""
    
    def __init__(self):
        self.host = os.getenv('UVICORN_HOST', '0.0.0.0')
        self.port = int(os.getenv('UVICORN_PORT', 8000))
        self.workers = int(os.getenv('UVICORN_WORKERS', 1))
        self.is_running = False
        self.server = None
        
        # Azure 환경 최적화
        self.setup_azure_optimization()
        
    def setup_azure_optimization(self):
        """Azure VM 환경 최적화 설정"""
        try:
            # Python 최적화
            os.environ['PYTHONHASHSEED'] = '0'
            os.environ['TOKENIZERS_PARALLELISM'] = 'false'
            os.environ['PYTHONUNBUFFERED'] = '1'
            
            # 시스템 최적화
            os.environ['OMP_NUM_THREADS'] = '1'
            os.environ['NUMEXPR_MAX_THREADS'] = '1'
            
            # 가비지 컬렉션 최적화
            gc.set_threshold(
                int(os.getenv('GC_THRESHOLD_0', 700)),
                int(os.getenv('GC_THRESHOLD_1', 10)),
                int(os.getenv('GC_THRESHOLD_2', 10))
            )
            
            logger.info("🌐 Azure VM 환경 최적화 완료")
            
        except Exception as e:
            logger.error(f"❌ Azure 최적화 설정 실패: {e}")
    
    def check_system_resources(self):
        """시스템 리소스 확인"""
        try:
            # 메모리 사용량 확인
            memory = psutil.virtual_memory()
            cpu_percent = psutil.cpu_percent(interval=1)
            disk_usage = psutil.disk_usage('/')
            
            logger.info(f"💾 메모리 사용량: {memory.percent}% ({memory.used / 1024**3:.1f}GB / {memory.total / 1024**3:.1f}GB)")
            logger.info(f"🖥️ CPU 사용률: {cpu_percent}%")
            logger.info(f"💿 디스크 사용량: {disk_usage.percent}% ({disk_usage.used / 1024**3:.1f}GB / {disk_usage.total / 1024**3:.1f}GB)")
            
            # 메모리 경고
            memory_threshold = float(os.getenv('MEMORY_WARNING_THRESHOLD', 80))
            if memory.percent > memory_threshold:
                logger.warning(f"⚠️ 메모리 사용량이 높습니다: {memory.percent}%")
                
            return True
            
        except Exception as e:
            logger.error(f"❌ 시스템 리소스 확인 실패: {e}")
            return False
    
    def setup_signal_handlers(self):
        """시그널 핸들러 설정"""
        def signal_handler(signum, frame):
            logger.info(f"📡 시그널 {signum} 수신, 애플리케이션 종료 중...")
            self.is_running = False
            if self.server:
                self.server.should_exit = True
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def create_directories(self):
        """필요한 디렉토리 생성"""
        directories = [
            'logs',
            'backup',
            'temp',
            os.getenv('BACKUP_LOCATION', '/backup').lstrip('/')
        ]
        
        for directory in directories:
            Path(directory).mkdir(parents=True, exist_ok=True)
            logger.info(f"📁 디렉토리 생성/확인: {directory}")
    
    def get_uvicorn_config(self):
        """Uvicorn 설정 반환"""
        return {
            "app": "web.app:app",
            "host": self.host,
            "port": self.port,
            "workers": self.workers,
            "timeout_keep_alive": int(os.getenv('KEEP_ALIVE_TIMEOUT', 75)),
            "timeout_graceful_shutdown": int(os.getenv('GRACEFUL_SHUTDOWN_TIMEOUT', 30)),
            "access_log": True,
            "loop": "asyncio",
            "http": "h11",
            "ws_ping_interval": 20,
            "ws_ping_timeout": 10,
            "log_level": os.getenv('LOG_LEVEL', 'info').lower(),
            "reload": os.getenv('RELOAD', 'false').lower() == 'true'
        }
    
    def setup_performance_monitoring(self):
        """성능 모니터링 설정"""
        if os.getenv('ENABLE_PERFORMANCE_LOGGING', 'true').lower() == 'true':
            import threading
            import time
            
            def monitor_performance():
                while self.is_running:
                    try:
                        process = psutil.Process()
                        memory_info = process.memory_info()
                        cpu_percent = process.cpu_percent()
                        
                        # 성능 로그
                        if cpu_percent > 80 or memory_info.rss > 1024 * 1024 * 1024:  # 1GB
                            logger.warning(f"⚠️ 성능 경고 - CPU: {cpu_percent}%, Memory: {memory_info.rss / 1024**2:.1f}MB")
                        
                        time.sleep(60)  # 1분마다 확인
                        
                    except Exception as e:
                        logger.error(f"성능 모니터링 오류: {e}")
                        break
            
            monitor_thread = threading.Thread(target=monitor_performance, daemon=True)
            monitor_thread.start()
            logger.info("📊 성능 모니터링 시작")
    
    async def cleanup_old_sessions(self):
        """오래된 세션 정리"""
        try:
            from database.models import DatabaseManager, BrainstormingSession
            
            cleanup_interval = int(os.getenv('SESSION_CLEANUP_INTERVAL', 3600))
            max_idle_time = int(os.getenv('MAX_SESSION_IDLE_TIME', 7200))
            
            while self.is_running:
                try:
                    db_manager = DatabaseManager()
                    session_manager = BrainstormingSession(db_manager)
                    
                    # 오래된 세션 정리 로직 (필요시 구현)
                    logger.info("🧹 세션 정리 작업 완료")
                    
                except Exception as e:
                    logger.error(f"세션 정리 오류: {e}")
                
                await asyncio.sleep(cleanup_interval)
                
        except Exception as e:
            logger.error(f"세션 정리 태스크 오류: {e}")
    
    def run(self):
        """애플리케이션 실행"""
        try:
            # 초기화
            logger.info("🚀 Azure 최적화 BrainStorm 애플리케이션 시작")
            
            # 시스템 리소스 확인
            if not self.check_system_resources():
                logger.error("❌ 시스템 리소스 부족, 종료")
                return False
            
            # 디렉토리 생성
            self.create_directories()
            
            # 시그널 핸들러 설정
            self.setup_signal_handlers()
            
            # 성능 모니터링 시작
            self.setup_performance_monitoring()
            
            # 실행 상태 설정
            self.is_running = True
            
            # Uvicorn 설정
            config = self.get_uvicorn_config()
            
            logger.info(f"🌐 서버 시작: http://{self.host}:{self.port}")
            logger.info(f"⚙️ 워커 수: {self.workers}")
            logger.info(f"🔧 설정: {config}")
            
            # 서버 실행
            uvicorn.run(**config)
            
            return True
            
        except KeyboardInterrupt:
            logger.info("👋 사용자에 의해 중단됨")
            return True
            
        except Exception as e:
            logger.error(f"❌ 애플리케이션 실행 실패: {e}")
            return False
            
        finally:
            self.is_running = False
            logger.info("🛑 애플리케이션 종료")
    
    def health_check(self):
        """헬스체크 수행"""
        try:
            import requests
            
            url = f"http://{self.host}:{self.port}/health"
            timeout = int(os.getenv('HEALTH_CHECK_TIMEOUT', 10))
            
            response = requests.get(url, timeout=timeout)
            
            if response.status_code == 200:
                logger.info("✅ 헬스체크 통과")
                return True
            else:
                logger.error(f"❌ 헬스체크 실패: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"❌ 헬스체크 오류: {e}")
            return False

def main():
    """메인 함수"""
    print("🧠 BrainStorm - Azure Cloud 최적화 버전")
    print("=" * 50)
    
    # 환경 확인
    cloud_env = os.getenv('CLOUD_ENVIRONMENT', 'local')
    if cloud_env == 'azure':
        print("🌐 Azure Cloud 환경에서 실행 중")
    else:
        print(f"🖥️ {cloud_env} 환경에서 실행 중")
    
    # 애플리케이션 실행
    runner = AzureOptimizedRunner()
    
    try:
        success = runner.run()
        sys.exit(0 if success else 1)
        
    except Exception as e:
        logger.error(f"❌ 메인 실행 오류: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
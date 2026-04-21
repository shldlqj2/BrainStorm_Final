"""
데이터베이스 초기화 및 마이그레이션 스크립트
Database initialization and migration script
"""

import sqlite3
import os
import logging
from datetime import datetime
from typing import Optional
import argparse # argparse 모듈 추가

logger = logging.getLogger(__name__)


class DatabaseInitializer:
    """데이터베이스 초기화 및 스키마 관리"""
    
    def __init__(self, db_path: str = "database/brainstorm.db"):
        self.db_path = db_path
        self.ensure_database_directory()
    
    def ensure_database_directory(self):
        """데이터베이스 디렉토리 생성"""
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
            logger.info(f"데이터베이스 디렉토리 생성: {db_dir}")
    
    def initialize_database(self) -> bool:
        """
        데이터베이스 초기화 및 테이블 생성
        
        Returns:
            bool: 초기화 성공 여부
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # 사용자 테이블 생성
                self._create_users_table(cursor)
                
                # API 키 테이블 생성
                self._create_api_keys_table(cursor)
                
                # 서비스 파일 테이블 생성
                self._create_service_files_table(cursor)
                
                # 브레인스토밍 세션 테이블 생성
                self._create_sessions_table(cursor)
                
                # 아이디어 테이블 생성
                self._create_ideas_table(cursor)
                
                # 세션 상태 테이블 생성
                self._create_session_states_table(cursor)
                
                # 서비스 파일 테이블 생성
                self._create_service_files_table(cursor)
                
                # 사용자 설정 테이블 생성
                self._create_user_settings_table(cursor)
                
                # 대화 내역 테이블 생성
                self._create_chat_history_table(cursor)
                
                # 버전 정보 테이블 생성
                self._create_version_table(cursor)
                
                # 초기 데이터 삽입
                self._insert_initial_data(cursor)
                
                conn.commit()
                logger.info("데이터베이스 초기화 완료")
                return True
                
        except Exception as e:
            logger.error(f"데이터베이스 초기화 실패: {e}")
            return False
    
    def _create_users_table(self, cursor: sqlite3.Cursor):
        """사용자 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                last_login TEXT,
                is_active BOOLEAN DEFAULT 1,
                settings TEXT  -- JSON 형태의 사용자 설정
            )
        """)
        
        # 인덱스 생성 (username은 UNIQUE 제거, 검색용 인덱스만 유지)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
        
        logger.info("사용자 테이블 생성 완료")
    
    def _create_api_keys_table(self, cursor: sqlite3.Cursor):
        """API 키 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                service_name TEXT NOT NULL,
                api_key TEXT NOT NULL,  -- 암호화된 API 키
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_used TEXT,
                is_active BOOLEAN DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                UNIQUE(user_id, service_name)
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_user_service ON api_keys(user_id, service_name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_service ON api_keys(service_name)")
        
        logger.info("API 키 테이블 생성 완료")
    
    def _create_service_files_table(self, cursor: sqlite3.Cursor):
        """서비스 파일 테이블 생성 (Google Drive 서비스 계정 등)"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS service_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                service_name TEXT NOT NULL,
                file_path TEXT NOT NULL,  -- 암호화된 파일 경로
                metadata TEXT,  -- JSON 형태의 파일 메타데이터
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                UNIQUE(user_id, service_name)
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_service_files_user_service ON service_files(user_id, service_name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_service_files_service ON service_files(service_name)")
        
        logger.info("서비스 파일 테이블 생성 완료")
    
    def _create_sessions_table(self, cursor: sqlite3.Cursor):
        """브레인스토밍 세션 테이블 생성"""
        # brainstorming_sessions 테이블 생성 (API에서 참조하는 이름)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS brainstorming_sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                topic TEXT NOT NULL,
                status TEXT DEFAULT 'active',  -- active, completed, archived
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                session_data TEXT,  -- JSON 형태의 세션 데이터
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
            )
        """)
        
        # 호환성을 위해 기존 brainstorm_sessions 테이블도 유지
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS brainstorm_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT UNIQUE NOT NULL,
                user_id INTEGER,
                topic TEXT NOT NULL,
                status TEXT DEFAULT 'active',  -- active, completed, archived
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                session_data TEXT,  -- JSON 형태의 세션 데이터
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON brainstorming_sessions(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_status ON brainstorming_sessions(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_created ON brainstorming_sessions(created_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user_old ON brainstorm_sessions(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_status_old ON brainstorm_sessions(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_created_old ON brainstorm_sessions(created_at)")
        
        logger.info("브레인스토밍 세션 테이블 생성 완료")
    
    def _create_ideas_table(self, cursor: sqlite3.Cursor):
        """아이디어 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ideas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idea_id TEXT UNIQUE NOT NULL,
                session_id TEXT NOT NULL,
                user_id INTEGER,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT,
                tags TEXT,  -- JSON 배열 형태
                evaluation_score REAL,
                is_fused BOOLEAN DEFAULT 0,
                parent_ideas TEXT,  -- 융합된 경우 원본 아이디어들의 ID (JSON 배열)
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL,
                FOREIGN KEY (session_id) REFERENCES brainstorm_sessions (session_id) ON DELETE CASCADE
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ideas_session ON ideas(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ideas_user ON ideas(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ideas_category ON ideas(category)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ideas_score ON ideas(evaluation_score)")
        
        logger.info("아이디어 테이블 생성 완료")
    
    def _create_session_states_table(self, cursor: sqlite3.Cursor):
        """세션 상태 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS session_states (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT UNIQUE NOT NULL,
                state_data TEXT NOT NULL,  -- JSON 형태의 세션 상태 데이터
                updated_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES brainstorm_sessions (session_id) ON DELETE CASCADE
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_states_session ON session_states(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_states_updated ON session_states(updated_at)")
        
        logger.info("세션 상태 테이블 생성 완료")
    
    def _create_user_settings_table(self, cursor: sqlite3.Cursor):
        """사용자 설정 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                setting_key TEXT NOT NULL,
                setting_value TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                UNIQUE(user_id, setting_key)
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_settings_user ON user_settings(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_settings_key ON user_settings(setting_key)")
        
        logger.info("사용자 설정 테이블 생성 완료")
    
    def _create_chat_history_table(self, cursor: sqlite3.Cursor):
        """대화 내역 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                message_type TEXT NOT NULL, -- 'user' or 'assistant'
                message_content TEXT NOT NULL,
                message_data TEXT, -- JSON 형태의 생성된 아이디어, 융합 결과 등
                agent_type TEXT, -- 'supervisor', 'ideagen', 'ideafusion' 등
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
        """)
        
        # 인덱스 생성
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_history_session ON chat_history(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_history_user ON chat_history(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_history_created ON chat_history(created_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_history_type ON chat_history(message_type)")
        
        logger.info("대화 내역 테이블 생성 완료")
    
    def _create_version_table(self, cursor: sqlite3.Cursor):
        """데이터베이스 버전 테이블 생성"""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS db_version (
                id INTEGER PRIMARY KEY,
                version TEXT NOT NULL,
                applied_at TEXT NOT NULL,
                description TEXT
            )
        """)
        
        logger.info("데이터베이스 버전 테이블 생성 완료")
    
    def _insert_initial_data(self, cursor: sqlite3.Cursor):
        """초기 데이터 삽입"""
        # 현재 스키마 버전 기록 (1.1.0 - username UNIQUE 제약 조건 제거)
        cursor.execute(
            "INSERT OR REPLACE INTO db_version (id, version, applied_at, description) VALUES (?, ?, ?, ?)",
            (1, "1.1.0", datetime.now().isoformat(), "Initial database schema with email-only uniqueness")
        )
        
        logger.info("초기 데이터 삽입 완료")
    
    def check_database_exists(self) -> bool:
        """데이터베이스 파일 존재 확인"""
        return os.path.exists(self.db_path)
    
    def get_database_version(self) -> Optional[str]:
        """현재 데이터베이스 버전 조회"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT version FROM db_version WHERE id = 1")
                row = cursor.fetchone()
                return row[0] if row else None
        except Exception as e:
            logger.error(f"데이터베이스 버전 조회 실패: {e}")
            return None
    
    def backup_database(self, backup_path: Optional[str] = None) -> bool:
        """
        데이터베이스 백업
        
        Args:
            backup_path: 백업 파일 경로 (미지정시 자동 생성)
            
        Returns:
            bool: 백업 성공 여부
        """
        if not self.check_database_exists():
            logger.warning("백업할 데이터베이스가 존재하지 않음")
            return False
        
        if not backup_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = f"database/backup_brainstorm_{timestamp}.db"
        
        try:
            # 백업 디렉토리 생성
            backup_dir = os.path.dirname(backup_path)
            if backup_dir and not os.path.exists(backup_dir):
                os.makedirs(backup_dir, exist_ok=True)
            
            # 파일 복사
            import shutil
            shutil.copy2(self.db_path, backup_path)
            
            logger.info(f"데이터베이스 백업 완료: {backup_path}")
            return True
            
        except Exception as e:
            logger.error(f"데이터베이스 백업 실패: {e}")
            return False
    
    def migrate_database(self, target_version: str = "latest") -> bool:
        """
        데이터베이스 마이그레이션
        
        Args:
            target_version: 마이그레이션할 버전
            
        Returns:
            bool: 마이그레이션 성공 여부
        """
        current_version = self.get_database_version()
        
        if not current_version:
            logger.info("데이터베이스 버전 정보가 없음. 초기화 수행.")
            return self.initialize_database()
        
        logger.info(f"현재 데이터베이스 버전: {current_version}")
        
        # 1.0.0에서 1.1.0으로 마이그레이션 (username UNIQUE 제약 조건 제거)
        if current_version == "1.0.0":
            return self._migrate_to_1_1_0()
        
        # 현재는 1.1.0 버전까지 지원
        if current_version == "1.1.0":
            logger.info("데이터베이스가 최신 버전입니다.")
            return True
        
        # 향후 마이그레이션 로직 추가 예정
        logger.info("마이그레이션이 필요하지 않습니다.")
        return True
    
    def _migrate_to_1_1_0(self) -> bool:
        """
        1.0.0에서 1.1.0으로 마이그레이션
        - username UNIQUE 제약 조건 제거 (이름 중복 허용)
        - email만 UNIQUE 유지
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                logger.info("1.0.0에서 1.1.0으로 마이그레이션 시작...")
                
                # 기존 users 테이블의 데이터를 백업
                cursor.execute("CREATE TABLE users_backup AS SELECT * FROM users")
                
                # 기존 users 테이블 삭제
                cursor.execute("DROP TABLE users")
                
                # 새로운 users 테이블 생성 (username UNIQUE 제약 조건 제거)
                cursor.execute("""
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT NOT NULL,
                        email TEXT UNIQUE NOT NULL,
                        password_hash TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT,
                        last_login TEXT,
                        is_active BOOLEAN DEFAULT 1,
                        settings TEXT
                    )
                """)
                
                # 백업된 데이터를 새 테이블로 복원
                cursor.execute("""
                    INSERT INTO users (id, username, email, password_hash, created_at,
                                     updated_at, last_login, is_active, settings)
                    SELECT id, username, email, password_hash, created_at,
                           updated_at, last_login, is_active, settings
                    FROM users_backup
                """)
                
                # 인덱스 재생성
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
                
                # 백업 테이블 삭제
                cursor.execute("DROP TABLE users_backup")
                
                # 버전 정보 업데이트
                cursor.execute(
                    "UPDATE db_version SET version = ?, applied_at = ?, description = ? WHERE id = 1",
                    ("1.1.0", datetime.now().isoformat(), "Remove username UNIQUE constraint")
                )
                
                conn.commit()
                logger.info("1.1.0 마이그레이션 완료")
                return True
                
        except Exception as e:
            logger.error(f"마이그레이션 실패: {e}")
            return False
    
    def reset_database(self) -> bool:
        """
        데이터베이스 초기화 (모든 데이터 삭제)
        
        Returns:
            bool: 초기화 성공 여부
        """
        try:
            # 백업 생성
            if self.check_database_exists():
                self.backup_database()
                os.remove(self.db_path)
                logger.info("기존 데이터베이스 삭제 완료")
            
            # 새로 초기화
            return self.initialize_database()
            
        except Exception as e:
            logger.error(f"데이터베이스 리셋 실패: {e}")
            return False
    
    def get_connection(self):
        """데이터베이스 연결 반환"""
        return sqlite3.connect(self.db_path)


def main():
    """메인 실행 함수"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    parser = argparse.ArgumentParser(description="데이터베이스 초기화 및 관리 스크립트")
    parser.add_argument("--reset", action="store_true", help="사용자 확인 없이 데이터베이스를 즉시 리셋합니다.")
    args = parser.parse_args()
    
    # 데이터베이스 초기화
    db_init = DatabaseInitializer()
    
    if args.reset:
        print("`--reset` 인자가 감지되었습니다. 데이터베이스를 리셋합니다.")
        if db_init.reset_database():
            print("데이터베이스 리셋이 완료되었습니다.")
        else:
            print("데이터베이스 리셋에 실패했습니다.")
    elif db_init.check_database_exists():
        print("기존 데이터베이스가 발견되었습니다.")
        print("1. 마이그레이션 수행")
        print("2. 데이터베이스 리셋 (모든 데이터 삭제)")
        print("3. 취소")
        
        choice = input("선택하세요 (1-3): ").strip()
        
        if choice == "1":
            if db_init.migrate_database():
                print("마이그레이션이 완료되었습니다.")
            else:
                print("마이그레이션에 실패했습니다.")
        elif choice == "2":
            confirm = input("정말로 모든 데이터를 삭제하시겠습니까? (yes/no): ").strip().lower()
            if confirm == "yes":
                if db_init.reset_database():
                    print("데이터베이스 리셋이 완료되었습니다.")
                else:
                    print("데이터베이스 리셋에 실패했습니다.")
            else:
                print("취소되었습니다.")
        else:
            print("취소되었습니다.")
    else:
        print("새 데이터베이스를 초기화합니다.")
        if db_init.initialize_database():
            print("데이터베이스 초기화가 완료되었습니다.")
        else:
            print("데이터베이스 초기화에 실패했습니다.")


if __name__ == "__main__":
    main()
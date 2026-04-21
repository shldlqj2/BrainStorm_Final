"""
구조화된 로깅 시스템
사용자 활동 추적 및 오류 모니터링
"""

import logging
import json
import os
from datetime import datetime
from typing import Dict, Any, Optional, List
from pathlib import Path
import traceback
import uuid

class StructuredLogger:
    """구조화된 로깅을 위한 커스텀 로거"""
    
    def __init__(self, name: str = "brainstorm", log_dir: str = "logs"):
        self.name = name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        # 로거 설정
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
        
        # 핸들러가 이미 있는지 확인 (중복 방지)
        if not self.logger.handlers:
            self._setup_handlers()
    
    def _setup_handlers(self):
        """로그 핸들러 설정"""
        
        # 파일 핸들러 (일반 로그)
        log_file = self.log_dir / f"{self.name}.log"
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.INFO)
        
        # 에러 파일 핸들러
        error_file = self.log_dir / f"{self.name}_error.log"
        error_handler = logging.FileHandler(error_file, encoding='utf-8')
        error_handler.setLevel(logging.ERROR)
        
        # 콘솔 핸들러
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        
        # 포맷터 설정
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        file_handler.setFormatter(formatter)
        error_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)
        
        # 핸들러 추가
        self.logger.addHandler(file_handler)
        self.logger.addHandler(error_handler)
        self.logger.addHandler(console_handler)
    
    def _create_log_entry(self, level: str, message: str, **kwargs) -> Dict[str, Any]:
        """로그 엔트리 생성"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "level": level,
            "message": message,
            "logger": self.name,
            "session_id": kwargs.get("session_id"),
            "user_id": kwargs.get("user_id"),
            "request_id": kwargs.get("request_id", str(uuid.uuid4())),
            "metadata": kwargs.get("metadata", {})
        }
        
        # None 값 제거
        return {k: v for k, v in entry.items() if v is not None}
    
    def info(self, message: str, **kwargs):
        """정보 로그"""
        entry = self._create_log_entry("INFO", message, **kwargs)
        self.logger.info(json.dumps(entry, ensure_ascii=False))
    
    def error(self, message: str, error: Optional[Exception] = None, **kwargs):
        """에러 로그"""
        entry = self._create_log_entry("ERROR", message, **kwargs)
        
        if error:
            entry["error_type"] = type(error).__name__
            entry["error_message"] = str(error)
            entry["traceback"] = traceback.format_exc()
        
        self.logger.error(json.dumps(entry, ensure_ascii=False))
    
    def warning(self, message: str, **kwargs):
        """경고 로그"""
        entry = self._create_log_entry("WARNING", message, **kwargs)
        self.logger.warning(json.dumps(entry, ensure_ascii=False))
    
    def debug(self, message: str, **kwargs):
        """디버그 로그"""
        entry = self._create_log_entry("DEBUG", message, **kwargs)
        self.logger.debug(json.dumps(entry, ensure_ascii=False))

class ActivityLogger:
    """사용자 활동 추적을 위한 특화된 로거"""
    
    def __init__(self):
        self.logger = StructuredLogger("activity", "logs")
    
    def log_user_action(self, user_id: int, action: str, details: Dict[str, Any] = None):
        """사용자 행동 로그"""
        self.logger.info(
            f"사용자 행동: {action}",
            user_id=user_id,
            metadata={
                "action": action,
                "details": details or {},
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def log_session_event(self, user_id: int, session_id: str, event: str, details: Dict[str, Any] = None):
        """세션 이벤트 로그"""
        self.logger.info(
            f"세션 이벤트: {event}",
            user_id=user_id,
            session_id=session_id,
            metadata={
                "event": event,
                "details": details or {},
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def log_ai_interaction(self, user_id: int, session_id: str, agent: str, 
                          input_data: Dict[str, Any], output_data: Dict[str, Any],
                          duration: float = None):
        """AI 에이전트 상호작용 로그"""
        self.logger.info(
            f"AI 상호작용: {agent}",
            user_id=user_id,
            session_id=session_id,
            metadata={
                "agent": agent,
                "input": input_data,
                "output": output_data,
                "duration_seconds": duration,
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def log_export_event(self, user_id: int, session_id: str, platform: str, 
                        success: bool, details: Dict[str, Any] = None):
        """문서 내보내기 이벤트 로그"""
        self.logger.info(
            f"문서 내보내기: {platform} - {'성공' if success else '실패'}",
            user_id=user_id,
            session_id=session_id,
            metadata={
                "platform": platform,
                "success": success,
                "details": details or {},
                "timestamp": datetime.now().isoformat()
            }
        )

class PerformanceLogger:
    """성능 모니터링을 위한 로거"""
    
    def __init__(self):
        self.logger = StructuredLogger("performance", "logs")
    
    def log_api_request(self, endpoint: str, method: str, user_id: int = None,
                       duration: float = None, status_code: int = None,
                       request_size: int = None, response_size: int = None):
        """API 요청 성능 로그"""
        self.logger.info(
            f"API 요청: {method} {endpoint}",
            user_id=user_id,
            metadata={
                "endpoint": endpoint,
                "method": method,
                "duration_seconds": duration,
                "status_code": status_code,
                "request_size_bytes": request_size,
                "response_size_bytes": response_size,
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def log_ai_agent_performance(self, agent: str, operation: str, duration: float,
                                input_tokens: int = None, output_tokens: int = None,
                                user_id: int = None, session_id: str = None):
        """AI 에이전트 성능 로그"""
        self.logger.info(
            f"AI 에이전트 성능: {agent} - {operation}",
            user_id=user_id,
            session_id=session_id,
            metadata={
                "agent": agent,
                "operation": operation,
                "duration_seconds": duration,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "timestamp": datetime.now().isoformat()
            }
        )

class SecurityLogger:
    """보안 이벤트 로깅"""
    
    def __init__(self):
        self.logger = StructuredLogger("security", "logs")
    
    def log_login_attempt(self, email: str, success: bool, ip_address: str = None,
                         user_agent: str = None, failure_reason: str = None):
        """로그인 시도 로그"""
        self.logger.info(
            f"로그인 시도: {email} - {'성공' if success else '실패'}",
            metadata={
                "email": email,
                "success": success,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "failure_reason": failure_reason,
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def log_api_key_event(self, user_id: int, action: str, service: str,
                         success: bool, details: str = None):
        """API 키 관련 이벤트 로그"""
        self.logger.info(
            f"API 키 이벤트: {action} - {service}",
            user_id=user_id,
            metadata={
                "action": action,
                "service": service,
                "success": success,
                "details": details,
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def log_suspicious_activity(self, description: str, user_id: int = None,
                              ip_address: str = None, details: Dict[str, Any] = None):
        """의심스러운 활동 로그"""
        self.logger.warning(
            f"의심스러운 활동: {description}",
            user_id=user_id,
            metadata={
                "description": description,
                "ip_address": ip_address,
                "details": details or {},
                "timestamp": datetime.now().isoformat()
            }
        )

# 전역 로거 인스턴스들
main_logger = StructuredLogger("brainstorm")
activity_logger = ActivityLogger()
performance_logger = PerformanceLogger()
security_logger = SecurityLogger()

def get_logger(name: str = "brainstorm") -> StructuredLogger:
    """로거 인스턴스 가져오기"""
    return StructuredLogger(name)

def log_function_call(func_name: str, user_id: int = None, session_id: str = None,
                     duration: float = None, success: bool = True, 
                     error: Exception = None, **kwargs):
    """함수 호출 로그 (데코레이터로 사용 가능)"""
    if success:
        main_logger.info(
            f"함수 호출: {func_name}",
            user_id=user_id,
            session_id=session_id,
            metadata={
                "function": func_name,
                "duration_seconds": duration,
                "parameters": kwargs,
                "timestamp": datetime.now().isoformat()
            }
        )
    else:
        main_logger.error(
            f"함수 오류: {func_name}",
            error=error,
            user_id=user_id,
            session_id=session_id,
            metadata={
                "function": func_name,
                "duration_seconds": duration,
                "parameters": kwargs,
                "timestamp": datetime.now().isoformat()
            }
        )

# 함수 호출 로깅 데코레이터
def log_function(logger_name: str = "brainstorm"):
    """함수 호출을 자동으로 로깅하는 데코레이터"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            start_time = datetime.now()
            logger = get_logger(logger_name)
            
            try:
                result = func(*args, **kwargs)
                duration = (datetime.now() - start_time).total_seconds()
                
                logger.info(
                    f"함수 호출 완료: {func.__name__}",
                    metadata={
                        "function": func.__name__,
                        "module": func.__module__,
                        "duration_seconds": duration,
                        "success": True,
                        "timestamp": datetime.now().isoformat()
                    }
                )
                
                return result
                
            except Exception as e:
                duration = (datetime.now() - start_time).total_seconds()
                
                logger.error(
                    f"함수 오류: {func.__name__}",
                    error=e,
                    metadata={
                        "function": func.__name__,
                        "module": func.__module__,
                        "duration_seconds": duration,
                        "success": False,
                        "timestamp": datetime.now().isoformat()
                    }
                )
                
                raise
        
        return wrapper
    return decorator

# 로그 분석을 위한 유틸리티 함수들
def analyze_logs(log_file: str, start_date: str = None, end_date: str = None) -> Dict[str, Any]:
    """로그 파일 분석"""
    log_path = Path("logs") / log_file
    
    if not log_path.exists():
        return {"error": "로그 파일을 찾을 수 없습니다."}
    
    stats = {
        "total_entries": 0,
        "error_count": 0,
        "warning_count": 0,
        "info_count": 0,
        "unique_users": set(),
        "unique_sessions": set(),
        "popular_actions": {},
        "error_types": {}
    }
    
    try:
        with open(log_path, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    # JSON 부분 추출
                    if ' - ' in line:
                        json_part = line.split(' - ', 3)[-1]
                        entry = json.loads(json_part)
                        
                        stats["total_entries"] += 1
                        
                        # 레벨별 카운트
                        level = entry.get("level", "").upper()
                        if level == "ERROR":
                            stats["error_count"] += 1
                            error_type = entry.get("error_type", "Unknown")
                            stats["error_types"][error_type] = stats["error_types"].get(error_type, 0) + 1
                        elif level == "WARNING":
                            stats["warning_count"] += 1
                        elif level == "INFO":
                            stats["info_count"] += 1
                        
                        # 사용자 및 세션 추적
                        if entry.get("user_id"):
                            stats["unique_users"].add(entry["user_id"])
                        
                        if entry.get("session_id"):
                            stats["unique_sessions"].add(entry["session_id"])
                        
                        # 인기 액션 추적
                        metadata = entry.get("metadata", {})
                        action = metadata.get("action") or metadata.get("event")
                        if action:
                            stats["popular_actions"][action] = stats["popular_actions"].get(action, 0) + 1
                            
                except json.JSONDecodeError:
                    continue
                    
    except Exception as e:
        return {"error": f"로그 분석 중 오류: {str(e)}"}
    
    # set을 list로 변환
    stats["unique_users"] = len(stats["unique_users"])
    stats["unique_sessions"] = len(stats["unique_sessions"])
    
    return stats

def get_recent_errors(hours: int = 24, limit: int = 50) -> List[Dict[str, Any]]:
    """최근 에러 로그 조회"""
    error_log = Path("logs") / "brainstorm_error.log"
    
    if not error_log.exists():
        return []
    
    from datetime import timedelta
    cutoff_time = datetime.now() - timedelta(hours=hours)
    errors = []
    
    try:
        with open(error_log, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    if ' - ' in line:
                        timestamp_str = line.split(' - ')[0]
                        json_part = line.split(' - ', 3)[-1]
                        
                        # 시간 파싱
                        log_time = datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
                        
                        if log_time >= cutoff_time:
                            entry = json.loads(json_part)
                            errors.append(entry)
                            
                            if len(errors) >= limit:
                                break
                                
                except (json.JSONDecodeError, ValueError):
                    continue
                    
    except Exception as e:
        main_logger.error("최근 에러 조회 중 오류", error=e)
    
    return errors[::-1]  # 최신 순으로 정렬
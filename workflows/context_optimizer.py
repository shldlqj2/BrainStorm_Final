"""
LangGraph Memory Saver 기반 컨텍스트 최적화 시스템
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import asyncio
import json
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.checkpoint import MemorySaver, AsyncPostgresSaver
from langgraph.store import BaseStore
import hashlib
import logging

logger = logging.getLogger(__name__)

class ContextOptimizer:
    """LangGraph Memory Saver 기반 컨텍스트 최적화"""
    
    def __init__(self, store: BaseStore, checkpointer=None):
        self.store = store
        self.checkpointer = checkpointer or MemorySaver()
        self.compression_threshold = 20  # 메시지 수 임계점
        self.summary_cache = {}  # 요약 캐시
        
    async def optimize_context(self, state: Dict[str, Any], config: Dict) -> Dict[str, Any]:
        """컨텍스트 최적화 실행"""
        try:
            messages = state.get("messages", [])
            user_id = config.get("configurable", {}).get("user_id", "unknown")
            
            # 1. 컨텍스트 크기 체크
            if len(messages) <= self.compression_threshold:
                return state
            
            # 2. 중요도 기반 메시지 분류
            important_messages = await self._classify_messages(messages, user_id)
            
            # 3. 나머지 메시지 압축
            compressed_context = await self._compress_less_important(
                [msg for msg in messages if msg not in important_messages],
                user_id
            )
            
            # 4. 최적화된 컨텍스트 구성
            optimized_messages = []
            
            # 압축된 컨텍스트 추가
            if compressed_context:
                optimized_messages.append(
                    SystemMessage(content=f"이전 대화 요약: {compressed_context}")
                )
            
            # 중요한 메시지들 추가
            optimized_messages.extend(important_messages)
            
            # 5. 메모리 사용량 로깅
            original_size = len(str(messages))
            optimized_size = len(str(optimized_messages))
            compression_ratio = (original_size - optimized_size) / original_size * 100
            
            logger.info(f"컨텍스트 압축 완료: {compression_ratio:.1f}% 절약 (사용자: {user_id})")
            
            # 6. 상태 업데이트
            state["messages"] = optimized_messages
            state["compression_stats"] = {
                "original_size": original_size,
                "optimized_size": optimized_size,
                "compression_ratio": compression_ratio,
                "timestamp": datetime.now().isoformat()
            }
            
            return state
            
        except Exception as e:
            logger.error(f"컨텍스트 최적화 실패: {str(e)}")
            return state
    
    async def _classify_messages(self, messages: List[BaseMessage], user_id: str) -> List[BaseMessage]:
        """메시지 중요도 분류"""
        important_messages = []
        
        # 최근 N개 메시지는 항상 유지
        recent_count = min(10, len(messages))
        important_messages.extend(messages[-recent_count:])
        
        # 사용자별 중요 키워드 기반 필터링
        user_keywords = await self._get_user_keywords(user_id)
        
        for msg in messages[:-recent_count]:
            if await self._is_important_message(msg, user_keywords):
                important_messages.append(msg)
        
        # 중복 제거 및 정렬
        seen = set()
        unique_important = []
        for msg in important_messages:
            msg_hash = hashlib.md5(str(msg.content).encode()).hexdigest()
            if msg_hash not in seen:
                seen.add(msg_hash)
                unique_important.append(msg)
        
        # 시간순 정렬
        return sorted(unique_important, key=lambda x: getattr(x, 'timestamp', datetime.now()))
    
    async def _compress_less_important(self, messages: List[BaseMessage], user_id: str) -> str:
        """덜 중요한 메시지들을 압축"""
        if not messages:
            return ""
        
        # 캐시 키 생성
        cache_key = hashlib.md5(
            (str([msg.content for msg in messages]) + user_id).encode()
        ).hexdigest()
        
        # 캐시 확인
        if cache_key in self.summary_cache:
            return self.summary_cache[cache_key]
        
        # 메시지들을 텍스트로 변환
        text_content = "\n".join([
            f"{'사용자' if isinstance(msg, HumanMessage) else 'AI'}: {msg.content}"
            for msg in messages
        ])
        
        # 압축/요약 로직 (실제로는 LLM 호출)
        summary = await self._create_summary(text_content, user_id)
        
        # 캐시 저장
        self.summary_cache[cache_key] = summary
        
        return summary
    
    async def _get_user_keywords(self, user_id: str) -> List[str]:
        """사용자별 중요 키워드 조회"""
        try:
            namespace = ("user_profile", user_id)
            keywords_data = self.store.get(namespace, "important_keywords")
            return keywords_data.get("keywords", [])
        except:
            return ["오류", "문제", "중요", "긴급", "도움"]  # 기본 키워드
    
    async def _is_important_message(self, message: BaseMessage, keywords: List[str]) -> bool:
        """메시지 중요도 판단"""
        content = message.content.lower()
        
        # 키워드 기반 중요도 체크
        for keyword in keywords:
            if keyword.lower() in content:
                return True
        
        # 길이 기반 중요도 (너무 짧거나 긴 메시지)
        if len(content) < 10 or len(content) > 1000:
            return True
        
        # 질문 형태 메시지
        if any(char in content for char in ["?", "?"]):
            return True
        
        return False
    
    async def _create_summary(self, text_content: str, user_id: str) -> str:
        """텍스트 내용을 요약"""
        # 간단한 요약 로직 (실제로는 LLM 사용)
        lines = text_content.split('\n')
        
        # 핵심 포인트 추출
        key_points = []
        for line in lines[:5]:  # 처음 5줄만
            if len(line.strip()) > 20:
                key_points.append(line.strip()[:100] + "...")
        
        summary = " | ".join(key_points)
        return summary[:500] + "..." if len(summary) > 500 else summary

class AdaptiveMemoryManager:
    """적응형 메모리 관리"""
    
    def __init__(self, context_optimizer: ContextOptimizer):
        self.optimizer = context_optimizer
        self.usage_stats = {}
    
    async def manage_memory_lifecycle(self, state: Dict[str, Any], config: Dict) -> Dict[str, Any]:
        """메모리 생명주기 관리"""
        user_id = config.get("configurable", {}).get("user_id", "unknown")
        
        # 1. 사용량 통계 업데이트
        await self._update_usage_stats(user_id, state)
        
        # 2. 적응형 임계점 조정
        await self._adjust_thresholds(user_id)
        
        # 3. 컨텍스트 최적화 실행
        optimized_state = await self.optimizer.optimize_context(state, config)
        
        # 4. 성능 모니터링
        await self._monitor_performance(user_id, state, optimized_state)
        
        return optimized_state
    
    async def _update_usage_stats(self, user_id: str, state: Dict[str, Any]):
        """사용량 통계 업데이트"""
        if user_id not in self.usage_stats:
            self.usage_stats[user_id] = {
                "total_messages": 0,
                "avg_message_length": 0,
                "compression_count": 0,
                "last_active": datetime.now()
            }
        
        stats = self.usage_stats[user_id]
        messages = state.get("messages", [])
        
        stats["total_messages"] += len(messages)
        if messages:
            avg_length = sum(len(str(msg.content)) for msg in messages) / len(messages)
            stats["avg_message_length"] = (stats["avg_message_length"] + avg_length) / 2
        stats["last_active"] = datetime.now()
    
    async def _adjust_thresholds(self, user_id: str):
        """사용 패턴에 따른 임계점 조정"""
        if user_id not in self.usage_stats:
            return
        
        stats = self.usage_stats[user_id]
        
        # 활발한 사용자는 더 높은 임계점
        if stats["total_messages"] > 100:
            self.optimizer.compression_threshold = 30
        
        # 긴 메시지를 자주 보내는 사용자
        if stats["avg_message_length"] > 200:
            self.optimizer.compression_threshold = 15
    
    async def _monitor_performance(self, user_id: str, original_state: Dict, optimized_state: Dict):
        """성능 모니터링"""
        if "compression_stats" in optimized_state:
            stats = optimized_state["compression_stats"]
            logger.info(f"사용자 {user_id} 메모리 최적화: {stats['compression_ratio']:.1f}% 절약")

# 사용 예제
async def create_optimized_workflow():
    """최적화된 워크플로우 생성"""
    from langgraph.store import InMemoryStore
    
    # 컴포넌트 초기화
    store = InMemoryStore()
    memory_saver = MemorySaver()
    context_optimizer = ContextOptimizer(store, memory_saver)
    memory_manager = AdaptiveMemoryManager(context_optimizer)
    
    # 워크플로우에서 사용
    async def optimized_node(state: Dict[str, Any], config: Dict) -> Dict[str, Any]:
        # 메모리 최적화 적용
        optimized_state = await memory_manager.manage_memory_lifecycle(state, config)
        
        # 기존 로직 실행
        # ... (기존 노드 로직)
        
        return optimized_state
    
    return optimized_node 
/**
 * 브레인스토밍 웹 애플리케이션 API 클라이언트
 * 백엔드 API와의 모든 통신을 처리
 */

class BrainstormAPI {
    constructor() {
        this.baseURL = '';
        this.currentSessionId = null;
        this.loadingStates = new Set();
        this.isProcessing = false; // 처리 중 상태 추가
        this.currentController = null; // 현재 요청 컨트롤러
        this.sendButton = null;
        this.messageInput = null;
        
        // Azure Cloud 환경 최적화 설정
        this.timeout = 300000; // 5분 타임아웃
        this.retryCount = 3;
        this.retryDelay = 2000;
        this.streamingSupported = true;
    }

    // 초기화
    init() {
        this.sendButton = document.getElementById('send-button');
        this.messageInput = document.getElementById('message-input');
        
        // 이벤트 리스너 설정
        if (this.sendButton) {
            this.sendButton.addEventListener('click', this.handleButtonClick.bind(this));
        }
    }

    // 버튼 클릭 핸들러
    handleButtonClick(event) {
        event.preventDefault();
        event.stopPropagation();
        
        if (this.isProcessing) {
            // 중지 모드일 때
            this.cancelRequest();
        } else {
            // 전송 모드일 때
            if (window.sendMessage) {
                window.sendMessage();
            }
        }
    }

    /**
     * API 요청 헬퍼 메서드
     */
    async makeRequest(endpoint, options = {}) {
        const url = `${this.baseURL}${endpoint}`;
        
        const defaultOptions = {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json',
            },
            credentials: 'include', // 쿠키 포함
        };

        const requestOptions = { ...defaultOptions, ...options };

        // 요청 데이터가 있으면 JSON 문자열로 변환
        if (requestOptions.body && typeof requestOptions.body === 'object') {
            requestOptions.body = JSON.stringify(requestOptions.body);
        }

        try {
            const response = await fetch(url, requestOptions);
            
            if (!response.ok) {
                if (response.status === 401) {
                    // 인증 실패 시 로그인 페이지로 리다이렉트
                    window.location.href = '/login';
                    return null;
                }
                
                const errorData = await response.json().catch(() => ({}));
                throw new Error(errorData.detail || `HTTP ${response.status}: ${response.statusText}`);
            }

            return await response.json();
        } catch (error) {
            console.error(`API 요청 실패 (${endpoint}):`, error);
            throw error;
        }
    }

    /**
     * 로딩 상태 관리
     */
    setLoading(key, isLoading) {
        if (isLoading) {
            this.loadingStates.add(key);
        } else {
            this.loadingStates.delete(key);
        }
        
        // UI 업데이트 이벤트 발생
        const event = new CustomEvent('loadingStateChanged', {
            detail: { key, isLoading, activeStates: Array.from(this.loadingStates) }
        });
        document.dispatchEvent(event);
    }

    isLoading(key) {
        return this.loadingStates.has(key);
    }

    /**
     * 사용자 인증 관련
     */
    async login(email, password) {
        this.setLoading('login', true);
        try {
            const result = await this.makeRequest('/api/users/login', {
                method: 'POST',
                body: { email, password }
            });
            return result;
        } finally {
            this.setLoading('login', false);
        }
    }

    async register(email, password, username) {
        this.setLoading('register', true);
        try {
            const result = await this.makeRequest('/api/users/register', {
                method: 'POST',
                body: { email, password, username }
            });
            return result;
        } finally {
            this.setLoading('register', false);
        }
    }

    async logout() {
        this.setLoading('logout', true);
        try {
            // 서버 측 로그아웃 API 호출
            const result = await this.makeRequest('/api/users/logout-cookie', {
                method: 'POST'
            });
            
            // 현재 세션 정보 초기화
            this.currentSessionId = null;
            
            // 클라이언트 측 쿠키 삭제 (더 확실한 방법)
            document.cookie = 'access_token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/; domain=' + window.location.hostname;
            document.cookie = 'access_token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;';
            
            return result;
        } catch (error) {
            // 에러가 발생해도 클라이언트 측에서 로그아웃 처리
            console.error('로그아웃 API 오류:', error);
            this.currentSessionId = null;
            
            // 강제 쿠키 삭제
            document.cookie = 'access_token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/; domain=' + window.location.hostname;
            document.cookie = 'access_token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;';
            
            // 성공으로 처리하여 리다이렉트가 계속 진행되도록 함
            return { success: true, message: '로그아웃이 완료되었습니다.' };
        } finally {
            this.setLoading('logout', false);
        }
    }

    /**
     * 브레인스토밍 세션 관리
     */
    async startSession(topic, goal = '') {
        this.setLoading('startSession', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/start', {
                method: 'POST',
                body: { topic, goal }
            });
            
            if (result && result.session_id) {
                this.currentSessionId = result.session_id;
            }
            
            return result;
        } finally {
            this.setLoading('startSession', false);
        }
    }

    async getSessionState(sessionId) {
        this.setLoading('getSession', true);
        try {
            const result = await this.makeRequest(`/api/brainstorm/session/${sessionId}`);
            return result;
        } finally {
            this.setLoading('getSession', false);
        }
    }

    async getSessions() {
        this.setLoading('getSessions', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/sessions');
            return result;
        } finally {
            this.setLoading('getSessions', false);
        }
    }

    async deleteSession(sessionId) {
        this.setLoading('deleteSession', true);
        try {
            const result = await this.makeRequest(`/api/brainstorm/sessions/${sessionId}`, {
                method: 'DELETE'
            });
            
            if (this.currentSessionId === sessionId) {
                this.currentSessionId = null;
            }
            
            return result;
        } finally {
            this.setLoading('deleteSession', false);
        }
    }

    async updateSessionStatus(sessionId, status) {
        this.setLoading('updateSessionStatus', true);
        try {
            const result = await this.makeRequest(`/api/brainstorm/sessions/${sessionId}/status?status=${encodeURIComponent(status)}`, {
                method: 'PUT'
            });
            return result;
        } finally {
            this.setLoading('updateSessionStatus', false);
        }
    }

    /**
     * 아이디어 생성 및 관리
     */
    async generateIdeas(sessionId, context = '') {
        this.setLoading('generateIdeas', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/generate-ideas', {
                method: 'POST',
                body: { session_id: sessionId, context }
            });
            return result;
        } finally {
            this.setLoading('generateIdeas', false);
        }
    }

    async evaluateIdea(sessionId, ideaId) {
        this.setLoading('evaluateIdea', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/evaluate-idea', {
                method: 'POST',
                body: { session_id: sessionId, idea_id: ideaId }
            });
            return result;
        } finally {
            this.setLoading('evaluateIdea', false);
        }
    }

    async fuseIdeas(sessionId, ideaIds) {
        this.setLoading('fuseIdeas', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/fuse-ideas', {
                method: 'POST',
                body: { session_id: sessionId, idea_ids: ideaIds }
            });
            return result;
        } finally {
            this.setLoading('fuseIdeas', false);
        }
    }

    /**
     * 문서화 및 내보내기
     */
    async generateDocumentation(sessionId, format = 'general', exportTo = null) {
        this.setLoading('generateDoc', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/documentation', {
                method: 'POST',
                body: {
                    session_id: sessionId,
                    format: format,
                    platform: exportTo
                }
            });
            return result;
        } finally {
            this.setLoading('generateDoc', false);
        }
    }

    async getDocumentationOptions() {
        this.setLoading('getDocOptions', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/documentation/options');
            return result;
        } finally {
            this.setLoading('getDocOptions', false);
        }
    }

    async createDocumentation(sessionId, platform = null, format = 'general') {
        this.setLoading('createDoc', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/documentation', {
                method: 'POST',
                body: {
                    session_id: sessionId,
                    platform: platform,
                    format: format
                }
            });
            return result;
        } finally {
            this.setLoading('createDoc', false);
        }
    }

    /**
     * 채팅 인터페이스 - Azure Cloud 환경 최적화
     */
    async sendMessage(sessionId, message, useStreaming = false) {
        console.log('🚀 브레인스토밍 API 호출 시작:', { sessionId, message });
        
        if (this.isProcessing) {
            throw new Error('이미 처리 중인 요청이 있습니다.');
        }

        this.isProcessing = true;
        this.currentController = new AbortController();
        
        try {
            // UI 상태를 처리 중으로 변경
            this.updateUIState('processing');
            
            // 진행 상황 폴링 시작
            const progressInterval = this.startProgressPolling();
            
            const result = await this.sendMessageSync(sessionId, message);
            
            // 진행 상황 폴링 중지
            clearInterval(progressInterval);
            
            return result;
        } catch (error) {
            if (error.name === 'AbortError') {
                console.log('요청이 사용자에 의해 취소되었습니다');
                throw new Error('요청이 취소되었습니다.');
            }
            throw error;
        } finally {
            this.isProcessing = false;
            this.currentController = null;
            // UI 상태를 대기 상태로 복원
            this.updateUIState('idle');
        }
    }

    /**
     * 스트리밍 메시지 전송 (Azure 환경 최적화)
     */
    async sendMessageStreaming(sessionId, message) {
        // 진행 상황 표시 시작
        this.showProgress("브레인스토밍을 시작합니다...", 0);
        
        try {
            const controller = new AbortController();
            
            // 타임아웃 설정
            const timeoutId = setTimeout(() => {
                controller.abort();
            }, this.timeout);
            
            const response = await fetch('/api/brainstorm/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                credentials: 'include',
                signal: controller.signal,
                body: JSON.stringify({
                    session_id: sessionId,
                    message: message
                })
            });
            
            clearTimeout(timeoutId);
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            
            // 스트리밍 응답 처리
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let result = null;
            let lastProgress = 0;
            
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                
                const chunk = decoder.decode(value);
                const lines = chunk.split('\n').filter(line => line.trim());
                
                for (const line of lines) {
                    try {
                        const data = JSON.parse(line);
                        
                        if (data.status === 'processing') {
                            // 진행 상황 업데이트
                            const progress = data.progress || lastProgress + 10;
                            this.showProgress(data.message, Math.min(progress, 99));
                            lastProgress = progress;
                            
                            // 진행 상황을 이벤트로 알림
                            this.emitProgressEvent(data.message, progress);
                            
                        } else if (data.status === 'completed') {
                            this.showProgress("완료!", 100);
                            result = data.data;
                            
                        } else if (data.status === 'error') {
                            this.hideProgress();
                            throw new Error(data.message || '서버에서 오류가 발생했습니다.');
                        }
                    } catch (parseError) {
                        console.warn('JSON 파싱 오류:', parseError);
                    }
                }
            }
            
            // 진행 상황 숨기기
            setTimeout(() => this.hideProgress(), 1000);
            
            const endTime = Date.now();
            console.log(`✅ 스트리밍 브레인스토밍 완료: ${(endTime - Date.now() + this.timeout) / 1000}초`);
            
            return result || { success: false, error: '응답을 받지 못했습니다.' };
            
        } catch (error) {
            this.hideProgress();
            
            if (error.name === 'AbortError') {
                // 스트리밍 실패 시 동기식으로 폴백
                console.warn('🔄 스트리밍 실패, 동기식으로 재시도...');
                this.streamingSupported = false;
                return await this.sendMessageSync(sessionId, message);
            }
            
            throw error;
        }
    }

    /**
     * 동기식 메시지 전송 (안정적인 폴백)
     */
    async sendMessageSync(sessionId, message) {
        const timeoutId = setTimeout(() => this.currentController?.abort(), this.timeout);
        
        try {
            console.log('📡 동기 API 요청 전송');
            
            const response = await fetch('/api/brainstorm/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Accept': 'application/json' // 스트리밍 비활성화
                },
                credentials: 'include',
                signal: this.currentController?.signal,
                body: JSON.stringify({
                    session_id: sessionId,
                    message: message
                })
            });
            
            clearTimeout(timeoutId);
            
            if (!response.ok) {
                const errorText = await response.text();
                console.error('API 응답 오류:', response.status, errorText);
                throw new Error(`서버 오류 (${response.status}): ${errorText}`);
            }
            
            const result = await response.json();
            console.log('✅ API 응답 성공:', result);
            
            return result;
            
        } catch (error) {
            clearTimeout(timeoutId);
            
            if (error.name === 'AbortError') {
                throw new Error('요청이 취소되었습니다.');
            }
            
            if (error.message.includes('fetch')) {
                throw new Error('네트워크 연결에 문제가 있습니다. 인터넷 연결을 확인해주세요.');
            }
            
            throw error;
        }
    }

    /**
     * 요청 취소 함수
     */
    async cancelRequest() {
        console.log('🛑 취소 요청 시작...');
        
        try {
            // 즉시 UI 피드백 제공
            if (this.sendButton) {
                this.sendButton.style.background = '#28a745'; // 초록색으로 변경하여 취소 처리 중임을 표시
                this.sendButton.innerHTML = '<span style="color: white;">취소 중...</span>';
            }
            
            if (this.currentController) {
                this.currentController.abort();
                console.log('✅ 클라이언트 요청 취소됨');
            }
            
            // 서버에도 취소 요청
            try {
                const response = await fetch('/api/brainstorm/chat/cancel', {
                    method: 'POST',
                    credentials: 'include'
                });
                
                if (response.ok) {
                    const data = await response.json();
                    console.log('✅ 서버 취소 응답:', data.message);
                }
            } catch (error) {
                console.warn('⚠️ 서버 취소 요청 실패:', error);
            }
            
        } finally {
            // UI 상태 강제 복원 (반드시 실행)
            this.isProcessing = false;
            this.currentController = null;
            this.updateUIState('idle');
            
            // 진행 상황 숨기기
            this.hideProgress();
            
            console.log('✅ 취소 완료 및 UI 상태 복원');
        }
    }

    /**
     * UI 상태 업데이트 함수
     */
    updateUIState(state) {
        console.log('UI 상태 변경:', state);
        
        if (state === 'processing') {
            // 입력창 비활성화
            if (this.messageInput) {
                this.messageInput.disabled = true;
                this.messageInput.placeholder = '처리 중입니다... 중지하려면 중지 버튼을 클릭하세요';
                this.messageInput.classList.add('processing');
            }
            
            // 전송 버튼을 중지 버튼으로 변경 (BUT 비활성화하지 않음!)
            if (this.sendButton) {
                this.sendButton.classList.add('stop-mode');
                this.sendButton.title = '중지';
                this.sendButton.setAttribute('data-mode', 'stop');
                // 중요: disabled 속성을 설정하지 않음!
                this.sendButton.disabled = false; // 명시적으로 활성화
            }
            
            // 아이콘 변경
            this.updateIcons('stop');
            
        } else if (state === 'idle') {
            // 입력창 활성화
            if (this.messageInput) {
                this.messageInput.disabled = false;
                this.messageInput.placeholder = '브레인스토밍하고 싶은 주제를 입력하세요...';
                this.messageInput.classList.remove('processing');
            }
            
            // 중지 버튼을 전송 버튼으로 복원
            if (this.sendButton) {
                this.sendButton.classList.remove('stop-mode');
                this.sendButton.title = '전송';
                this.sendButton.setAttribute('data-mode', 'send');
                this.sendButton.disabled = false; // 활성화 상태 유지
                
                // 스타일과 텍스트 강제 복원
                this.sendButton.style.background = '';
                this.sendButton.innerHTML = `
                    <span class="send-text">전송</span>
                    <span id="send-icon" class="material-icons send-icon">send</span>
                    <span id="stop-icon" class="material-icons stop-icon" style="display: none;">stop</span>
                `;
            }
            
            // 아이콘 복원
            this.updateIcons('send');
        }
    }

    updateIcons(mode) {
        const sendIcon = document.getElementById('send-icon');
        const stopIcon = document.getElementById('stop-icon');
        
        if (mode === 'stop') {
            if (sendIcon) sendIcon.style.display = 'none';
            if (stopIcon) stopIcon.style.display = 'inline-block';
        } else {
            if (sendIcon) sendIcon.style.display = 'inline-block';
            if (stopIcon) stopIcon.style.display = 'none';
        }
    }

    /**
     * 진행 상황 표시
     */
    showProgress(message, percent) {
        // 진행 상황 UI 업데이트
        const progressContainer = document.getElementById('progress-container');
        const progressBar = document.getElementById('progress-bar');
        const progressMessage = document.getElementById('progress-message');
        
        if (progressContainer) {
            progressContainer.style.display = 'block';
        }
        
        if (progressBar) {
            progressBar.style.width = `${percent}%`;
        }
        
        if (progressMessage) {
            progressMessage.textContent = message;
        }
        
        // 전역 이벤트 발생
        const event = new CustomEvent('progressUpdate', {
            detail: { message, percent }
        });
        document.dispatchEvent(event);
    }

    /**
     * 진행 상황 숨기기
     */
    hideProgress() {
        const progressContainer = document.getElementById('progress-container');
        
        if (progressContainer) {
            progressContainer.style.display = 'none';
        }
        
        // 전역 이벤트 발생
        const event = new CustomEvent('progressHide');
        document.dispatchEvent(event);
    }

    /**
     * 진행 상황 이벤트 발생
     */
    emitProgressEvent(message, progress) {
        const event = new CustomEvent('brainstormProgress', {
            detail: { message, progress }
        });
        document.dispatchEvent(event);
    }

    /**
     * 재시도 로직이 포함된 요청 (Azure 환경 최적화)
     */
    async makeRequestWithRetry(endpoint, options = {}, retries = 0) {
        try {
            return await this.makeRequest(endpoint, options);
        } catch (error) {
            if (retries < this.retryCount && this.isRetryableError(error)) {
                console.warn(`🔄 재시도 ${retries + 1}/${this.retryCount}: ${endpoint}`);
                
                // 지수 백오프
                const delay = this.retryDelay * Math.pow(2, retries);
                await this.sleep(delay);
                
                return await this.makeRequestWithRetry(endpoint, options, retries + 1);
            }
            throw error;
        }
    }

    /**
     * 재시도 가능한 오류인지 확인
     */
    isRetryableError(error) {
        // 네트워크 오류, 타임아웃, 5xx 서버 오류는 재시도
        return error.name === 'AbortError' ||
               error.message.includes('timeout') ||
               error.message.includes('fetch') ||
               (error.message.includes('HTTP 5'));
    }

    /**
     * 지연 함수
     */
    sleep(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    /**
     * 진행 상황 폴링 시작
     */
    startProgressPolling() {
        return setInterval(async () => {
            try {
                const response = await fetch('/api/brainstorm/progress', {
                    credentials: 'include'
                });
                
                if (response.ok) {
                    const progress = await response.json();
                    this.updateProgressUI(progress);
                }
            } catch (error) {
                console.warn('진행 상황 폴링 오류:', error);
            }
        }, 1000); // 1초마다 폴링
    }

    /**
     * 진행 상황 UI 업데이트
     */
    updateProgressUI(progress) {
        const progressBar = document.getElementById('progress-bar');
        const progressMessage = document.getElementById('progress-message');
        const toolInfo = document.getElementById('tool-info');
        
        if (progressBar && progress.progress >= 0) {
            progressBar.style.width = `${progress.progress}%`;
        }
        
        if (progressMessage && progress.message) {
            progressMessage.textContent = progress.message;
        }
        
        if (toolInfo && progress.current_tool) {
            const toolNames = {
                'notion_search': '🔍 Notion 검색',
                'notion_append_block': '📝 Notion 편집',
                'notion_create_page': '📄 Notion 페이지 생성',
                'notion_query_database': '🗃️ Notion DB 조회',
                'ideagen': '💡 아이디어 생성',
                'ideaeval': '📊 아이디어 평가',
                'ideafusion': '🔀 아이디어 융합',
                'documentation': '📋 문서화'
            };
            
            const toolDisplayName = toolNames[progress.current_tool] || progress.current_tool;
            toolInfo.textContent = `현재 도구: ${toolDisplayName}`;
            toolInfo.style.display = 'block';
        } else if (toolInfo) {
            toolInfo.style.display = 'none';
        }
    }

    /**
     * 입력 UI 비활성화/활성화
     */
    disableInput(disabled) {
        const messageInput = document.getElementById('message-input');
        const sendButton = document.getElementById('send-button');
        
        if (messageInput) {
            messageInput.disabled = disabled;
            messageInput.style.opacity = disabled ? '0.6' : '1';
        }
        
        if (sendButton) {
            sendButton.disabled = disabled;
            sendButton.style.opacity = disabled ? '0.6' : '1';
        }
    }

    /**
     * 스마트 액션 실행
     */
    async executeSmartAction(sessionId, actionType, context = {}) {
        this.setLoading('smartAction', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/smart-action', {
                method: 'POST',
                body: {
                    session_id: sessionId,
                    action_type: actionType,
                    context: context
                }
            });
            return result;
        } finally {
            this.setLoading('smartAction', false);
        }
    }

    /**
     * API 키 관리
     */
    async getApiKeyStatus() {
        this.setLoading('getApiKeys', true);
        try {
            const result = await this.makeRequest('/api/users/api-keys');
            return result;
        } finally {
            this.setLoading('getApiKeys', false);
        }
    }

    async saveApiKey(service, apiKey) {
        this.setLoading('saveApiKey', true);
        try {
            const result = await this.makeRequest('/api/users/api-keys', {
                method: 'POST',
                body: { service_name: service, api_key: apiKey }
            });
            return result;
        } finally {
            this.setLoading('saveApiKey', false);
        }
    }

    async deleteApiKey(service) {
        this.setLoading('deleteApiKey', true);
        try {
            const result = await this.makeRequest(`/api/users/api-keys/${service}`, {
                method: 'DELETE'
            });
            return result;
        } finally {
            this.setLoading('deleteApiKey', false);
        }
    }

    /**
     * 대화 내역 관리
     */
    async getChatHistory(sessionId) {
        this.setLoading('getChatHistory', true);
        try {
            const result = await this.makeRequest(`/api/brainstorm/chat/history/${sessionId}`);
            return result;
        } finally {
            this.setLoading('getChatHistory', false);
        }
    }

    async getChatSessions() {
        this.setLoading('getChatSessions', true);
        try {
            const result = await this.makeRequest('/api/brainstorm/chat/sessions');
            return result;
        } finally {
            this.setLoading('getChatSessions', false);
        }
    }

    async testApiKey(service) {
        this.setLoading('testApiKey', true);
        try {
            const result = await this.makeRequest(`/api/users/api-keys/${service}/test`, {
                method: 'POST'
            });
            return result;
        } finally {
            this.setLoading('testApiKey', false);
        }
    }

    /**
     * 파일 업로드 관련 (Google Drive 서비스 계정)
     */
    async uploadGoogleDriveCredentials(formData) {
        this.setLoading('uploadCredentials', true);
        try {
            const url = `${this.baseURL}/api/users/upload-gdrive-credentials`;
            
            const response = await fetch(url, {
                method: 'POST',
                body: formData, // FormData는 Content-Type 헤더를 자동 설정
                credentials: 'include'
            });
            
            if (!response.ok) {
                if (response.status === 401) {
                    window.location.href = '/login';
                    return null;
                }
                
                const errorData = await response.json().catch(() => ({}));
                throw new Error(errorData.detail || `HTTP ${response.status}: ${response.statusText}`);
            }
            
            return await response.json();
        } finally {
            this.setLoading('uploadCredentials', false);
        }
    }

    async getServiceFiles() {
        this.setLoading('getServiceFiles', true);
        try {
            const result = await this.makeRequest('/api/users/service-files');
            return result;
        } finally {
            this.setLoading('getServiceFiles', false);
        }
    }

    async deleteServiceFile(serviceName) {
        this.setLoading('deleteServiceFile', true);
        try {
            const result = await this.makeRequest(`/api/users/service-files/${serviceName}`, {
                method: 'DELETE'
            });
            return result;
        } finally {
            this.setLoading('deleteServiceFile', false);
        }
    }

    async testServiceFile(serviceName) {
        this.setLoading('testServiceFile', true);
        try {
            const result = await this.makeRequest(`/api/users/service-files/${serviceName}/test`, {
                method: 'POST'
            });
            return result;
        } finally {
            this.setLoading('testServiceFile', false);
        }
    }

    /**
     * 대시보드 데이터
     */
    async getDashboardData() {
        this.setLoading('getDashboard', true);
        try {
            const result = await this.makeRequest('/api/dashboard');
            return result;
        } finally {
            this.setLoading('getDashboard', false);
        }
    }

    /**
     * 설정 관리
     */
    async getSettings() {
        this.setLoading('getSettings', true);
        try {
            const result = await this.makeRequest('/api/settings');
            return result;
        } finally {
            this.setLoading('getSettings', false);
        }
    }

    async updateSettings(settings) {
        this.setLoading('updateSettings', true);
        try {
            const result = await this.makeRequest('/api/settings', {
                method: 'POST',
                body: settings
            });
            return result;
        } finally {
            this.setLoading('updateSettings', false);
        }
    }

    async updateApiKeys(apiKeys) {
        this.setLoading('updateApiKeys', true);
        try {
            const result = await this.makeRequest('/api/settings/api-keys', {
                method: 'PUT',
                body: apiKeys
            });
            return result;
        } finally {
            this.setLoading('updateApiKeys', false);
        }
    }

    async getProfile() {
        this.setLoading('getProfile', true);
        try {
            const result = await this.makeRequest('/api/settings/profile');
            return result;
        } finally {
            this.setLoading('getProfile', false);
        }
    }

    async updateProfile(profile) {
        this.setLoading('updateProfile', true);
        try {
            const result = await this.makeRequest('/api/settings/profile', {
                method: 'PUT',
                body: profile
            });
            return result;
        } finally {
            this.setLoading('updateProfile', false);
        }
    }

    async updatePassword(passwordData) {
        this.setLoading('updatePassword', true);
        try {
            const result = await this.makeRequest('/api/settings/password', {
                method: 'PUT',
                body: passwordData
            });
            return result;
        } finally {
            this.setLoading('updatePassword', false);
        }
    }

    /**
     * 현재 세션 ID 관리
     */
    setCurrentSession(sessionId) {
        this.currentSessionId = sessionId;
    }

    getCurrentSession() {
        return this.currentSessionId;
    }
}

/**
 * UI 유틸리티 클래스
 */
class UIUtils {
    static showLoading(element, message = '처리 중...') {
        element.innerHTML = `
            <div class="loading-spinner">
                <div class="spinner"></div>
                <span>${message}</span>
            </div>
        `;
        element.classList.add('loading');
    }

    static hideLoading(element) {
        element.classList.remove('loading');
    }

    static showError(message, container = null) {
        const errorDiv = document.createElement('div');
        errorDiv.className = 'alert alert-error';
        errorDiv.innerHTML = `
            <span class="error-icon">⚠️</span>
            <span class="error-message">${message}</span>
            <button class="close-btn" onclick="this.parentElement.remove()">×</button>
        `;

        if (container) {
            container.appendChild(errorDiv);
        } else {
            document.body.appendChild(errorDiv);
        }

        // 5초 후 자동 제거
        setTimeout(() => {
            if (errorDiv.parentElement) {
                errorDiv.remove();
            }
        }, 5000);
    }

    static showSuccess(message, container = null) {
        const successDiv = document.createElement('div');
        successDiv.className = 'alert alert-success';
        successDiv.innerHTML = `
            <span class="success-icon">✅</span>
            <span class="success-message">${message}</span>
            <button class="close-btn" onclick="this.parentElement.remove()">×</button>
        `;

        if (container) {
            container.appendChild(successDiv);
        } else {
            document.body.appendChild(successDiv);
        }

        // 3초 후 자동 제거
        setTimeout(() => {
            if (successDiv.parentElement) {
                successDiv.remove();
            }
        }, 3000);
    }

    static formatDate(dateString) {
        const date = new Date(dateString);
        return date.toLocaleString('ko-KR', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
        });
    }

    static truncateText(text, maxLength = 100) {
        if (text.length <= maxLength) return text;
        return text.substring(0, maxLength) + '...';
    }

    static escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    static markdownToHtml(markdown) {
        // 간단한 마크다운 변환 (전체 라이브러리 없이)
        return markdown
            .replace(/^### (.*$)/gim, '<h3>$1</h3>')
            .replace(/^## (.*$)/gim, '<h2>$1</h2>')
            .replace(/^# (.*$)/gim, '<h1>$1</h1>')
            .replace(/\*\*(.*)\*\*/gim, '<strong>$1</strong>')
            .replace(/\*(.*)\*/gim, '<em>$1</em>')
            .replace(/\n/gim, '<br>');
    }
}

/**
 * 이벤트 관리 클래스
 */
class EventManager {
    constructor() {
        this.listeners = {};
    }

    on(event, callback) {
        if (!this.listeners[event]) {
            this.listeners[event] = [];
        }
        this.listeners[event].push(callback);
    }

    off(event, callback) {
        if (this.listeners[event]) {
            this.listeners[event] = this.listeners[event].filter(cb => cb !== callback);
        }
    }

    emit(event, data) {
        if (this.listeners[event]) {
            this.listeners[event].forEach(callback => callback(data));
        }
    }
}

/**
 * 전역 인스턴스 생성
 */
const api = new BrainstormAPI();
const ui = UIUtils;
const events = new EventManager();

// 페이지 로드 시 초기화
document.addEventListener('DOMContentLoaded', function() {
    api.init();
    api.updateUIState('idle');
});

// 로딩 상태 변화 감지
document.addEventListener('loadingStateChanged', (event) => {
    const { key, isLoading, activeStates } = event.detail;
    
    // 전역 로딩 인디케이터 업데이트
    const globalLoader = document.getElementById('global-loader');
    if (globalLoader) {
        if (activeStates.length > 0) {
            globalLoader.style.display = 'block';
        } else {
            globalLoader.style.display = 'none';
        }
    }
    
    // 이벤트 발생
    events.emit('loadingChanged', { key, isLoading, activeStates });
});

// 에러 핸들링
window.addEventListener('unhandledrejection', (event) => {
    console.error('처리되지 않은 Promise 거부:', event.reason);
    ui.showError('예상치 못한 오류가 발생했습니다. 페이지를 새로고침해주세요.');
});

/**
 * 대화 내역 로드 및 표시 함수 (개선된 버전)
 */
async function loadChatHistory(sessionId) {
    try {
        console.log(`🔄 세션 히스토리 로드 시작: ${sessionId}`);
        
        const response = await api.getChatHistory(sessionId);
        
        if (response && response.success) {
            const messagesContainer = document.getElementById('chat-messages');
            if (messagesContainer) {
                // 기존 메시지 초기화
                messagesContainer.innerHTML = '';
                
                // 대화 내역 표시 (새로운 형식 지원)
                response.messages.forEach(message => {
                    // 새로운 API 형식: role, content, timestamp
                    const messageType = message.role || message.type;  // 'user' 또는 'assistant'
                    const messageContent = message.content;
                    const messageData = message.data;
                    const timestamp = message.timestamp;
                    
                    // 메시지 타입에 따라 표시
                    if (messageType === 'user') {
                        displayUserMessage(messageContent, timestamp);
                    } else if (messageType === 'assistant') {
                        displayAIMessage(messageContent, messageData, timestamp);
                    }
                });
                
                // 하단으로 스크롤
                scrollToBottom();
                
                console.log(`✅ ${response.messages.length}개의 대화 내역을 로드했습니다.`);
            }
        } else {
            console.warn('❌ 히스토리 로드 실패 또는 빈 응답');
        }
        
    } catch (error) {
        console.error('❌ 대화 내역 로드 오류:', error);
        ui.showError('대화 내역을 불러오는데 실패했습니다.');
    }
}

/**
 * 사용자 메시지 표시
 */
function displayUserMessage(content, timestamp) {
    const messagesContainer = document.getElementById('chat-messages');
    if (!messagesContainer) return;
    
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message user-message';
    
    const timeStr = timestamp ? formatTimestamp(timestamp) : new Date().toLocaleTimeString('ko-KR', {
        hour: '2-digit',
        minute: '2-digit'
    });
    
    messageDiv.innerHTML = `
        <div class="message-content">
            ${ui.escapeHtml(content)}
        </div>
        <div class="message-time">${timeStr}</div>
    `;
    
    messagesContainer.appendChild(messageDiv);
}

/**
 * AI 메시지 표시 (데이터 포함)
 */
function displayAIMessage(content, data, timestamp) {
    const messagesContainer = document.getElementById('chat-messages');
    if (!messagesContainer) return;
    
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message ai-message';
    
    const timeStr = timestamp ? formatTimestamp(timestamp) : new Date().toLocaleTimeString('ko-KR', {
        hour: '2-digit',
        minute: '2-digit'
    });
    
    let messageHTML = `
        <div class="message-avatar">
            <span class="material-icons">smart_toy</span>
        </div>
        <div class="message-body">
            <div class="message-content">
                ${ui.markdownToHtml(content)}
            </div>
    `;
    
    // 추가 데이터가 있으면 컴포넌트로 표시
    if (data) {
        if (data.ideas && data.ideas.length > 0) {
            messageHTML += generateIdeasComponent(data.ideas, '💡 생성된 아이디어');
        }
        
        if (data.fused_ideas && data.fused_ideas.length > 0) {
            messageHTML += generateIdeasComponent(data.fused_ideas, '🔀 융합된 아이디어', 'fused-idea');
        }
        
        if (data.evaluated_ideas && data.evaluated_ideas.length > 0) {
            messageHTML += generateEvaluationsComponent(data.evaluated_ideas);
        }
        
        if (data.document || data.documentation) {
            const docData = data.document || data.documentation;
            messageHTML += generateDocumentationComponent(docData);
        }
        
        if (data.export_result) {
            messageHTML += generateExportResultComponent(data.export_result);
        }
    }
    
    messageHTML += `
            <div class="message-footer">
                <span class="message-time">${timeStr}</span>
                <button class="message-copy-btn" onclick="copyMessageContent(this)">
                    <span class="material-icons">content_copy</span>
                </button>
            </div>
        </div>
    `;
    
    messageDiv.innerHTML = messageHTML;
    messagesContainer.appendChild(messageDiv);
}

/**
 * 타임스탬프 포맷팅
 */
function formatTimestamp(timestamp) {
    try {
        const date = new Date(timestamp);
        return date.toLocaleTimeString('ko-KR', {
            hour: '2-digit',
            minute: '2-digit'
        });
    } catch (error) {
        return new Date().toLocaleTimeString('ko-KR', {
            hour: '2-digit',
            minute: '2-digit'
        });
    }
}

/**
 * 메시지를 채팅 화면에 추가하는 함수 (새로운 모던 UI에 맞게 수정)
 */
function addMessageToChat(content, type, data = null) {
    const messagesContainer = document.getElementById('chat-messages');
    if (!messagesContainer) return;
    
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message';
    
    const timestamp = new Date().toLocaleTimeString('ko-KR', {
        hour: '2-digit',
        minute: '2-digit'
    });
    
    if (type === 'user') {
        // 사용자 메시지 - 새로운 디자인
        messageDiv.innerHTML = `
            <div class="user-message">
                <div class="message-content">
                    ${ui.escapeHtml(content)}
                </div>
                <div class="message-time">${timestamp}</div>
            </div>
        `;
    } else {
        // AI 메시지 - 새로운 디자인
        let aiMessageContent = `
            <div class="ai-message">
                <div class="message-avatar">
                    <span class="material-icons">smart_toy</span>
                </div>
                <div class="message-body">
                    <div class="message-content">
                        ${ui.markdownToHtml(content)}
                    </div>
        `;
        
        // 추가 데이터가 있으면 컴포넌트로 표시
        if (data) {
            if (data.ideas && data.ideas.length > 0) {
                aiMessageContent += generateIdeasComponent(data.ideas, '💡 생성된 아이디어');
            }
            
            if (data.fused_ideas && data.fused_ideas.length > 0) {
                aiMessageContent += generateIdeasComponent(data.fused_ideas, '🔀 융합된 아이디어', 'fused-idea');
            }
            
            if (data.evaluated_ideas && data.evaluated_ideas.length > 0) {
                aiMessageContent += generateEvaluationsComponent(data.evaluated_ideas);
            }
            
            if (data.document || data.documentation) {
                const docData = data.document || data.documentation;
                aiMessageContent += generateDocumentationComponent(docData);
            }
            
            if (data.export_result) {
                aiMessageContent += generateExportResultComponent(data.export_result);
            }
        }
        
        aiMessageContent += `
                    <div class="message-footer">
                        <span class="message-time">${timestamp}</span>
                        <button class="message-copy-btn" onclick="copyMessageContent(this)">
                            <span class="material-icons">content_copy</span>
                        </button>
                    </div>
                </div>
            </div>
        `;
        
        messageDiv.innerHTML = aiMessageContent;
    }
    
    messagesContainer.appendChild(messageDiv);
    scrollToBottom();
}

/**
 * 아이디어 컴포넌트 생성
 */
function generateIdeasComponent(ideas, title, className = '') {
    return `
        <div class="ideas-container">
            <h4 class="ideas-title">${title}</h4>
            <div class="ideas-grid">
                ${ideas.map((idea, index) => `
                    <div class="idea-card ${className}" onclick="selectIdea(${index})">
                        <div class="idea-number">${index + 1}</div>
                        <div class="idea-content">${idea.title || idea.description || `아이디어 ${index + 1}`}</div>
                    </div>
                `).join('')}
            </div>
        </div>
    `;
}

/**
 * 평가 결과 컴포넌트 생성
 */
function generateEvaluationsComponent(evaluations) {
    return `
        <div class="evaluations-container">
            <h4 class="evaluations-title">📊 아이디어 평가 결과</h4>
            <div class="evaluations-grid">
                ${evaluations.map((evaluation, index) => {
                    const score = evaluation.overall_score || evaluation.score || 0;
                    const title = evaluation.metadata?.idea_title || `아이디어 ${index + 1}`;
                    return `
                        <div class="evaluation-card">
                            <div class="evaluation-header">
                                <div class="evaluation-title">${title}</div>
                                <div class="evaluation-score">${score}/10</div>
                            </div>
                            <div class="evaluation-bar">
                                <div class="evaluation-fill" style="width: ${score * 10}%"></div>
                            </div>
                        </div>
                    `;
                }).join('')}
            </div>
        </div>
    `;
}

/**
 * 문서화 컴포넌트 생성
 */
function generateDocumentationComponent(docData) {
    const docContent = docData.content || docData;
    const docTitle = docData.title || "생성된 문서";
    
    return `
        <div class="documentation-container">
            <h4 class="documentation-title">📝 ${docTitle}</h4>
            <div class="documentation-content">
                <div class="document-text">${ui.markdownToHtml(docContent)}</div>
            </div>
        </div>
    `;
}

/**
 * 내보내기 결과 컴포넌트 생성
 */
function generateExportResultComponent(exportResult) {
    const statusIcon = exportResult.success ? '✅' : '❌';
    const statusClass = exportResult.success ? 'bg-green-100 text-green-800 border-green-200' : 'bg-red-100 text-red-800 border-red-200';
    
    return `
        <div class="mt-3">
            <div class="${statusClass} border rounded-lg p-4">
                <h4 class="font-medium flex items-center gap-2 mb-2">
                    ${statusIcon} 문서 내보내기 결과
                </h4>
                <p><strong>플랫폼:</strong> ${exportResult.platform || 'Unknown'}</p>
                <p><strong>결과:</strong> ${exportResult.message}</p>
            </div>
        </div>
    `;
}

/**
 * 자동 스크롤 함수
 */
function scrollToBottom() {
    const messagesContainer = document.getElementById('chat-messages');
    if (messagesContainer) {
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }
}

/**
 * 메시지 복사 기능
 */
function copyMessageContent(button) {
    const messageContent = button.closest('.message-body').querySelector('.message-content');
    const text = messageContent.textContent || messageContent.innerText;
    
    navigator.clipboard.writeText(text).then(() => {
        // 복사 성공 피드백
        const originalIcon = button.querySelector('.material-icons');
        originalIcon.textContent = 'check';
        button.classList.add('copy-success');
        
        setTimeout(() => {
            originalIcon.textContent = 'content_copy';
            button.classList.remove('copy-success');
        }, 2000);
    }).catch(err => {
        console.error('복사 실패:', err);
        // 폴백: 수동 선택
        const range = document.createRange();
        range.selectNode(messageContent);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
    });
}

/**
 * 아이디어 선택 핸들러
 */
function selectIdea(index) {
    console.log('Selected idea:', index);
    // 추후 아이디어 상세 보기나 편집 기능 구현 가능
}

/**
 * 향상된 메시지 표시 기능 (타이핑 효과)
 */
function addMessageWithTyping(type, content, isHtml = false, delay = 50) {
    return new Promise((resolve) => {
        if (type === 'user') {
            addMessageToChat(content, type);
            resolve();
            return;
        }
        
        // AI 메시지의 경우 타이핑 효과 적용
        const messagesContainer = document.getElementById('chat-messages');
        const messageDiv = document.createElement('div');
        messageDiv.className = 'message';
        
        const timestamp = new Date().toLocaleTimeString('ko-KR', {
            hour: '2-digit',
            minute: '2-digit'
        });
        
        messageDiv.innerHTML = `
            <div class="ai-message">
                <div class="message-avatar">
                    <span class="material-icons">smart_toy</span>
                </div>
                <div class="message-body">
                    <div class="message-content">
                        <span class="typing-text"></span><span class="typing-cursor">|</span>
                    </div>
                    <div class="message-footer">
                        <span class="message-time">${timestamp}</span>
                        <button class="message-copy-btn" onclick="copyMessageContent(this)">
                            <span class="material-icons">content_copy</span>
                        </button>
                    </div>
                </div>
            </div>
        `;
        
        messagesContainer.appendChild(messageDiv);
        scrollToBottom();
        
        const typingText = messageDiv.querySelector('.typing-text');
        const typingCursor = messageDiv.querySelector('.typing-cursor');
        
        let i = 0;
        const text = isHtml ? content : ui.escapeHtml(content);
        
        function typeCharacter() {
            if (i < text.length) {
                typingText.innerHTML = text.slice(0, i + 1);
                i++;
                setTimeout(typeCharacter, delay);
            } else {
                typingCursor.remove();
                if (isHtml) {
                    typingText.innerHTML = content;
                }
                resolve();
            }
        }
        
        typeCharacter();
    });
}

/**
 * 알림 토스트 표시
 */
function showToast(message, type = 'info', duration = 3000) {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    
    const icon = {
        'success': 'check_circle',
        'error': 'error',
        'warning': 'warning',
        'info': 'info'
    }[type] || 'info';
    
    toast.innerHTML = `
        <div class="toast-content">
            <span class="material-icons toast-icon">${icon}</span>
            <span class="toast-message">${message}</span>
            <button class="toast-close" onclick="this.parentElement.parentElement.remove()">
                <span class="material-icons">close</span>
            </button>
        </div>
    `;
    
    document.body.appendChild(toast);
    
    // 애니메이션을 위한 지연
    setTimeout(() => toast.classList.add('toast-show'), 10);
    
    // 자동 제거
    setTimeout(() => {
        toast.classList.add('toast-hide');
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

// 전역으로 내보내기
window.BrainstormAPI = api;
window.UIUtils = ui;
window.events = events;
window.loadChatHistory = loadChatHistory;
window.addMessageToChat = addMessageToChat;
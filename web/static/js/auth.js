/**
 * 통합 인증 및 로그아웃 지원 JavaScript
 * Unified authentication and logout support
 */

class AuthManager {
    constructor() {
        this.baseUrl = window.location.origin;
        this.bearerToken = null;
    }

    /**
     * Bearer 토큰 설정
     * @param {string} token - JWT 토큰
     */
    setBearerToken(token) {
        this.bearerToken = token;
        // 로컬 스토리지에도 저장
        if (token) {
            localStorage.setItem('bearer_token', token);
        } else {
            localStorage.removeItem('bearer_token');
        }
    }

    /**
     * Bearer 토큰 가져오기
     * @returns {string|null} Bearer 토큰
     */
    getBearerToken() {
        if (!this.bearerToken) {
            this.bearerToken = localStorage.getItem('bearer_token');
        }
        return this.bearerToken;
    }

    /**
     * 쿠키에서 액세스 토큰 가져오기
     * @returns {string|null} 쿠키의 access_token
     */
    getCookieToken() {
        const cookies = document.cookie.split(';');
        for (let cookie of cookies) {
            const [name, value] = cookie.trim().split('=');
            if (name === 'access_token') {
                return decodeURIComponent(value);
            }
        }
        return null;
    }

    /**
     * 쿠키 설정
     * @param {string} name - 쿠키 이름
     * @param {string} value - 쿠키 값
     * @param {number} days - 만료 일수
     */
    setCookie(name, value, days = 7) {
        const expires = new Date();
        expires.setTime(expires.getTime() + (days * 24 * 60 * 60 * 1000));
        document.cookie = `${name}=${encodeURIComponent(value)};expires=${expires.toUTCString()};path=/`;
    }

    /**
     * 쿠키 삭제
     * @param {string} name - 쿠키 이름
     */
    deleteCookie(name) {
        document.cookie = `${name}=;expires=Thu, 01 Jan 1970 00:00:00 UTC;path=/`;
    }

    /**
     * 현재 인증 상태 확인
     * @returns {boolean} 인증 상태
     */
    isAuthenticated() {
        return !!(this.getBearerToken() || this.getCookieToken());
    }

    /**
     * API 요청을 위한 헤더 생성
     * @returns {Object} 헤더 객체
     */
    getAuthHeaders() {
        const headers = {
            'Content-Type': 'application/json'
        };

        const bearerToken = this.getBearerToken();
        if (bearerToken) {
            headers['Authorization'] = `Bearer ${bearerToken}`;
        }

        return headers;
    }

    /**
     * 설정 조회
     * @returns {Promise<Object>} 설정 데이터
     */
    async getSettings() {
        try {
            const response = await fetch(`${this.baseUrl}/settings`, {
                method: 'GET',
                headers: this.getAuthHeaders(),
                credentials: 'include' // 쿠키 포함
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            return data;
        } catch (error) {
            console.error('설정 조회 실패:', error);
            throw error;
        }
    }

    /**
     * 설정 저장
     * @param {Object} settings - 저장할 설정
     * @returns {Promise<Object>} 저장 결과
     */
    async saveSettings(settings) {
        try {
            const response = await fetch(`${this.baseUrl}/settings`, {
                method: 'POST',
                headers: this.getAuthHeaders(),
                credentials: 'include', // 쿠키 포함
                body: JSON.stringify({ settings })
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            return data;
        } catch (error) {
            console.error('설정 저장 실패:', error);
            throw error;
        }
    }

    /**
     * API 키 업데이트
     * @param {Object} apiKeys - 업데이트할 API 키들
     * @returns {Promise<Object>} 업데이트 결과
     */
    async updateApiKeys(apiKeys) {
        try {
            const response = await fetch(`${this.baseUrl}/settings/api-keys`, {
                method: 'PUT',
                headers: this.getAuthHeaders(),
                credentials: 'include', // 쿠키 포함
                body: JSON.stringify({ api_keys: apiKeys })
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            return data;
        } catch (error) {
            console.error('API 키 업데이트 실패:', error);
            throw error;
        }
    }

    /**
     * 로그아웃 (Bearer 토큰 우선, 쿠키 fallback)
     * @returns {Promise<Object>} 로그아웃 결과
     */
    async logout() {
        try {
            let response;

            // 1. Bearer 토큰이 있으면 Bearer 로그아웃 시도
            if (this.getBearerToken()) {
                console.log('Bearer 토큰 기반 로그아웃 시도...');
                response = await fetch(`${this.baseUrl}/users/logout`, {
                    method: 'POST',
                    headers: this.getAuthHeaders(),
                    credentials: 'include'
                });
            }

            // 2. Bearer 로그아웃 실패하거나 토큰이 없으면 쿠키 로그아웃 시도
            if (!response || !response.ok) {
                console.log('쿠키 기반 로그아웃 시도...');
                response = await fetch(`${this.baseUrl}/users/logout-cookie`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    credentials: 'include' // 쿠키 포함
                });
            }

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();

            // 로컬 토큰 및 쿠키 정리
            this.setBearerToken(null);
            this.deleteCookie('access_token');

            console.log('로그아웃 성공:', data.message);
            return data;

        } catch (error) {
            console.error('로그아웃 실패:', error);
            
            // 로그아웃 API 실패 시에도 로컬 토큰은 정리
            this.setBearerToken(null);
            this.deleteCookie('access_token');
            
            throw error;
        }
    }

    /**
     * 로그인 후 토큰 설정
     * @param {string} token - 로그인 후 받은 토큰
     * @param {boolean} useCookie - 쿠키 사용 여부
     */
    setAuthToken(token, useCookie = false) {
        if (useCookie) {
            this.setCookie('access_token', token);
        } else {
            this.setBearerToken(token);
        }
    }
}

// 전역 AuthManager 인스턴스
window.authManager = new AuthManager();

// DOM 로드 완료 후 초기화
document.addEventListener('DOMContentLoaded', function() {
    console.log('🔐 AuthManager 초기화 완료');
    
    // 기존 토큰이 있으면 복원
    const existingToken = window.authManager.getBearerToken();
    if (existingToken) {
        console.log('🔑 기존 Bearer 토큰 복원됨');
    }
    
    const cookieToken = window.authManager.getCookieToken();
    if (cookieToken) {
        console.log('🍪 쿠키 토큰 감지됨');
    }
});
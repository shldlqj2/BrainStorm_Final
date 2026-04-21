"""
MCP (Model Context Protocol) 연동 모듈 패키지
"""

from .mcp_client import get_mcp_manager, MCPClientManager

__all__ = [
    "get_mcp_manager",
    "MCPClientManager"
]
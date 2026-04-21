#!/usr/bin/env python3
"""
BrainStorm LangGraph 시각화 도구
- Mermaid 다이어그램 생성
- PNG 이미지 생성 (graphviz 설치 필요)
- 그래프 구조 분석
"""

import os
import sys
from pathlib import Path

# 프로젝트 루트를 sys.path에 추가
project_root = Path(__file__).parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from workflows.official_supervisor import OfficialSupervisorWorkflow


def save_mermaid_diagram(workflow: OfficialSupervisorWorkflow, output_path: str = "graph_diagram.md"):
    """
    Mermaid 다이어그램을 마크다운 파일로 저장
    """
    try:
        # 그래프 구조 가져오기
        graph = workflow.graph
        
        # Mermaid 형식으로 변환
        mermaid_code = graph.get_graph().draw_mermaid()
        
        # 마크다운 형식으로 저장
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# BrainStorm LangGraph 구조\n\n")
            f.write("## 에이전트 구조 다이어그램\n\n")
            f.write("```mermaid\n")
            f.write(mermaid_code)
            f.write("\n```\n\n")
            f.write("## 노드 설명\n\n")
            f.write("- **supervisor**: 사용자 요청을 분석하여 적절한 워커로 라우팅\n")
            f.write("- **ideagen**: 아이디어 생성 전문 에이전트\n")
            f.write("- **ideaeval**: 아이디어 평가 전문 에이전트\n")
            f.write("- **ideafusion**: 아이디어 융합 전문 에이전트\n")
            f.write("- **documentation**: 문서화 및 Notion 저장 에이전트\n")
            f.write("- **interaction**: 브레인스토밍 진행자 에이전트\n")
        
        print(f"✅ Mermaid 다이어그램이 {output_path}에 저장되었습니다.")
        return mermaid_code
        
    except Exception as e:
        print(f"❌ Mermaid 다이어그램 생성 실패: {e}")
        return None


def save_png_image(workflow: OfficialSupervisorWorkflow, output_path: str = "graph_diagram.png"):
    """
    PNG 이미지로 그래프 저장 (graphviz 필요)
    """
    try:
        # 그래프 구조 가져오기
        graph = workflow.graph
        
        # PNG 형식으로 저장
        png_data = graph.get_graph().draw_mermaid_png()
        
        with open(output_path, 'wb') as f:
            f.write(png_data)
        
        print(f"✅ PNG 이미지가 {output_path}에 저장되었습니다.")
        return True
        
    except ImportError as e:
        print(f"⚠️  PNG 생성을 위해 필요한 패키지가 설치되지 않았습니다: {e}")
        print("다음 명령어로 설치해주세요:")
        print("pip install pygraphviz")
        print("또는 시스템에 graphviz를 설치해주세요:")
        print("Ubuntu/Debian: sudo apt-get install graphviz graphviz-dev")
        print("macOS: brew install graphviz")
        print("Windows: choco install graphviz")
        return False
        
    except Exception as e:
        print(f"❌ PNG 이미지 생성 실패: {e}")
        return False


def print_graph_info(workflow: OfficialSupervisorWorkflow):
    """
    그래프 구조 정보 출력
    """
    try:
        graph = workflow.graph.get_graph()
        
        print("\n📊 LangGraph 구조 분석")
        print("=" * 50)
        
        # 노드 정보
        nodes = graph.nodes()
        print(f"\n🔵 노드 목록 ({len(nodes)}개):")
        for node in nodes:
            print(f"  - {node}")
        
        # 엣지 정보
        edges = graph.edges()
        print(f"\n🔗 엣지 목록 ({len(edges)}개):")
        for edge in edges:
            print(f"  - {edge[0]} → {edge[1]}")
        
        # 진입점과 종료점
        print(f"\n🎯 진입점: supervisor")
        print(f"🏁 종료점: interaction → END")
        
        print("\n💡 워크플로우 흐름:")
        print("  1. supervisor가 사용자 요청을 분석")
        print("  2. 적절한 worker로 라우팅")
        print("  3. worker가 작업 수행")
        print("  4. interaction이 결과 정리 및 다음 단계 제안")
        print("  5. 세션 종료")
        
    except Exception as e:
        print(f"❌ 그래프 정보 분석 실패: {e}")


def main():
    """
    메인 실행 함수
    """
    print("🚀 BrainStorm LangGraph 시각화 도구")
    print("=" * 50)
    
    try:
        # 워크플로우 인스턴스 생성
        print("📝 워크플로우 초기화 중...")
        workflow = OfficialSupervisorWorkflow()
        print("✅ 워크플로우 초기화 완료")
        
        # 그래프 정보 출력
        print_graph_info(workflow)
        
        # Mermaid 다이어그램 생성
        print("\n📋 Mermaid 다이어그램 생성 중...")
        mermaid_code = save_mermaid_diagram(workflow, "brainstorm_graph.md")
        
        # PNG 이미지 생성 시도
        print("\n🖼️  PNG 이미지 생성 중...")
        png_success = save_png_image(workflow, "brainstorm_graph.png")
        
        print("\n" + "=" * 50)
        print("🎉 시각화 완료!")
        
        if mermaid_code:
            print(f"📄 Mermaid 파일: brainstorm_graph.md")
            
        if png_success:
            print(f"🖼️  PNG 이미지: brainstorm_graph.png")
        else:
            print("⚠️  PNG 생성 실패 - Mermaid 파일을 온라인 도구에서 사용하세요:")
            print("   https://mermaid.live/")
            print("   https://mermaid-js.github.io/mermaid-live-editor/")
        
        # Mermaid 코드도 콘솔에 출력
        if mermaid_code:
            print(f"\n📊 Mermaid 코드:")
            print("-" * 30)
            print(mermaid_code)
            print("-" * 30)
        
    except Exception as e:
        print(f"❌ 시각화 프로세스 실패: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main() 
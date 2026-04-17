#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
complete_workflow.py —— 完整工作流测试

测试包含AST构建的完整工作流。
"""

from sql_workflow import MultiTurnSQLAssistant
import json

def main():
    """测试多轮对话SQL生成"""
    assistant = MultiTurnSQLAssistant()
    
    # 测试问题
    test_question = "请对比2023和2024Q3长洲船闸的过闸艘次"
    
    print("="*80)
    print("🚀 多轮对话SQL生成助手")
    print("="*80)
    print(f"测试问题：{test_question}")
    print("="*80)
    
    # 运行多轮对话
    assistant.run_conversation(test_question)

def demo_conversation():
    """演示多轮对话"""
    assistant = MultiTurnSQLAssistant()
    
    print("="*80)
    print("🎯 多轮对话SQL生成演示")
    print("="*80)
    print("输入 'quit' 或 '退出' 结束对话")
    print("输入 '生成SQL' 或 '生成' 直接生成SQL")
    print("="*80)
    
    # 获取用户输入
    initial_question = input("请输入您的查询问题：")
    if initial_question.strip():
        assistant.run_conversation(initial_question)
    else:
        print("未输入问题，程序结束。")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        demo_conversation()
    else:
        main()

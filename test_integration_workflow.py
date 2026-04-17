#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
test_integration_workflow.py —— 测试集成工作流
"""

from integration_workflow import IntegrationWorkflow
import json

def test_simple_workflow():
    """测试简单工作流"""
    print("="*80)
    print("🚀 集成工作流测试")
    print("="*80)
    
    # 创建集成工作流
    workflow = IntegrationWorkflow(model_name="qwen2.5:32b", max_rounds=3)
    
    # 测试问题
    test_question = "请对比2023和2024年Q3长洲船闸的过闸艘次"
    
    print(f"📝 测试问题：{test_question}")
    print("="*80)
    
    try:
        # 启动工作流
        print("🚀 启动工作流...")
        session_id = workflow.start_workflow(test_question)
        
        if session_id:
            print(f"✅ 工作流启动成功，会话ID：{session_id}")
            
            # 运行交互式确认
            print("\n🔄 开始交互式确认...")
            success = workflow.run_interactive_confirmation(session_id)
            
            if success:
                print(f"\n🎉 工作流完成：{session_id}")
                
                # 显示工作流状态
                status = workflow.get_workflow_status(session_id)
                print(f"\n📊 工作流状态：")
                print(json.dumps(status, ensure_ascii=False, indent=2))
                
                # 显示工作流摘要
                summary = workflow.get_workflow_summary(session_id)
                print(f"\n📋 工作流摘要：")
                print(json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(f"\n❌ 工作流失败：{session_id}")
        else:
            print("❌ 工作流启动失败")
            
    except Exception as e:
        print(f"❌ 测试失败：{e}")

def test_multiple_questions():
    """测试多个问题"""
    print("\n" + "="*80)
    print("🧪 多问题测试")
    print("="*80)
    
    workflow = IntegrationWorkflow(model_name="qwen2.5:32b", max_rounds=2)
    
    test_questions = [
        "请对比2023和2024年Q3长洲船闸的过闸艘次",
        "分析2024年各月份长洲船闸的货物吞吐量趋势",
        "统计2024年Q1长洲船闸的过闸艘次和货物吨位"
    ]
    
    for i, question in enumerate(test_questions, 1):
        print(f"\n{'='*60}")
        print(f"🧪 测试问题 {i}：{question}")
        print(f"{'='*60}")
        
        try:
            session_id = workflow.start_workflow(question)
            if session_id:
                print(f"✅ 工作流启动成功：{session_id}")
                # 这里可以添加更多的测试逻辑
            else:
                print("❌ 工作流启动失败")
        except Exception as e:
            print(f"❌ 测试失败：{e}")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        if sys.argv[1] == "multiple":
            test_multiple_questions()
        else:
            print("可用参数：multiple")
    else:
        test_simple_workflow()

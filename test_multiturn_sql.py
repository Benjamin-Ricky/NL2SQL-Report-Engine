#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
test_multiturn_sql.py —— 多轮对话SQL生成测试

测试重构后的多轮对话SQL生成系统
"""

from sql_workflow import MultiTurnSQLAssistant

def test_multiturn_sql():
    """测试多轮对话SQL生成"""
    print("="*80)
    print("🧪 多轮对话SQL生成测试")
    print("="*80)
    
    # 创建助手
    assistant = MultiTurnSQLAssistant()
    
    # 测试问题
    test_question = "请对比2023和2024Q3长洲船闸的过闸艘次"
    
    print(f"测试问题：{test_question}")
    print("="*80)
    
    # 测试意图提取
    print("1. 测试意图提取...")
    if assistant.extract_intent(test_question):
        print("✅ 意图提取成功")
        print(f"   任务类型：{assistant.query_info['intent']['task_type']}")
        print(f"   统计对象：{assistant.query_info['intent']['target_entity']}")
        print(f"   约束条件：{assistant.query_info['intent']['constraints']}")
    else:
        print("❌ 意图提取失败")
        return
    
    # 测试字段候选获取
    print("\n2. 测试字段候选获取...")
    caliber_options = assistant.get_field_candidates(test_question)
    if caliber_options.get("field_candidates"):
        print("✅ 字段候选获取成功")
        print(f"   指标候选：{caliber_options.get('metrics', [])}")
        print(f"   分组候选：{caliber_options.get('groups', [])}")
        print(f"   对比候选：{caliber_options.get('compares', [])}")
        print(f"   澄清候选：{caliber_options.get('clarifications', [])}")
        print(f"   字段候选数量：{len(caliber_options.get('field_candidates', []))}")
    else:
        print("❌ 字段候选获取失败")
        return
    
    # 测试确认映射构建
    print("\n3. 测试确认映射构建...")
    confirm_map = assistant.build_confirm_map({})
    if confirm_map:
        print("✅ 确认映射构建成功")
        for key, value in confirm_map.items():
            print(f"   {key}: {value}")
    else:
        print("❌ 确认映射构建失败")
        return
    
    # 测试SQL生成
    print("\n4. 测试SQL生成...")
    sql, ast = assistant.generate_sql()
    if sql:
        print("✅ SQL生成成功")
        print(f"   SQL长度：{len(sql)}个字符")
        print(f"   SQL内容：\n{sql}")
    else:
        print("❌ SQL生成失败")
        return
    
    print("\n" + "="*80)
    print("🎉 所有测试通过！多轮对话SQL生成系统工作正常")
    print("="*80)

if __name__ == "__main__":
    test_multiturn_sql()

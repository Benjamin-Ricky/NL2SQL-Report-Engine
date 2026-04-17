#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
最终测试脚本 - 验证时间筛选功能是否完全修复
"""

import json
from field_matcher import FieldMatcher, FieldMatch
from ast_to_sql import program_to_sql
from intent_parser import IntentParser

def test_time_filtering():
    """测试时间筛选功能"""
    print("🧪 开始最终测试 - 时间筛选功能")
    print("=" * 60)
    
    # 1. 创建测试查询
    query = "长洲船闸2023年和2024年第三季度的过闸船舶数量"
    print(f"📝 测试查询: {query}")
    print()
    
    # 2. 初始化FieldMatcher和IntentParser
    matcher = FieldMatcher()
    intent_parser = IntentParser()
    
    # 3. 解析意图
    intent_result = intent_parser.parse_intent(query)
    print("🎯 解析的意图:")
    print(f"  - 实体: {intent_result.get('entities', [])}")
    print(f"  - 指标: {intent_result.get('metrics', [])}")
    print(f"  - 时间条件: {intent_result.get('time_conditions', {})}")
    print(f"  - 状态条件: {intent_result.get('status_conditions', {})}")
    print()
    
    # 4. 设置意图到AST构建器
    ast_builder = matcher.ast_builder
    ast_builder.set_intent(intent_result, [])
    
    # 5. 应用各种字段
    # 实体字段
    entity_field = FieldMatch(
        table_name="ZH_DWS.DWS_SHIPLOCK_DATA",
        field_name="STATION_ID",
        field_comment="船闸ID",
        field_category="核心",
        business_relation="长洲船闸"
    )
    ast_builder.apply_field(entity_field)
    
    # 指标字段
    metric_field = FieldMatch(
        table_name="ZH_DWS.DWS_SHIPLOCK_DATA",
        field_name="STATION_ID",
        field_comment="过闸船舶数量",
        field_category="计算",
        business_relation="过闸船舶数量"
    )
    ast_builder.apply_field(metric_field)
    
    # 时间字段 - 修改为筛选类别以触发时间条件应用
    time_field = FieldMatch(
        table_name="ZH_DWS.DWS_SHIPLOCK_DATA",
        field_name="PASS_TIME",
        field_comment="过闸时间",
        field_category="筛选",  # 改为筛选类别
        business_relation="筛选条件"  # 改为筛选条件
    )
    ast_builder.apply_field(time_field)
    
    # 6. 生成最终SQL
    ast = ast_builder.program
    sql = program_to_sql(ast)
    
    print("📝 生成的SQL:")
    print(sql)
    print()
    
    # 7. 验证SQL中的关键组件
    print("✅ SQL验证:")
    
    # 检查年份条件
    has_year_2023 = "TO_CHAR(ZH_DWS.DWS_SHIPLOCK_DATA.PASS_TIME, 'yyyy') = '2023'" in sql
    has_year_2024 = "TO_CHAR(ZH_DWS.DWS_SHIPLOCK_DATA.PASS_TIME, 'yyyy') = '2024'" in sql
    has_year_or = has_year_2023 and has_year_2024 and " OR " in sql
    
    # 检查季度条件
    has_quarter_q3 = "TO_CHAR(ZH_DWS.DWS_SHIPLOCK_DATA.PASS_TIME, 'Q') = '3'" in sql
    
    # 检查实体条件
    has_entity_filter = "ZH_DWS.DWS_SHIPLOCK_DATA.STATION_ID = 'CZ'" in sql
    
    # 检查聚合函数
    has_count = "COUNT(" in sql
    
    print(f"  - 2023年条件: {'✅' if has_year_2023 else '❌'}")
    print(f"  - 2024年条件: {'✅' if has_year_2024 else '❌'}")
    print(f"  - 年份OR逻辑: {'✅' if has_year_or else '❌'}")
    print(f"  - Q3季度条件: {'✅' if has_quarter_q3 else '❌'}")
    print(f"  - 长洲船闸筛选: {'✅' if has_entity_filter else '❌'}")
    print(f"  - COUNT聚合: {'✅' if has_count else '❌'}")
    
    # 8. 总体评估
    all_conditions_met = all([
        has_year_2023, has_year_2024, has_year_or,
        has_quarter_q3, has_entity_filter, has_count
    ])
    
    print()
    print("🎉 最终结果:")
    if all_conditions_met:
        print("✅ 时间筛选功能修复成功！所有条件都正确应用。")
        print("   - 年份筛选: 2023年和2024年 (OR逻辑)")
        print("   - 季度筛选: 第三季度")
        print("   - 实体筛选: 长洲船闸")
        print("   - 指标计算: 过闸船舶数量统计")
    else:
        print("❌ 仍有问题需要解决")
        
    return all_conditions_met

if __name__ == "__main__":
    success = test_time_filtering()
    exit(0 if success else 1)
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from intent_parser import IntentParser
from field_matcher import FieldMatcher, FieldMatch
from ast_to_sql import program_to_sql

def debug_time_filtering():
    """调试时间筛选功能"""
    
    # 用户查询
    question = "请对比2023和2024年Q3长洲船闸的过闸艘次"
    
    print(f"🔍 调试查询: {question}")
    print("=" * 60)
    
    # 1. 解析意图
    parser = IntentParser()
    intent_result = parser.parse_intent(question)
    
    print("📋 解析的意图:")
    print(f"  - entity: {intent_result.get('entity')}")
    print(f"  - metrics: {intent_result.get('metrics')}")
    print(f"  - time_conditions: {intent_result.get('time_conditions')}")
    print(f"  - group_by: {intent_result.get('group_by')}")
    print()
    
    # 2. 创建FieldMatcher和AstIncrementalBuilder
    matcher = FieldMatcher()
    ast_builder = matcher.ast_builder
    # set_intent是AstIncrementalBuilder的方法
    ast_builder.set_intent(intent_result, [])
    
    # 3. 应用字段（模拟用户确认过程）
    # 首先应用实体字段
    entity_field = FieldMatch(
        table_name='ZH_DWS.DWS_SHIPLOCK_DATA',
        field_name='STATION_ID',
        field_comment='船闸站点ID',
        field_category='筛选字段',
        business_relation='筛选条件'
    )
    ast_builder.apply_field(entity_field)
    
    # 应用指标字段
    metric_field = FieldMatch(
        table_name='ZH_DWS.DWS_SHIPLOCK_DATA',
        field_name='STATION_ID',
        field_comment='船闸站点ID（用于计数）',
        field_category='核心字段',
        business_relation='直接统计'
    )
    ast_builder.apply_field(metric_field)
    
    # 应用时间字段
    time_field = FieldMatch(
        table_name='ZH_DWS.DWS_SHIPLOCK_DATA',
        field_name='PASS_TIME',
        field_comment='过闸时间',
        field_category='筛选字段',
        business_relation='筛选条件'
    )
    ast_builder.apply_field(time_field)
    
    # 应用状态字段（假设用户选择了"调度中"）
    status_field = FieldMatch(
        table_name='ZH_DWS.DWS_SHIPLOCK_DATA',
        field_name='CURRSTATE_NAME',
        field_comment='当前状态名称',
        field_category='筛选字段',
        business_relation='筛选条件'
    )
    ast_builder.apply_field(status_field)
    
    print("🔧 应用字段后的AST:")
    ast = ast_builder.program
    select_stmt = ast["statements"][0]
    print(f"  - SELECT: {select_stmt.get('projections', [])}")
    print(f"  - FROM: {select_stmt.get('from', {}).get('relations', [])}")
    print(f"  - WHERE: {select_stmt.get('where')}")
    print(f"  - GROUP BY: {select_stmt.get('group_by', [])}")
    print()
    
    # 4. 生成SQL
    sql = program_to_sql(ast)
    print("📝 生成的SQL:")
    print(sql)
    print()
    
    # 5. 检查时间条件是否存在
    has_year_condition = "TO_CHAR" in sql and "yyyy" in sql
    has_quarter_condition = "TO_CHAR" in sql and "'Q'" in sql
    
    print("✅ 时间条件检查:")
    print(f"  - 年份条件: {'存在' if has_year_condition else '❌ 缺失'}")
    print(f"  - 季度条件: {'存在' if has_quarter_condition else '❌ 缺失'}")
    
    if not (has_year_condition and has_quarter_condition):
        print("\n⚠️  时间条件缺失！检查_apply_time_from_cached_intent是否被正确调用")
        
        # 检查缓存的意图
        print(f"\n🔍 缓存的意图: {ast_builder._cached_intent}")
        print(f"🔍 时间列名: {ast_builder.time_column_name}")
        print(f"🔍 时间已应用标志: {ast_builder._time_applied}")

if __name__ == "__main__":
    debug_time_filtering()
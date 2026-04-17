#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
table_field_selector.py —— 表字段选择器

整合第二步（表选择）和第三步（字段选择），形成完整的表字段选择流程。
"""

from intent_extractor import IntentExtractor, QueryIntent
from table_selector import TableSelector, TableSelection
from field_selector import FieldSelector, FieldSelection
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
import json

class TableFieldSelection(BaseModel):
    """表字段选择结果"""
    intent: QueryIntent  # 查询意图
    table_selection: TableSelection  # 表选择结果
    field_selection: FieldSelection  # 字段选择结果
    sql_structure: Dict[str, Any]  # SQL结构信息

class TableFieldSelector:
    """表字段选择器"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化表字段选择器"""
        self.intent_extractor = IntentExtractor(model_name)
        self.table_selector = TableSelector(model_name)
        self.field_selector = FieldSelector(model_name)
        
    def select_table_and_fields(self, question: str) -> TableFieldSelection:
        """完整的表字段选择流程"""
        
        # 第一步：提取查询意图
        print("第一步：提取查询意图...")
        intent = self.intent_extractor.extract_intent(question)
        print(f"意图提取完成：{intent.abstract_intent}")
        
        # 第二步：选择数据表
        print("\n第二步：选择数据表...")
        intent_data = {
            "task_type": intent.task_type,
            "target_entity": intent.target_entity,
            "constraints": intent.constraints,
            "abstract_intent": intent.abstract_intent
        }
        
        table_selection = self.table_selector.select_table(intent_data)
        print(f"表选择完成：{table_selection.selected_table}")
        
        # 第三步：选择字段
        print("\n第三步：选择字段...")
        field_selection = self.field_selector.select_fields(intent_data, table_selection.selected_table)
        print(f"字段选择完成：{len(field_selection.select_fields)}个SELECT字段，{len(field_selection.where_conditions)}个WHERE条件")
        
        # 构建SQL结构信息
        sql_structure = self._build_sql_structure(table_selection, field_selection)
        
        return TableFieldSelection(
            intent=intent,
            table_selection=table_selection,
            field_selection=field_selection,
            sql_structure=sql_structure
        )
    
    def _build_sql_structure(self, table_selection: TableSelection, field_selection: FieldSelection) -> Dict[str, Any]:
        """构建SQL结构信息"""
        return {
            "select_clause": {
                "fields": field_selection.select_fields,
                "description": "查询字段列表"
            },
            "from_clause": {
                "table": table_selection.selected_table,
                "description": "数据来源表"
            },
            "where_clause": {
                "conditions": field_selection.where_conditions,
                "description": "过滤条件"
            },
            "group_by_clause": {
                "fields": field_selection.group_by_fields,
                "description": "分组字段"
            },
            "sql_summary": {
                "operation": "统计查询",
                "target": table_selection.selected_table,
                "purpose": "根据意图生成SQL查询"
            }
        }
    
    def print_selection_summary(self, selection: TableFieldSelection):
        """打印选择结果摘要"""
        print("\n" + "="*60)
        print("表字段选择结果摘要")
        print("="*60)
        
        print(f"\n📋 查询意图：")
        print(f"   任务类型：{selection.intent.task_type}")
        print(f"   统计对象：{selection.intent.target_entity}")
        print(f"   约束条件：{selection.intent.constraints}")
        print(f"   抽象意图：{selection.intent.abstract_intent}")
        
        print(f"\n🗂️  表选择结果：")
        print(f"   选中表：{selection.table_selection.selected_table}")
        print(f"   置信度：{selection.table_selection.confidence:.2f}")
        print(f"   选择理由：{selection.table_selection.reasoning}")
        
        print(f"\n📊 字段选择结果：")
        print(f"   SELECT字段：{selection.field_selection.select_fields}")
        print(f"   WHERE条件：{len(selection.field_selection.where_conditions)}个条件")
        for i, condition in enumerate(selection.field_selection.where_conditions, 1):
            print(f"     {i}. {condition.get('field', '')} {condition.get('operator', '')} {condition.get('value', '')} ({condition.get('description', '')})")
        print(f"   GROUP BY字段：{selection.field_selection.group_by_fields}")
        print(f"   选择理由：{selection.field_selection.reasoning}")
        
        print(f"\n🔧 SQL结构信息：")
        print(f"   操作类型：{selection.sql_structure['sql_summary']['operation']}")
        print(f"   目标表：{selection.sql_structure['sql_summary']['target']}")
        print(f"   查询目的：{selection.sql_structure['sql_summary']['purpose']}")

def main():
    """测试完整的表字段选择流程"""
    selector = TableFieldSelector()
    
    # 测试问题
    test_question = "昨天长洲船闸过闸的船舶数量是多少？"
    
    print(f"测试问题：{test_question}")
    print("="*60)
    
    # 执行完整的表字段选择流程
    selection = selector.select_table_and_fields(test_question)
    
    # 打印结果摘要
    selector.print_selection_summary(selection)

if __name__ == "__main__":
    main()

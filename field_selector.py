#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
field_selector.py —— 字段选择器

根据查询意图和选定的表，选择正确的字段用于查询。
"""

from langchain_ollama import ChatOllama
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
import json
from schema_data import get_schema_info, get_station_mapping

class FieldSelection(BaseModel):
    """字段选择结果"""
    select_fields: List[str]  # SELECT字段列表
    where_conditions: List[Dict[str, Any]]  # WHERE条件列表
    group_by_fields: List[str]  # GROUP BY字段列表
    reasoning: str  # 选择理由

class FieldSelector:
    """字段选择器"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化字段选择器"""
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        self.schema = get_schema_info()
        self.station_mapping = get_station_mapping()
        
    def get_table_schema(self, table_name: str) -> Dict[str, Any]:
        """获取指定表的Schema信息"""
        for table in self.schema["tables"]:
            if table["name"] == table_name:
                return table
        return {}
        
    def select_fields(self, intent_data: Dict[str, Any], selected_table: str) -> FieldSelection:
        """根据意图和选定的表选择字段"""
        
        # 获取表的Schema信息
        table_schema = self.get_table_schema(selected_table)
        if not table_schema:
            return FieldSelection(
                select_fields=[],
                where_conditions=[],
                group_by_fields=[],
                reasoning="未找到表Schema信息"
            )
        
        # 格式化表字段信息
        fields_text = f"表名：{table_schema['name']}\n"
        fields_text += f"说明：{table_schema['comment']}\n"
        fields_text += "字段列表：\n"
        
        for field in table_schema['fields']:
            fields_text += f"  - {field['name']} ({field['type']}): {field['comment']}\n"
        
        # 构建提示词
        prompt = f"""
你是一个专业的SQL字段选择专家。请根据查询意图和表结构，选择正确的字段。

查询意图信息：
- 任务类型：{intent_data.get('task_type', '')}
- 统计对象：{intent_data.get('target_entity', '')}
- 约束条件：{intent_data.get('constraints', {})}
- 抽象意图：{intent_data.get('abstract_intent', '')}

选定的表：{selected_table}

{fields_text}

请分析并选择：
1. SELECT字段：用于查询结果的字段
2. WHERE条件：用于过滤数据的条件
3. GROUP BY字段：用于分组的字段（如果需要）

请以JSON格式返回分析结果：
{{
    "select_fields": ["字段1", "字段2"],
    "where_conditions": [
        {{"field": "字段名", "operator": "操作符", "value": "值", "description": "条件描述"}}
    ],
    "group_by_fields": ["分组字段1", "分组字段2"],
    "reasoning": "选择理由，详细说明每个字段和条件的选择原因"
}}

选择原则：
1. SELECT字段要满足查询目标（如COUNT需要统计字段）
2. WHERE条件要准确对应约束条件（时间、地点、状态等）
3. 考虑业务逻辑的合理性
4. 字段类型要匹配操作需求
"""

        try:
            response = self.llm.invoke(prompt)
            result_text = response.content.strip()
            
            # 清理响应文本
            if result_text.startswith('```json'):
                result_text = result_text.replace('```json', '').replace('```', '').strip()
            elif result_text.startswith('```'):
                result_text = result_text.replace('```', '').strip()
            
            result_data = json.loads(result_text)
            
            return FieldSelection(
                select_fields=result_data.get('select_fields', []),
                where_conditions=result_data.get('where_conditions', []),
                group_by_fields=result_data.get('group_by_fields', []),
                reasoning=result_data.get('reasoning', '')
            )
            
        except Exception as e:
            # 如果解析失败，返回默认选择
            return FieldSelection(
                select_fields=["COUNT(*) as ship_count"],
                where_conditions=[
                    {"field": "STATION_ID", "operator": "=", "value": "'CZ'", "description": "长洲船闸"},
                    {"field": "PASS_TIME", "operator": ">=", "value": "TRUNC(SYSDATE - 1)", "description": "昨天开始"},
                    {"field": "PASS_TIME", "operator": "<", "value": "TRUNC(SYSDATE)", "description": "今天之前"}
                ],
                group_by_fields=[],
                reasoning=f"解析失败，使用默认字段选择：{str(e)}"
            )

def main():
    """测试字段选择功能"""
    selector = FieldSelector()
    
    # 模拟意图数据和表选择结果
    test_intent = {
        "task_type": "COUNT",
        "target_entity": "船舶",
        "constraints": {
            "time": "昨天",
            "location": "长洲船闸"
        },
        "abstract_intent": "统计昨天长洲船闸过闸的船舶数量"
    }
    
    selected_table = "ZH_DWS.DWS_SHIPLOCK_DATA"
    
    print("查询意图：")
    print(f"任务类型：{test_intent['task_type']}")
    print(f"统计对象：{test_intent['target_entity']}")
    print(f"约束条件：{test_intent['constraints']}")
    print(f"选定表：{selected_table}")
    print("=" * 50)
    
    selection = selector.select_fields(test_intent, selected_table)
    
    print("字段选择结果：")
    print(f"SELECT字段：{selection.select_fields}")
    print(f"WHERE条件：{selection.where_conditions}")
    print(f"GROUP BY字段：{selection.group_by_fields}")
    print(f"选择理由：{selection.reasoning}")

if __name__ == "__main__":
    main()

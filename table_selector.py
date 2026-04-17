#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
table_selector.py —— 数据表选择器

根据查询意图和数据库Schema，选择最相关的数据表。
"""

from langchain_ollama import ChatOllama
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
import json
from schema_data import get_schema_info, format_schema_for_llm, get_station_mapping

class TableSelection(BaseModel):
    """表选择结果"""
    selected_table: str  # 选中的表名
    confidence: float  # 置信度 (0-1)
    reasoning: str  # 选择理由
    relevant_fields: List[str]  # 相关字段列表

class TableSelector:
    """表选择器"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化表选择器"""
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        self.schema = get_schema_info()
        self.station_mapping = get_station_mapping()
        
    def select_table(self, intent_data: Dict[str, Any]) -> TableSelection:
        """根据意图选择最相关的表"""
        
        # 格式化Schema信息
        schema_text = format_schema_for_llm()
        
        # 构建提示词
        prompt = f"""
你是一个专业的数据库表选择专家。请根据查询意图和数据库Schema，选择最相关的数据表。

查询意图信息：
- 任务类型：{intent_data.get('task_type', '')}
- 统计对象：{intent_data.get('target_entity', '')}
- 约束条件：{intent_data.get('constraints', {})}
- 抽象意图：{intent_data.get('abstract_intent', '')}

{schema_text}

请分析每个表与查询意图的相关性，选择最合适的表。

请以JSON格式返回分析结果：
{{
    "selected_table": "选中的表名",
    "confidence": 0.95,
    "reasoning": "选择理由，说明为什么这个表最相关",
    "relevant_fields": ["相关字段1", "相关字段2", "相关字段3"]
}}

选择标准：
1. 表的数据内容与查询目标最匹配
2. 表包含查询所需的关键字段
3. 表的数据粒度适合查询需求
4. 考虑业务逻辑的合理性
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
            
            return TableSelection(
                selected_table=result_data.get('selected_table', ''),
                confidence=float(result_data.get('confidence', 0.0)),
                reasoning=result_data.get('reasoning', ''),
                relevant_fields=result_data.get('relevant_fields', [])
            )
            
        except Exception as e:
            # 如果解析失败，返回默认选择
            return TableSelection(
                selected_table="ZH_DWS.DWS_SHIPLOCK_DATA",
                confidence=0.5,
                reasoning=f"解析失败，使用默认表选择：{str(e)}",
                relevant_fields=["SHIP_ID", "STATION_ID", "PASS_TIME"]
            )

def main():
    """测试表选择功能"""
    selector = TableSelector()
    
    # 模拟意图数据
    test_intent = {
        "task_type": "COUNT",
        "target_entity": "船舶",
        "constraints": {
            "time": "昨天",
            "location": "长洲船闸"
        },
        "abstract_intent": "统计昨天长洲船闸过闸的船舶数量"
    }
    
    print("查询意图：")
    print(f"任务类型：{test_intent['task_type']}")
    print(f"统计对象：{test_intent['target_entity']}")
    print(f"约束条件：{test_intent['constraints']}")
    print("=" * 50)
    
    selection = selector.select_table(test_intent)
    
    print("表选择结果：")
    print(f"选中表：{selection.selected_table}")
    print(f"置信度：{selection.confidence}")
    print(f"选择理由：{selection.reasoning}")
    print(f"相关字段：{selection.relevant_fields}")

if __name__ == "__main__":
    main()

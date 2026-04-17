#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
intent_extractor.py —— 自然语言问题意图理解

使用大模型理解自然语言查询，识别核心任务类型、统计对象和约束条件。
"""

from langchain_ollama import ChatOllama
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
import json
from prompts.prompts import INTENT_EXTRACTOR

class QueryIntent(BaseModel):
    """查询意图的结构化表示"""
    task_type: str  # 核心任务类型：COUNT, SUM, AVG, MAX, MIN, LIST等
    target_entity: str  # 统计对象：船舶、货物、船闸等
    constraints: Dict[str, Any]  # 约束条件：时间、地点、状态等
    abstract_intent: str  # 抽象意图描述

class IntentExtractor:
    """意图提取器"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化意图提取器"""
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        
    def extract_intent(self, question: str) -> QueryIntent:
        """提取问题意图"""
        try:
            # 格式化提示词，将问题插入到模板中
            formatted_prompt = INTENT_EXTRACTOR.format(question=question)
            response = self.llm.invoke(formatted_prompt)
            result_text = response.content.strip()
            
            # 尝试解析JSON响应
            if result_text.startswith('```json'):
                result_text = result_text.replace('```json', '').replace('```', '').strip()
            elif result_text.startswith('```'):
                result_text = result_text.replace('```', '').strip()
            
            intent_data = json.loads(result_text)
            
            return QueryIntent(
                task_type=intent_data.get('task_type', ''),
                target_entity=intent_data.get('target_entity', ''),
                constraints=intent_data.get('constraints', {}),
                abstract_intent=intent_data.get('abstract_intent', '')
            )
            
        except Exception as e:
            # 如果解析失败，返回默认结构
            return QueryIntent(
                task_type="UNKNOWN",
                target_entity="",
                constraints={},
                abstract_intent=f"无法解析问题：{question}"
            )

def main():
    """测试意图提取功能"""
    extractor = IntentExtractor()
    
    # 测试问题
    test_question = "昨天长洲船闸过闸的船舶数量是多少？"
    
    print(f"问题：{test_question}")
    print("=" * 50)
    
    intent = extractor.extract_intent(test_question)
    
    print("意图分析结果：")
    print(f"任务类型：{intent.task_type}")
    print(f"统计对象：{intent.target_entity}")
    print(f"约束条件：{intent.constraints}")
    print(f"抽象意图：{intent.abstract_intent}")

if __name__ == "__main__":
    main()

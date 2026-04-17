#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
intent_parser.py —— 业务问题意图识别与解析

使用ollama部署的qwen2.5:32b模型解析业务问题，提取查询意图和条件。
"""

import json
from typing import Dict, List, Any, Optional
from langchain_ollama import ChatOllama

class IntentParser:
    """业务问题意图解析器"""
    
    def __init__(self, model_name: str = "qwq:32b"):
        """
        初始化意图解析器
        
        Args:
            model_name: 模型名称
        """
        self.model_name = model_name
        self.llm = ChatOllama(model=model_name, temperature=0)
    
    def _call_ollama(self, prompt: str, stream: bool = True) -> str:
        """调用ChatOllama模型"""
        try:
            if stream:
                # 流式输出
                response = ""
                for chunk in self.llm.stream(prompt):
                    content = chunk.content
                    print(content, end='', flush=True)
                    response += content
                print()  # 换行
                return response
            else:
                # 非流式输出
                response = self.llm.invoke(prompt)
                return response.content
        except Exception as e:
            raise Exception(f"调用ChatOllama失败: {e}")
    
    def parse_intent(self, question: str) -> Dict[str, Any]:
        """
        解析业务问题，提取查询意图和条件
        
        Args:
            question: 业务问题，如"请对比2023和2024年Q3长洲船闸的过闸艘次"
            
        Returns:
            包含解析结果的字典
        """
        prompt = f"""
你是一个专业的SQL查询意图分析助手。请分析以下业务问题，提取查询意图和条件。

业务问题：{question}

请按照以下JSON格式返回分析结果：
{{
    "intent": "查询意图描述",
    "entity": "查询主体（如：长洲船闸）",
    "metrics": ["指标列表，如：过闸艘次"],
    "time_conditions": {{
        "years": [年份列表],
        "quarters": [季度列表],
        "months": [月份列表],
        "date_range": "日期范围描述"
    }},
    "group_by": ["分组字段列表"],
    "comparison": "对比类型（同比/环比）",
    "filters": ["其他过滤条件"],
    "query_type": "查询类型（如：对比分析、趋势分析、统计汇总等）"
}}

注意：
1. 只提取明确提到的条件，不要推测
2. 时间条件要准确提取年份、季度、月份
3. 指标要准确识别（如：过闸艘次、货物吨位等）
4. 分组字段只有在明确要求"按XX分组"时才添加，如果时间用于筛选（如"2023和2024年"），则不应加入分组字段
5. 对比类型要准确识别为"同比"或"环比"：
   - 同比：不同年份同期对比（如2023年Q3 vs 2024年Q3）
   - 环比：相邻时期对比（如2024年1月 vs 2024年2月）
   - 如果无法确定，返回"未知"
6. 特别注意：当问题涉及具体的时间范围筛选时，时间应作为筛选条件而非分组维度

请直接返回JSON，不要包含其他内容。
"""
        
        try:
            response = self._call_ollama(prompt)
            # 尝试解析JSON响应
            result = json.loads(response.strip())
            return result
        except json.JSONDecodeError:
            # 如果JSON解析失败，尝试提取JSON部分
            try:
                # 查找JSON开始和结束位置
                start = response.find('{')
                end = response.rfind('}') + 1
                if start != -1 and end > start:
                    json_str = response[start:end]
                    result = json.loads(json_str)
                    return result
            except:
                pass
            
            # 如果都失败了，返回默认结构
            return {
                "intent": "无法解析的查询意图",
                "entity": "未知",
                "metrics": [],
                "time_conditions": {"years": [], "quarters": [], "months": [], "date_range": ""},
                "group_by": [],
                "comparison": "未知",
                "filters": [],
                "query_type": "未知",
                "error": f"JSON解析失败，原始响应：{response[:200]}..."
            }
        except Exception as e:
            return {
                "intent": "解析失败",
                "entity": "未知",
                "metrics": [],
                "time_conditions": {"years": [], "quarters": [], "months": [], "date_range": ""},
                "group_by": [],
                "comparison": "未知",
                "filters": [],
                "query_type": "未知",
                "error": str(e)
            }
    
    def format_intent_summary(self, intent_result: Dict[str, Any]) -> str:
        """
        格式化意图解析结果为可读的摘要
        
        Args:
            intent_result: parse_intent返回的结果
            
        Returns:
            格式化的摘要字符串
        """
        if "error" in intent_result:
            return f"❌ 解析失败：{intent_result['error']}"
        
        summary = f"""
🎯 查询意图：{intent_result.get('intent', '未知')}
📊 查询主体：{intent_result.get('entity', '未知')}
📈 查询指标：{', '.join(intent_result.get('metrics', []))}
📅 时间条件：
   - 年份：{', '.join(map(str, intent_result.get('time_conditions', {}).get('years', [])))}
   - 季度：{', '.join(intent_result.get('time_conditions', {}).get('quarters', []))}
   - 月份：{', '.join(map(str, intent_result.get('time_conditions', {}).get('months', [])))}
   - 日期范围：{intent_result.get('time_conditions', {}).get('date_range', '无')}
📋 分组字段：{', '.join(intent_result.get('group_by', []))}
🔄 对比类型：{intent_result.get('comparison', '无')}
🔍 其他条件：{', '.join(intent_result.get('filters', []))}
📝 查询类型：{intent_result.get('query_type', '未知')}
"""
        return summary.strip()

def main():
    """测试意图解析功能"""
    parser = IntentParser()
    
    # 测试问题
    test_questions = [
        "请对比2023和2024年Q3长洲船闸的过闸艘次"
    ]
    
    print("="*80)
    print("🧠 业务问题意图识别与解析")
    print("="*80)
    
    for i, question in enumerate(test_questions, 1):
        print(f"\n📝 测试问题 {i}：{question}")
        print("-" * 60)
        
        # 解析意图
        result = parser.parse_intent(question)
        
        # 显示结果
        print(parser.format_intent_summary(result))
        print("\n" + "="*80)

if __name__ == "__main__":
    main()

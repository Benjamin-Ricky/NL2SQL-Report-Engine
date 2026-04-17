"""
基于大模型的字段处理器
用于动态判断字段的处理方式，替代硬编码逻辑
"""

import json
from typing import Dict, List, Any, Optional, Tuple
from langchain_ollama import ChatOllama
from dataclasses import dataclass


@dataclass
class FieldProcessingResult:
    """字段处理结果"""
    success: bool  # 处理是否成功
    action: str  # "filter", "group", "both"
    conditions: List[Dict[str, Any]]  # WHERE条件
    group_columns: List[str]  # GROUP BY列
    explanation: str  # 处理说明


class LLMFieldProcessor:
    """基于大模型的字段处理器"""
    
    def __init__(self):
        self.llm = ChatOllama(
            model="qwen2.5:32b",
            format="json",
            temperature=0.1
        )
    
    def process_categorical_field(self, field_info: Dict[str, Any], user_choice: str, 
                                context: Dict[str, Any] = None) -> FieldProcessingResult:
        """
        处理分类字段的用户选择
        
        Args:
            field_info: 字段信息 {name, comment, table, possible_values}
            user_choice: 用户选择
            context: 上下文信息 {question, intent, other_fields}
        
        Returns:
            FieldProcessingResult: 处理结果
        """
        prompt = self._build_categorical_prompt(field_info, user_choice, context)
        
        try:
            response = self.llm.invoke(prompt)
            result_data = json.loads(response.content)
            
            return FieldProcessingResult(
                success=True,
                action=result_data.get("action", "group"),
                conditions=result_data.get("conditions", []),
                group_columns=result_data.get("group_columns", []),
                explanation=result_data.get("explanation", "")
            )
        except Exception as e:
            # 降级处理：默认作为分组字段
            return FieldProcessingResult(
                success=False,
                action="group",
                conditions=[],
                group_columns=[f"{field_info.get('table', '')}.{field_info.get('name', '')}".strip(".")],
                explanation=f"LLM处理失败，使用默认分组逻辑: {str(e)}"
            )
    
    def process_status_field(self, field_info: Dict[str, Any], user_choice: str,
                           context: Dict[str, Any] = None) -> FieldProcessingResult:
        """
        处理状态字段的用户选择
        
        Args:
            field_info: 字段信息 {name, comment, table, possible_values}
            user_choice: 用户选择
            context: 上下文信息
        
        Returns:
            FieldProcessingResult: 处理结果
        """
        prompt = self._build_status_prompt(field_info, user_choice, context)
        
        try:
            response = self.llm.invoke(prompt)
            result_data = json.loads(response.content)
            
            return FieldProcessingResult(
                success=True,
                action=result_data.get("action", "filter"),
                conditions=result_data.get("conditions", []),
                group_columns=result_data.get("group_columns", []),
                explanation=result_data.get("explanation", "")
            )
        except Exception as e:
            # 降级处理：默认过滤逻辑
            column = f"{field_info.get('table', '')}.{field_info.get('name', '')}".strip(".")
            return FieldProcessingResult(
                success=False,
                action="filter",
                conditions=[{
                    "type": "Binary",
                    "op": "EQ",
                    "left": {"type": "Column", "name": column},
                    "right": {"type": "Literal", "kind": "string", "value": f"'{user_choice}'"}
                }],
                group_columns=[],
                explanation=f"LLM处理失败，使用默认过滤逻辑: {str(e)}"
            )
    
    def determine_time_filtering(self, time_field_info: Dict[str, Any], 
                               intent_info: Dict[str, Any]) -> FieldProcessingResult:
        """
        确定时间字段的筛选逻辑
        
        Args:
            time_field_info: 时间字段信息
            intent_info: 意图信息，包含时间条件
        
        Returns:
            FieldProcessingResult: 处理结果
        """
        prompt = self._build_time_filtering_prompt(time_field_info, intent_info)
        
        try:
            response = self.llm.invoke(prompt)
            result_data = json.loads(response.content)
            
            return FieldProcessingResult(
                action=result_data.get("action", "both"),
                conditions=result_data.get("conditions", []),
                group_columns=result_data.get("group_columns", []),
                explanation=result_data.get("explanation", "")
            )
        except Exception as e:
            # 降级处理：既筛选又分组
            column = f"{time_field_info.get('table', '')}.{time_field_info.get('name', '')}".strip(".")
            return FieldProcessingResult(
                action="both",
                conditions=[],  # 具体条件需要根据intent_info构建
                group_columns=[column],
                explanation=f"LLM处理失败，使用默认时间处理逻辑: {str(e)}"
            )
    
    def _build_categorical_prompt(self, field_info: Dict[str, Any], user_choice: str, 
                                context: Dict[str, Any] = None) -> str:
        """构建分类字段处理的提示词"""
        context = context or {}
        
        return f"""你是一个SQL查询优化专家。请分析用户对分类字段的选择，决定如何处理该字段。

字段信息：
- 字段名：{field_info.get('name', '')}
- 字段注释：{field_info.get('comment', '')}
- 表名：{field_info.get('table', '')}
- 可能的值：{field_info.get('possible_values', [])}

用户选择：{user_choice}

上下文信息：
- 原始问题：{context.get('question', '')}
- 查询意图：{context.get('intent', '')}

请分析用户的选择意图，决定如何处理该字段：
1. 如果用户选择了"全部"、"所有"、"both"等，通常应该作为分组字段（GROUP BY）
2. 如果用户选择了具体的值，通常应该作为过滤条件（WHERE）
3. 考虑字段的业务含义和查询上下文

请返回JSON格式：
{{
    "action": "filter|group|both",
    "conditions": [
        {{
            "type": "Binary",
            "op": "EQ|IN|LIKE",
            "left": {{"type": "Column", "name": "表名.字段名"}},
            "right": {{"type": "Literal", "kind": "string", "value": "'值'"}}
        }}
    ],
    "group_columns": ["表名.字段名"],
    "explanation": "处理逻辑说明"
}}"""

    def _build_status_prompt(self, field_info: Dict[str, Any], user_choice: str,
                           context: Dict[str, Any] = None) -> str:
        """构建状态字段处理的提示词"""
        context = context or {}
        
        return f"""你是一个SQL查询优化专家。请分析用户对状态字段的选择，决定如何处理该字段。

字段信息：
- 字段名：{field_info.get('name', '')}
- 字段注释：{field_info.get('comment', '')}
- 表名：{field_info.get('table', '')}
- 可能的值：{field_info.get('possible_values', [])}

用户选择：{user_choice}

上下文信息：
- 原始问题：{context.get('question', '')}
- 查询意图：{context.get('intent', '')}

请分析用户的选择，决定如何处理该状态字段：
1. 状态字段通常用于过滤，很少用于分组
2. 需要考虑状态值的编码转换（如中文状态转为数字编码）
3. 分析字段注释和可能的值，推断正确的编码方式

已知的状态编码规则示例：
- "已报闸缴费" -> "1"
- "调度中" -> "2"  
- "已过闸" -> "4"

请返回JSON格式：
{{
    "action": "filter|group|both",
    "conditions": [
        {{
            "type": "Binary",
            "op": "EQ",
            "left": {{"type": "Column", "name": "表名.字段名"}},
            "right": {{"type": "Literal", "kind": "string", "value": "'编码值'"}}
        }}
    ],
    "group_columns": [],
    "explanation": "处理逻辑说明，包括编码转换规则"
}}"""

    def _build_time_filtering_prompt(self, time_field_info: Dict[str, Any], 
                                   intent_info: Dict[str, Any]) -> str:
        """构建时间筛选的提示词"""
        return f"""你是一个SQL查询优化专家。请分析时间字段的处理需求，决定是否需要时间筛选。

时间字段信息：
- 字段名：{time_field_info.get('name', '')}
- 字段注释：{time_field_info.get('comment', '')}
- 表名：{time_field_info.get('table', '')}

意图信息：
- 时间条件：{intent_info.get('time_conditions', {{}})}
- 原始问题：{intent_info.get('question', '')}
- 查询类型：{intent_info.get('query_type', '')}

请分析是否需要对时间字段进行筛选：
1. 如果意图中包含具体的时间范围（如年份、季度、月份），应该添加时间筛选条件
2. 如果问题涉及时间统计，可能既需要筛选又需要分组
3. 考虑使用TO_CHAR函数进行时间格式化比较

请返回JSON格式：
{{
    "action": "filter|group|both",
    "conditions": [
        {{
            "type": "Binary",
            "op": "EQ",
            "left": {{
                "type": "Func",
                "name": "TO_CHAR",
                "args": [
                    {{"type": "Column", "name": "表名.字段名"}},
                    {{"type": "Literal", "kind": "string", "value": "'yyyy'"}}
                ]
            }},
            "right": {{"type": "Literal", "kind": "string", "value": "'2024'"}}
        }}
    ],
    "group_columns": ["表名.字段名"],
    "explanation": "时间处理逻辑说明"
}}"""
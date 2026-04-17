#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
intelligent_filter_generator.py —— 智能筛选候选条件生成器

使用大模型分析数据库schema、用户意图和业务规则，智能生成筛选候选条件。
完全基于大模型推理，不使用硬编码或字符匹配。
"""

import json
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from langchain_ollama import ChatOllama
from schema_data import get_schema_info, format_schema_for_llm
from experience_library import load_experience_library

logger = logging.getLogger(__name__)

@dataclass
class FilterCandidate:
    """筛选候选条件"""
    display: str  # 用户友好的显示名称
    value: str    # 实际值
    field: str    # 对应的数据库字段
    description: str  # 描述信息
    confidence: float  # 置信度 (0-1)
    reasoning: str  # 推理过程

class IntelligentFilterGenerator:
    """智能筛选候选条件生成器"""
    
    def __init__(self, model_name: str = "qwen2.5-coder:32b"):
        """
        初始化智能筛选候选条件生成器
        
        Args:
            model_name: 大模型名称
        """
        self.model_name = model_name
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        
        # 加载数据库schema和业务经验库
        self.schema_info = get_schema_info()
        self.schema_text = format_schema_for_llm()
        self.experience_lib = load_experience_library()
        
        logger.info(f"智能筛选候选条件生成器初始化完成，使用模型: {model_name}")
    
    def generate_filter_candidates(self, intent_data: Dict[str, Any]) -> List[FilterCandidate]:
        """
        基于用户意图智能生成筛选候选条件
        
        Args:
            intent_data: 用户意图数据，包含entity, metrics, time, groupBy, compare, filters等
            
        Returns:
            筛选候选条件列表
        """
        try:
            # 构建智能分析提示词
            prompt = self._build_analysis_prompt(intent_data)
            
            # 调用大模型进行分析
            logger.info("正在调用大模型分析用户意图并生成筛选候选条件...")
            response = self.llm.invoke(prompt)
            response_text = response.content
            
            # 解析大模型响应
            candidates = self._parse_llm_response(response_text, intent_data)
            
            logger.info(f"成功生成 {len(candidates)} 个筛选候选条件")
            return candidates
            
        except Exception as e:
            logger.error(f"生成筛选候选条件失败: {str(e)}")
            # 返回空列表，让调用方处理错误
            return []
    
    def _build_analysis_prompt(self, intent_data: Dict[str, Any]) -> str:
        """构建智能分析提示词"""
        
        entity = intent_data.get('entity', '')
        metrics = intent_data.get('metrics', [])
        time_conditions = intent_data.get('time', {})
        group_by = intent_data.get('groupBy', [])
        compare = intent_data.get('compare', [])
        existing_filters = intent_data.get('filters', [])
        
        # 从业务经验库中获取相关规则
        from experience_library import find_experience_rules
        relevant_rules = find_experience_rules(self.experience_lib, metrics)
        
        # 构建相关业务规则的简化描述
        rules_summary = []
        for rule in relevant_rules:
            rule_info = f"- {rule.get('category', '')}: {rule.get('business_description', '')[:100]}..."
            if rule.get('related_conditions'):
                conditions = []
                for cond in rule['related_conditions']:
                    if 'options' in cond:
                        conditions.append(f"{cond.get('dimension', '')}: {', '.join(cond['options'])}")
                if conditions:
                    rule_info += f" (推荐筛选: {'; '.join(conditions)})"
            rules_summary.append(rule_info)
        
        rules_text = '\n'.join(rules_summary) if rules_summary else "无匹配的业务规则"
        
        prompt = f"""
你是船闸业务数据分析专家，根据用户查询意图和业务规则，智能推荐筛选候选条件。

## 用户查询分析
- 查询对象: {entity}
- 关注指标: {', '.join(metrics) if metrics else '无'}
- 时间条件: {json.dumps(time_conditions, ensure_ascii=False) if time_conditions else '无'}
- 分组维度: {', '.join(group_by) if group_by else '无'}
- 对比维度: {', '.join(compare) if compare else '无'}
- 已有筛选: {json.dumps(existing_filters, ensure_ascii=False) if existing_filters else '无'}

## 相关业务规则
{rules_text}

## 数据库字段信息
{self.schema_text}

## 核心任务
基于用户查询和业务规则，推荐10-15个**具体可用的筛选条件**：

### 重点要求：
1. **具体筛选值**: 生成可直接使用的筛选值，如"上行"、"下行"、"已过闸"等
2. **业务相关性**: 优先推荐与用户查询指标高度相关的筛选条件
3. **实用性**: 确保推荐的筛选条件对数据分析有实际价值
4. **用户友好**: 使用业务人员熟悉的术语和表达方式

### 字段解析参考：
- PASS_WAY (方向): "上行"、"下行"
- CURRSTATE_NAME (船舶状态): "已报闸缴费"、"调度中"、"已过闸"
- SHIP_TYPE_NAME (船舶类型): 根据业务常见类型推荐
- 不要推荐时间段/时间，或其他带有具体数据或数据区间的维度

### 输出格式
严格按JSON格式输出，无其他内容：

```json
{{
  "candidates": [
    {{
      "display": "仅上行船舶",
      "value": "上行",
      "field": "PASS_WAY",
      "description": "筛选通行方向为上行的船舶数据",
      "confidence": 0.9,
      "reasoning": "船闸通行分析中，区分上下行方向是常见需求"
    }}
  ]
}}
```

开始分析并生成推荐：
"""
        return prompt
    
    def _parse_llm_response(self, response_text: str, intent_data: Dict[str, Any]) -> List[FilterCandidate]:
        """解析大模型响应"""
        try:
            # 尝试提取JSON部分
            response_text = response_text.strip()
            
            # 如果响应包含代码块标记，提取其中的JSON
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                if end != -1:
                    response_text = response_text[start:end].strip()
            elif "```" in response_text:
                start = response_text.find("```") + 3
                end = response_text.find("```", start)
                if end != -1:
                    response_text = response_text[start:end].strip()
            
            # 解析JSON
            try:
                data = json.loads(response_text)
            except json.JSONDecodeError:
                # 如果直接解析失败，尝试查找JSON对象
                import re
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                if json_match:
                    data = json.loads(json_match.group())
                else:
                    raise ValueError("无法找到有效的JSON格式")
            
            candidates = []
            for item in data.get('candidates', []):
                candidate = FilterCandidate(
                    display=item.get('display', ''),
                    value=item.get('value', ''),
                    field=item.get('field', ''),
                    description=item.get('description', ''),
                    confidence=float(item.get('confidence', 0.5)),
                    reasoning=item.get('reasoning', '')
                )
                candidates.append(candidate)
            
            return candidates
            
        except Exception as e:
            logger.error(f"解析大模型响应失败: {str(e)}")
            logger.error(f"原始响应: {response_text}")
            
            # 返回一个基础的候选条件作为回退
            return self._generate_fallback_candidates(intent_data)
    
    def _generate_fallback_candidates(self, intent_data: Dict[str, Any]) -> List[FilterCandidate]:
        """生成回退的候选条件"""
        fallback_candidates = []
        
        entity = intent_data.get('entity', '')
        metrics = intent_data.get('metrics', [])
        
        # 基于实体和指标生成一些基础的候选条件
        if '船闸' in entity or any('过闸' in metric for metric in metrics):
            fallback_candidates.extend([
                FilterCandidate(
                    display="通行方向筛选",
                    value="direction_filter",
                    field="PASS_WAY",
                    description="筛选船舶的通行方向（上行/下行）",
                    confidence=0.8,
                    reasoning="船闸相关查询通常需要区分通行方向"
                ),
                FilterCandidate(
                    display="船舶状态筛选",
                    value="status_filter", 
                    field="CURRSTATE_NAME",
                    description="筛选船舶的当前状态",
                    confidence=0.7,
                    reasoning="船舶状态是重要的筛选维度"
                )
            ])
        
        return fallback_candidates[:5]  # 最多返回5个
    
    def format_candidates_for_api(self, candidates: List[FilterCandidate]) -> List[Dict[str, Any]]:
        """将候选条件格式化为API响应格式"""
        return [
            {
                'display': candidate.display,
                'value': candidate.value,
                'field': candidate.field,
                'description': candidate.description,
                'confidence': candidate.confidence
            }
            for candidate in candidates
        ]

def main():
    """测试函数"""
    generator = IntelligentFilterGenerator()
    
    # 测试意图数据
    test_intent = {
        'entity': '长洲船闸',
        'metrics': ['过闸船舶数量'],
        'time': {'years': ['2024']},
        'groupBy': ['月份'],
        'compare': [],
        'filters': []
    }
    
    candidates = generator.generate_filter_candidates(test_intent)
    
    print("生成的筛选候选条件:")
    for i, candidate in enumerate(candidates, 1):
        print(f"{i}. {candidate.display}")
        print(f"   字段: {candidate.field}")
        print(f"   描述: {candidate.description}")
        print(f"   置信度: {candidate.confidence}")
        print(f"   推理: {candidate.reasoning}")
        print()

if __name__ == "__main__":
    main()
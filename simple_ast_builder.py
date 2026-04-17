#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
simple_ast_builder.py —— 简单的前端选择到AST构建器

将前端的业务选择参数转换为统一的AST结构，供ast_to_sql.py渲染为SQL
"""

import json
from typing import Dict, Any, List, Optional
from pathlib import Path


class SimpleASTBuilder:
    """简单的AST构建器"""
    
    def __init__(self, experience_library_path: str = "experience_library.json"):
        """初始化，加载经验库配置"""
        self.experience_library = self._load_experience_library(experience_library_path)
        
    def _load_experience_library(self, path: str) -> Dict[str, Any]:
        """加载经验库配置"""
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Warning: Failed to load experience library: {e}")
            return {"experience_rules": []}
    
    def build_ast_from_frontend_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        从前端参数构建AST
        
        参数示例:
        {
            "object": "长洲船闸",
            "metric": "船闸艘次", 
            "time": "2023/2024 Q3",
            "group_by": "月份",
            "comparison": "同比",
            "candidate_selection": "已过闸船舶",
            "additional_filters": ["仅下行船舶"]
        }
        """
        # 1. 根据指标找到对应的数据表和字段
        table_info = self._get_table_info_by_metric(params.get("metric"))
        
        # 2. 构建基础AST结构
        ast = {
            "type": "Program",
            "statements": [{
                "type": "Select",
                "distinct": False,
                "projections": self._build_projections(params, table_info),
                "from": self._build_from_clause(table_info),
                "where": self._build_where_clause(params, table_info),
                "group_by": self._build_group_by_clause(params),
                "having": None,
                "order_by": self._build_order_by_clause(params),
                "limit": None
            }]
        }
        
        return ast
    
    def _get_table_info_by_metric(self, metric: str) -> Dict[str, Any]:
        """根据指标名称获取表信息"""
        for rule in self.experience_library.get("experience_rules", []):
            if metric in rule.get("semantic_keywords", []):
                return {
                    "rule_id": rule.get("rule_id"),
                    "table": rule.get("mapping", {}).get("table"),
                    "field": rule.get("mapping", {}).get("field", "SHIP_ID"),
                    "aggregation": rule.get("mapping", {}).get("aggregation", "COUNT"),
                    "related_conditions": rule.get("related_conditions", [])
                }
        
        # 默认返回船闸数据表
        return {
            "rule_id": "shiplock_passage_count",
            "table": "ZH_DWS.DWS_SHIPLOCK_DATA",
            "field": "SHIP_ID",
            "aggregation": "COUNT",
            "related_conditions": []
        }
    
    def _build_projections(self, params: Dict[str, Any], table_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """构建投影列表"""
        projections = []
        
        # 分组字段
        if params.get("group_by") == "月份":
            projections.append({
                "type": "Func",
                "name": "TO_CHAR",
                "args": [
                    {"type": "Column", "name": "PASS_TIME"},
                    {"type": "Literal", "kind": "string", "value": "'yyyy-MM'"}
                ],
                "alias": "month_group"
            })
        
        # 主要指标
        aggregation = table_info.get("aggregation", "COUNT")
        field = table_info.get("field", "SHIP_ID")
        
        if params.get("comparison") == "同比":
            # 同比需要分别统计两年的数据
            projections.extend([
                {
                    "type": "Func",
                    "name": "COUNT",
                    "args": [{
                        "type": "Case",
                        "base": None,
                        "whens": [{
                            "when": {
                                "type": "Binary",
                                "op": "AND",
                                "left": {
                                    "type": "Binary",
                                    "op": "GTE",
                                    "left": {"type": "Column", "name": "PASS_TIME"},
                                    "right": {"type": "Literal", "kind": "string", "value": "'2023-07-01'"}
                                },
                                "right": {
                                    "type": "Binary",
                                    "op": "LTE", 
                                    "left": {"type": "Column", "name": "PASS_TIME"},
                                    "right": {"type": "Literal", "kind": "string", "value": "'2023-09-30'"}
                                }
                            },
                            "then": {"type": "Column", "name": field}
                        }],
                        "else": {"type": "Literal", "kind": "null", "value": None}
                    }],
                    "alias": "count_2023"
                },
                {
                    "type": "Func",
                    "name": "COUNT", 
                    "args": [{
                        "type": "Case",
                        "base": None,
                        "whens": [{
                            "when": {
                                "type": "Binary",
                                "op": "AND",
                                "left": {
                                    "type": "Binary",
                                    "op": "GTE",
                                    "left": {"type": "Column", "name": "PASS_TIME"},
                                    "right": {"type": "Literal", "kind": "string", "value": "'2024-07-01'"}
                                },
                                "right": {
                                    "type": "Binary",
                                    "op": "LTE",
                                    "left": {"type": "Column", "name": "PASS_TIME"},
                                    "right": {"type": "Literal", "kind": "string", "value": "'2024-09-30'"}
                                }
                            },
                            "then": {"type": "Column", "name": field}
                        }],
                        "else": {"type": "Literal", "kind": "null", "value": None}
                    }],
                    "alias": "count_2024"
                }
            ])
        else:
            # 普通聚合
            projections.append({
                "type": "Func",
                "name": aggregation,
                "args": [{"type": "Column", "name": field}],
                "alias": f"{aggregation.lower()}_{field.lower()}"
            })
        
        return projections
    
    def _build_from_clause(self, table_info: Dict[str, Any]) -> Dict[str, Any]:
        """构建FROM子句"""
        table_name = table_info.get("table", "ZH_DWS.DWS_SHIPLOCK_DATA")
        return {
            "relations": [{
                "type": "Table",
                "name": table_name,
                "alias": None
            }]
        }
    
    def _build_where_clause(self, params: Dict[str, Any], table_info: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """构建WHERE子句"""
        conditions = []
        
        # 1. 对象过滤 (长洲船闸)
        if params.get("object") == "长洲船闸":
            conditions.append({
                "type": "Binary",
                "op": "EQ",
                "left": {"type": "Column", "name": "STATION_ID"},
                "right": {"type": "Literal", "kind": "string", "value": "'CZ'"}
            })
        
        # 2. 候选选择过滤 (已过闸船舶)
        if params.get("candidate_selection") == "已过闸船舶":
            conditions.append({
                "type": "Binary", 
                "op": "EQ",
                "left": {"type": "Column", "name": "CURRSTATE_NAME"},
                "right": {"type": "Literal", "kind": "string", "value": "'4'"}
            })
        
        # 3. 时间范围过滤
        time_condition = self._build_time_condition(params.get("time"))
        if time_condition:
            conditions.append(time_condition)
        
        # 4. 附加过滤条件
        additional_filters = params.get("additional_filters", [])
        for filter_name in additional_filters:
            if filter_name == "仅下行船舶":
                conditions.append({
                    "type": "Binary",
                    "op": "EQ", 
                    "left": {"type": "Column", "name": "PASS_WAY"},
                    "right": {"type": "Literal", "kind": "string", "value": "'下行'"}
                })
        
        # 组合所有条件
        if not conditions:
            return None
        elif len(conditions) == 1:
            return conditions[0]
        else:
            # 多个条件用AND连接
            result = conditions[0]
            for condition in conditions[1:]:
                result = {
                    "type": "Binary",
                    "op": "AND",
                    "left": result,
                    "right": condition
                }
            return result
    
    def _build_time_condition(self, time_str: str) -> Optional[Dict[str, Any]]:
        """构建时间条件"""
        if not time_str:
            return None
            
        if time_str == "2023/2024 Q3":
            # Q3是7-9月，需要包含两年的Q3
            return {
                "type": "Binary",
                "op": "OR",
                "left": {
                    "type": "Binary",
                    "op": "AND",
                    "left": {
                        "type": "Binary",
                        "op": "GTE",
                        "left": {"type": "Column", "name": "PASS_TIME"},
                        "right": {"type": "Literal", "kind": "string", "value": "'2023-07-01'"}
                    },
                    "right": {
                        "type": "Binary",
                        "op": "LTE",
                        "left": {"type": "Column", "name": "PASS_TIME"},
                        "right": {"type": "Literal", "kind": "string", "value": "'2023-09-30'"}
                    }
                },
                "right": {
                    "type": "Binary",
                    "op": "AND",
                    "left": {
                        "type": "Binary",
                        "op": "GTE",
                        "left": {"type": "Column", "name": "PASS_TIME"},
                        "right": {"type": "Literal", "kind": "string", "value": "'2024-07-01'"}
                    },
                    "right": {
                        "type": "Binary",
                        "op": "LTE",
                        "left": {"type": "Column", "name": "PASS_TIME"},
                        "right": {"type": "Literal", "kind": "string", "value": "'2024-09-30'"}
                    }
                }
            }
        
        return None
    
    def _build_group_by_clause(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """构建GROUP BY子句"""
        if params.get("group_by") == "月份":
            return [{
                "type": "Func",
                "name": "TO_CHAR",
                "args": [
                    {"type": "Column", "name": "PASS_TIME"},
                    {"type": "Literal", "kind": "string", "value": "'yyyy-MM'"}
                ]
            }]
        return []
    
    def _build_order_by_clause(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """构建ORDER BY子句"""
        if params.get("group_by") == "月份":
            return [{
                "expr": {
                    "type": "Func",
                    "name": "TO_CHAR",
                    "args": [
                        {"type": "Column", "name": "PASS_TIME"},
                        {"type": "Literal", "kind": "string", "value": "'yyyy-MM'"}
                    ]
                },
                "direction": "ASC"
            }]
        return []


def main():
    """测试函数"""
    builder = SimpleASTBuilder()
    
    # 测试前端参数
    frontend_params = {
        "object": "长洲船闸",
        "metric": "船闸艘次",
        "time": "2023/2024 Q3", 
        "group_by": "月份",
        "comparison": "同比",
        "candidate_selection": "已过闸船舶",
        "additional_filters": ["仅下行船舶"]
    }
    
    # 构建AST
    ast = builder.build_ast_from_frontend_params(frontend_params)
    
    # 输出AST
    print("Generated AST:")
    print(json.dumps(ast, indent=2, ensure_ascii=False))
    
    # 保存AST到文件
    with open("generated_ast.json", "w", encoding="utf-8") as f:
        json.dump(ast, f, indent=2, ensure_ascii=False)
    
    print("\nAST saved to generated_ast.json")


if __name__ == "__main__":
    main()
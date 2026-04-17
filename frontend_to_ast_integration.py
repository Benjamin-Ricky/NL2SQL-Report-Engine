#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
frontend_to_ast_integration.py —— 前端到AST集成示例

展示如何将前端选择参数转换为AST，然后生成SQL的完整流程
"""

import json
from pathlib import Path
from simple_ast_builder import SimpleASTBuilder
from ast_to_sql import program_to_sql


class FrontendToASTIntegration:
    """前端到AST集成类"""
    
    def __init__(self, experience_library_path: str = "experience_library.json"):
        self.ast_builder = SimpleASTBuilder(experience_library_path)
    
    def process_frontend_request(self, frontend_params: dict) -> dict:
        """
        处理前端请求的完整流程
        
        Args:
            frontend_params: 前端参数字典
            
        Returns:
            包含AST和SQL的结果字典
        """
        try:
            # 1. 构建AST
            ast = self.ast_builder.build_ast_from_frontend_params(frontend_params)
            
            # 2. 生成SQL
            sql = program_to_sql(ast)
            
            # 3. 返回结果
            return {
                "success": True,
                "frontend_params": frontend_params,
                "ast": ast,
                "sql": sql,
                "error": None
            }
            
        except Exception as e:
            return {
                "success": False,
                "frontend_params": frontend_params,
                "ast": None,
                "sql": None,
                "error": str(e)
            }
    
    def get_field_mappings_from_experience_library(self) -> dict:
        """
        从经验库中提取字段映射信息，供前端参考
        
        Returns:
            字段映射字典
        """
        mappings = {
            "metrics": {},  # 指标映射
            "filters": {},  # 过滤条件映射
            "dimensions": {}  # 维度映射
        }
        
        for rule in self.ast_builder.experience_library.get("experience_rules", []):
            rule_id = rule.get("rule_id")
            
            # 指标映射
            for keyword in rule.get("semantic_keywords", []):
                mappings["metrics"][keyword] = {
                    "rule_id": rule_id,
                    "table": rule.get("mapping", {}).get("table"),
                    "field": rule.get("mapping", {}).get("field"),
                    "aggregation": rule.get("mapping", {}).get("aggregation")
                }
            
            # 过滤条件映射
            for condition in rule.get("related_conditions", []):
                dimension = condition.get("dimension")
                field = condition.get("field")
                options = condition.get("options", [])
                
                mappings["filters"][dimension] = {
                    "field": field,
                    "options": options
                }
        
        return mappings


def demo_scenarios():
    """演示不同场景的AST构建"""
    
    integration = FrontendToASTIntegration()
    
    scenarios = [
        {
            "name": "基础船闸艘次统计",
            "params": {
                "object": "长洲船闸",
                "metric": "船闸艘次",
                "time": "2023/2024 Q3",
                "group_by": "月份",
                "comparison": "同比",
                "candidate_selection": "已过闸船舶"
            }
        },
        {
            "name": "下行船舶统计",
            "params": {
                "object": "长洲船闸",
                "metric": "船闸艘次",
                "time": "2023/2024 Q3",
                "group_by": "月份",
                "comparison": "同比",
                "candidate_selection": "已过闸船舶",
                "additional_filters": ["仅下行船舶"]
            }
        },
        {
            "name": "载重分析",
            "params": {
                "object": "长洲船闸",
                "metric": "载重",
                "time": "2024 Q3",
                "group_by": "船舶类型",
                "candidate_selection": "已过闸船舶"
            }
        }
    ]
    
    results = []
    
    for scenario in scenarios:
        print(f"\n{'='*50}")
        print(f"场景: {scenario['name']}")
        print(f"{'='*50}")
        
        result = integration.process_frontend_request(scenario["params"])
        results.append(result)
        
        if result["success"]:
            print("✅ 处理成功")
            print(f"\n生成的SQL:")
            print("-" * 30)
            print(result["sql"])
            print("-" * 30)
        else:
            print("❌ 处理失败")
            print(f"错误: {result['error']}")
    
    # 保存所有结果
    with open("demo_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    print(f"\n所有结果已保存到 demo_results.json")
    
    return results


def show_field_mappings():
    """展示字段映射信息"""
    integration = FrontendToASTIntegration()
    mappings = integration.get_field_mappings_from_experience_library()
    
    print("\n" + "="*50)
    print("字段映射信息")
    print("="*50)
    
    print("\n📊 指标映射:")
    for metric, info in mappings["metrics"].items():
        print(f"  • {metric} -> {info['table']}.{info['field']} ({info['aggregation']})")
    
    print("\n🔍 过滤条件映射:")
    for dimension, info in mappings["filters"].items():
        print(f"  • {dimension} -> {info['field']}")
        for option in info["options"]:
            print(f"    - {option}")
    
    # 保存映射信息
    with open("field_mappings.json", "w", encoding="utf-8") as f:
        json.dump(mappings, f, indent=2, ensure_ascii=False)
    
    print(f"\n字段映射信息已保存到 field_mappings.json")


def main():
    """主函数"""
    print("🚀 前端到AST集成演示")
    
    # 1. 展示字段映射
    show_field_mappings()
    
    # 2. 演示不同场景
    demo_scenarios()
    
    print("\n✨ 演示完成!")
    print("\n💡 实现要点:")
    print("1. 使用 experience_library.json 进行语义映射")
    print("2. 前端参数 -> AST -> SQL 的完整转换链路")
    print("3. 支持复杂的时间条件、同比分析、多重过滤")
    print("4. 可扩展的规则配置和字段映射")


if __name__ == "__main__":
    main()
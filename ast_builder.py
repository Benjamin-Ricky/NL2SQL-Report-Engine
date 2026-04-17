#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ast_builder.py —— AST节点构建器

根据意图、表选择、字段选择结果，构建符合统一SQL AST规范的JSON结构。
"""

from langchain_ollama import ChatOllama
from typing import Dict, List, Optional, Any
import json

class ASTBuilder:
    """AST节点构建器"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化AST构建器"""
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        
    def build_ast(self, workflow_state: Dict[str, Any]) -> Dict[str, Any]:
        """根据工作流状态构建AST"""
        
        # 提取关键信息
        intent = workflow_state.get("intent", {})
        selected_table = workflow_state.get("selected_table", "")
        select_fields = workflow_state.get("select_fields", [])
        where_conditions = workflow_state.get("where_conditions", [])
        group_by_fields = workflow_state.get("group_by_fields", [])
        
        # 构建提示词
        prompt = f"""
你是一个专业的SQL AST构建专家。请根据以下信息构建符合统一SQL AST规范的JSON结构。

查询意图：
- 任务类型：{intent.get('task_type', '')}
- 统计对象：{intent.get('target_entity', '')}
- 约束条件：{intent.get('constraints', {})}
- 抽象意图：{intent.get('abstract_intent', '')}

表选择结果：
- 选中表：{selected_table}

字段选择结果：
- SELECT字段：{select_fields}
- WHERE条件：{where_conditions}
- GROUP BY字段：{group_by_fields}

请构建一个完整的Select语句AST，要求：
1. 严格按照统一SQL AST Schema规范
2. 只输出JSON，不要输出SQL
3. 确保所有节点类型和结构正确
4. 处理聚合函数、条件表达式、表引用等

请以JSON格式返回AST结构：
{{
  "type": "Select",
  "distinct": false,
  "projections": [
    {{
      "type": "Func",
      "name": "COUNT",
      "args": [{{"type": "Column", "name": "SHIP_ID"}}],
      "alias": "ship_count"
    }}
  ],
  "from": {{
    "relations": [
      {{
        "type": "Table",
        "name": "DWS_SHIPLOCK_DATA"
      }}
    ]
  }},
  "where": {{
    "type": "Binary",
    "op": "AND",
    "left": {{
      "type": "Binary",
      "op": "EQ",
      "left": {{"type": "Column", "name": "STATION_ID"}},
      "right": {{"type": "Literal", "kind": "string", "value": "CZ"}}
    }},
    "right": {{
      "type": "Binary",
      "op": "GTE",
      "left": {{"type": "Column", "name": "PASS_TIME"}},
      "right": {{
        "type": "Func",
        "name": "TRUNC",
        "args": [
          {{
            "type": "Binary",
            "op": "SUB",
            "left": {{"type": "Func", "name": "CURRENT_DATE", "args": []}},
            "right": {{"type": "Literal", "kind": "int", "value": 1}}
          }}
        ]
      }}
    }}
  }},
  "group_by": null,
  "having": null,
  "order_by": null,
  "limit": null
}}

注意：
- 确保所有节点类型正确（Column, Literal, Func, Binary等）
- 操作符使用标准格式（EQ, NE, GT, LT, GTE, LTE, AND, OR等）
- 函数参数要正确嵌套
- 时间处理要符合数据库语法
"""

        try:
            print("🤖 大模型正在构建AST...")
            response = self.llm.stream(prompt)
            
            result_text = ""
            for chunk in response:
                if hasattr(chunk, 'content') and chunk.content:
                    print(chunk.content, end='', flush=True)
                    result_text += chunk.content
            
            print()  # 换行
            
            # 清理响应文本
            if result_text.startswith('```json'):
                result_text = result_text.replace('```json', '').replace('```', '').strip()
            elif result_text.startswith('```'):
                result_text = result_text.replace('```', '').strip()
            
            # 解析JSON
            ast_data = json.loads(result_text)
            
            # 包装为完整的Program结构
            program_ast = {
                "type": "Program",
                "dialect": "oracle",
                "statements": [ast_data],
                "meta": {
                    "normalized_sql": "",
                    "source_hash": "",
                    "errors": [],
                    "changes": []
                }
            }
            
            return program_ast
            
        except Exception as e:
            # 如果解析失败，返回默认AST结构
            return self._build_default_ast(workflow_state)
    
    def _build_default_ast(self, workflow_state: Dict[str, Any]) -> Dict[str, Any]:
        """构建默认AST结构"""
        selected_table = workflow_state.get("selected_table", "ZH_DWS.DWS_SHIPLOCK_DATA")
        select_fields = workflow_state.get("select_fields", ["COUNT(*) as ship_count"])
        where_conditions = workflow_state.get("where_conditions", [])
        
        # 构建projections
        projections = []
        for field in select_fields:
            if "COUNT" in field.upper():
                projections.append({
                    "type": "Func",
                    "name": "COUNT",
                    "args": [{"type": "Column", "name": "SHIP_ID"}],
                    "alias": "ship_count"
                })
            else:
                projections.append({
                    "type": "Column",
                    "name": field.split(" as ")[0] if " as " in field else field,
                    "alias": field.split(" as ")[1] if " as " in field else None
                })
        
        # 构建where条件
        where_clause = None
        if where_conditions:
            if len(where_conditions) == 1:
                condition = where_conditions[0]
                where_clause = {
                    "type": "Binary",
                    "op": condition.get("operator", "EQ"),
                    "left": {"type": "Column", "name": condition.get("field", "")},
                    "right": {"type": "Literal", "kind": "string", "value": condition.get("value", "")}
                }
            else:
                # 多个条件用AND连接
                left_condition = where_conditions[0]
                right_condition = where_conditions[1] if len(where_conditions) > 1 else where_conditions[0]
                
                where_clause = {
                    "type": "Binary",
                    "op": "AND",
                    "left": {
                        "type": "Binary",
                        "op": left_condition.get("operator", "EQ"),
                        "left": {"type": "Column", "name": left_condition.get("field", "")},
                        "right": {"type": "Literal", "kind": "string", "value": left_condition.get("value", "")}
                    },
                    "right": {
                        "type": "Binary",
                        "op": right_condition.get("operator", "EQ"),
                        "left": {"type": "Column", "name": right_condition.get("field", "")},
                        "right": {"type": "Literal", "kind": "string", "value": right_condition.get("value", "")}
                    }
                }
        
        # 构建Select AST
        select_ast = {
            "type": "Select",
            "distinct": False,
            "projections": projections,
            "from": {
                "relations": [
                    {
                        "type": "Table",
                        "name": selected_table
                    }
                ]
            },
            "where": where_clause,
            "group_by": None,
            "having": None,
            "order_by": None,
            "limit": None
        }
        
        # 包装为Program
        return {
            "type": "Program",
            "dialect": "oracle",
            "statements": [select_ast],
            "meta": {
                "normalized_sql": "",
                "source_hash": "",
                "errors": [],
                "changes": []
            }
        }
    
    def validate_ast(self, ast_data: Dict[str, Any]) -> Dict[str, Any]:
        """验证AST结构"""
        errors = []
        
        # 检查基本结构
        if ast_data.get("type") != "Program":
            errors.append("根节点类型必须是Program")
        
        statements = ast_data.get("statements", [])
        if not statements:
            errors.append("必须包含至少一个语句")
        
        for i, stmt in enumerate(statements):
            if stmt.get("type") != "Select":
                errors.append(f"语句{i}类型必须是Select")
            
            # 检查必需字段
            if not stmt.get("projections"):
                errors.append(f"语句{i}缺少projections")
            
            if not stmt.get("from"):
                errors.append(f"语句{i}缺少from子句")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors
        }
    
    def print_ast_summary(self, ast_data: Dict[str, Any]):
        """打印AST摘要"""
        print("\n" + "="*60)
        print("AST构建结果摘要")
        print("="*60)
        
        statements = ast_data.get("statements", [])
        if statements:
            stmt = statements[0]
            print(f"\n📊 查询结构：")
            print(f"   类型：{stmt.get('type', '')}")
            print(f"   去重：{stmt.get('distinct', False)}")
            
            projections = stmt.get("projections", [])
            print(f"\n📋 查询字段：")
            for i, proj in enumerate(projections, 1):
                if proj.get("type") == "Func":
                    print(f"   {i}. {proj.get('name', '')}({proj.get('args', [{}])[0].get('name', '')}) as {proj.get('alias', '')}")
                else:
                    print(f"   {i}. {proj.get('name', '')} as {proj.get('alias', '')}")
            
            from_clause = stmt.get("from", {})
            relations = from_clause.get("relations", [])
            print(f"\n🗂️  数据来源：")
            for rel in relations:
                print(f"   表：{rel.get('name', '')}")
            
            where_clause = stmt.get("where")
            if where_clause:
                print(f"\n🔍 过滤条件：")
                self._print_where_clause(where_clause, "   ")
            
            group_by = stmt.get("group_by")
            if group_by:
                print(f"\n📊 分组字段：{group_by}")
        
        # 验证结果
        validation = self.validate_ast(ast_data)
        if validation["valid"]:
            print(f"\n✅ AST结构验证通过")
        else:
            print(f"\n❌ AST结构验证失败：")
            for error in validation["errors"]:
                print(f"   - {error}")
    
    def _print_where_clause(self, where_clause: Dict[str, Any], indent: str = ""):
        """递归打印WHERE条件"""
        if where_clause.get("type") == "Binary":
            op = where_clause.get("op", "")
            left = where_clause.get("left", {})
            right = where_clause.get("right", {})
            
            if op in ["AND", "OR"]:
                print(f"{indent}{op}条件：")
                self._print_where_clause(left, indent + "  ")
                self._print_where_clause(right, indent + "  ")
            else:
                left_name = left.get("name", "") if left.get("type") == "Column" else str(left.get("value", ""))
                right_value = right.get("value", "") if right.get("type") == "Literal" else str(right.get("name", ""))
                print(f"{indent}{left_name} {op} {right_value}")
        else:
            print(f"{indent}{where_clause}")

def main():
    """测试AST构建功能"""
    builder = ASTBuilder()
    
    # 模拟工作流状态
    test_state = {
        "intent": {
            "task_type": "COUNT",
            "target_entity": "船舶",
            "constraints": {
                "time": "昨天",
                "location": "长洲船闸"
            },
            "abstract_intent": "统计昨天长洲船闸过闸的船舶数量"
        },
        "selected_table": "ZH_DWS.DWS_SHIPLOCK_DATA",
        "select_fields": ["COUNT(*) as ship_count"],
        "where_conditions": [
            {"field": "STATION_ID", "operator": "=", "value": "'CZ'", "description": "长洲船闸"},
            {"field": "PASS_TIME", "operator": ">=", "value": "TRUNC(SYSDATE - 1)", "description": "昨天开始"},
            {"field": "PASS_TIME", "operator": "<", "value": "TRUNC(SYSDATE)", "description": "今天之前"}
        ],
        "group_by_fields": []
    }
    
    print("测试AST构建...")
    print("="*60)
    
    # 构建AST
    ast_result = builder.build_ast(test_state)
    
    # 打印结果
    builder.print_ast_summary(ast_result)
    
    # 保存AST到文件
    with open("generated_ast.json", "w", encoding="utf-8") as f:
        json.dump(ast_result, f, ensure_ascii=False, indent=2)
    print(f"\n💾 AST已保存到 generated_ast.json")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ast_template_engine.py —— AST模板引擎

基于前三个组件的结果填充AST生成SQL，支持每次确认后增量更新AST。
"""

import json
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import copy

class ASTNodeType(Enum):
    """AST节点类型枚举"""
    PROGRAM = "Program"
    SELECT = "Select"
    COLUMN = "Column"
    LITERAL = "Literal"
    FUNC = "Func"
    BINARY = "Binary"
    UNARY = "Unary"
    CASE = "Case"
    CAST = "Cast"
    SUBQUERY = "Subquery"
    TABLE = "Table"
    JOIN = "Join"
    ORDER_ITEM = "OrderItem"
    LIMIT = "Limit"
    RAW = "Raw"

class AggregationType(Enum):
    """聚合类型枚举"""
    COUNT = "COUNT"
    SUM = "SUM"
    AVG = "AVG"
    MAX = "MAX"
    MIN = "MIN"

@dataclass
class ASTNode:
    """AST节点基类"""
    type: ASTNodeType
    data: Dict[str, Any] = field(default_factory=dict)
    children: List['ASTNode'] = field(default_factory=list)
    parent: Optional['ASTNode'] = None

@dataclass
class QueryContext:
    """查询上下文"""
    intent_result: Dict[str, Any]
    field_matches: List[Any]  # MetricMatch列表
    confirmed_items: List[Any]  # ConfirmationItem列表
    dialect: str = "dm"
    target_dialect: str = "dm"

@dataclass
class ASTTemplate:
    """AST模板"""
    name: str
    description: str
    template: Dict[str, Any]
    required_fields: List[str]
    optional_fields: List[str] = field(default_factory=list)

class ASTTemplateEngine:
    """AST模板引擎"""
    
    def __init__(self, dialect: str = "dm", target_dialect: str = "dm"):
        """
        初始化AST模板引擎
        
        Args:
            dialect: 源方言
            target_dialect: 目标方言
        """
        self.dialect = dialect
        self.target_dialect = target_dialect
        self.templates = self._initialize_templates()
        self.current_ast: Optional[Dict[str, Any]] = None
        self.query_context: Optional[QueryContext] = None
    
    def _initialize_templates(self) -> Dict[str, ASTTemplate]:
        """初始化AST模板"""
        templates = {}
        
        # 基础查询模板
        templates["basic_select"] = ASTTemplate(
            name="basic_select",
            description="基础SELECT查询模板",
            template={
                "type": "Select",
                "distinct": False,
                "projections": [],
                "from": {"relations": []},
                "where": None,
                "group_by": None,
                "having": None,
                "order_by": None,
                "limit": None
            },
            required_fields=["projections", "from"],
            optional_fields=["where", "group_by", "having", "order_by", "limit"]
        )
        
        # 对比分析模板
        templates["comparison_analysis"] = ASTTemplate(
            name="comparison_analysis",
            description="对比分析查询模板",
            template={
                "type": "Select",
                "distinct": False,
                "projections": [],
                "from": {"relations": []},
                "where": None,
                "group_by": None,
                "having": None,
                "order_by": None,
                "limit": None
            },
            required_fields=["projections", "from", "group_by"],
            optional_fields=["where", "having", "order_by", "limit"]
        )
        
        # 趋势分析模板
        templates["trend_analysis"] = ASTTemplate(
            name="trend_analysis",
            description="趋势分析查询模板",
            template={
                "type": "Select",
                "distinct": False,
                "projections": [],
                "from": {"relations": []},
                "where": None,
                "group_by": None,
                "having": None,
                "order_by": None,
                "limit": None
            },
            required_fields=["projections", "from", "group_by", "order_by"],
            optional_fields=["where", "having", "limit"]
        )
        
        return templates
    
    def initialize_query(self, intent_result: Dict[str, Any], field_matches: List[Any]) -> str:
        """
        初始化查询AST
        
        Args:
            intent_result: 意图解析结果
            field_matches: 字段匹配结果
            
        Returns:
            查询ID
        """
        # 创建查询上下文
        self.query_context = QueryContext(
            intent_result=intent_result,
            field_matches=field_matches,
            confirmed_items=[],
            dialect=self.dialect,
            target_dialect=self.target_dialect
        )
        
        # 根据查询类型选择模板
        query_type = intent_result.get("query_type", "basic_select")
        template_name = self._select_template(query_type)
        
        # 初始化AST
        self.current_ast = self._create_initial_ast(template_name)
        
        return f"query_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    def _select_template(self, query_type: str) -> str:
        """根据查询类型选择模板"""
        template_mapping = {
            "对比分析": "comparison_analysis",
            "趋势分析": "trend_analysis",
            "统计汇总": "basic_select",
            "基础查询": "basic_select"
        }
        return template_mapping.get(query_type, "basic_select")
    
    def _create_initial_ast(self, template_name: str) -> Dict[str, Any]:
        """创建初始AST"""
        template = self.templates[template_name]
        ast = copy.deepcopy(template.template)
        
        # 添加元数据
        ast["meta"] = {
            "template_name": template_name,
            "created_at": datetime.now().isoformat(),
            "dialect": self.dialect,
            "target_dialect": self.target_dialect,
            "status": "initialized"
        }
        
        return ast
    
    def update_ast_on_confirmation(self, confirmation_item: Any) -> bool:
        """
        根据确认项更新AST
        
        Args:
            confirmation_item: 确认项
            
        Returns:
            是否更新成功
        """
        if not self.current_ast or not self.query_context:
            return False
        
        try:
            # 根据确认类型更新AST
            if confirmation_item.type.value == "field_match":
                self._update_field_match(confirmation_item)
            elif confirmation_item.type.value == "associative_fields":
                # 联想字段与普通字段一致，作为补充投影加入
                self._update_field_match(confirmation_item)
            elif confirmation_item.type.value == "aggregation":
                self._update_aggregation(confirmation_item)
            elif confirmation_item.type.value == "time_condition":
                self._update_time_condition(confirmation_item)
            elif confirmation_item.type.value == "group_by":
                self._update_group_by(confirmation_item)
            elif confirmation_item.type.value == "final_sql":
                self._update_final_sql(confirmation_item)
            
            # 更新元数据
            self.current_ast["meta"]["last_updated"] = datetime.now().isoformat()
            self.current_ast["meta"]["status"] = "updated"
            
            # 添加到已确认项
            self.query_context.confirmed_items.append(confirmation_item)
            
            return True
            
        except Exception as e:
            print(f"更新AST失败: {e}")
            return False
    
    def _update_field_match(self, confirmation_item: Any):
        """更新字段匹配"""
        if not confirmation_item.selected_option is None:
            selected_field = confirmation_item.options[confirmation_item.selected_option]
            
            # 创建投影项
            projection = self._create_projection_from_field(selected_field)
            
            # 添加到projections
            if "projections" not in self.current_ast:
                self.current_ast["projections"] = []
            
            # 检查是否已存在相同的投影
            existing = False
            for existing_proj in self.current_ast["projections"]:
                if (existing_proj.get("type") == "Func" and 
                    existing_proj.get("name") == projection["name"] and
                    existing_proj.get("args", [{}])[0].get("name") == projection["args"][0]["name"]):
                    existing = True
                    break
            
            if not existing:
                self.current_ast["projections"].append(projection)
    
    def _create_projection_from_field(self, field_data: Dict[str, Any]) -> Dict[str, Any]:
        """从字段数据创建投影项"""
        table_name = field_data.get("table_name", "")
        field_name = field_data.get("field_name", "")
        aggregation_type = field_data.get("aggregation_type", "COUNT")
        
        # 创建聚合函数
        if aggregation_type == "COUNT":
            return {
                "type": "Func",
                "name": "COUNT",
                "args": [{
                    "type": "Column",
                    "name": f"{table_name}.{field_name}",
                    "alias": "",
                    "star": False
                }],
                "alias": f"{field_name}_count"
            }
        elif aggregation_type == "SUM":
            return {
                "type": "Func",
                "name": "SUM",
                "args": [{
                    "type": "Column",
                    "name": f"{table_name}.{field_name}",
                    "alias": "",
                    "star": False
                }],
                "alias": f"{field_name}_sum"
            }
        elif aggregation_type == "AVG":
            return {
                "type": "Func",
                "name": "AVG",
                "args": [{
                    "type": "Column",
                    "name": f"{table_name}.{field_name}",
                    "alias": "",
                    "star": False
                }],
                "alias": f"{field_name}_avg"
            }
        else:
            # 默认返回原始字段
            return {
                "type": "Column",
                "name": f"{table_name}.{field_name}",
                "alias": field_name,
                "star": False
            }
    
    def _update_aggregation(self, confirmation_item: Any):
        """更新聚合方式"""
        if not confirmation_item.selected_option is None:
            selected_aggregation = confirmation_item.options[confirmation_item.selected_option]
            aggregation_type = selected_aggregation.get("type", "COUNT")
            
            # 更新现有投影的聚合方式
            if "projections" in self.current_ast:
                for projection in self.current_ast["projections"]:
                    if projection.get("type") == "Func":
                        projection["name"] = aggregation_type
    
    def _update_time_condition(self, confirmation_item: Any):
        """更新时间条件"""
        if not confirmation_item.selected_option is None:
            selected_condition = confirmation_item.options[confirmation_item.selected_option]
            condition_type = selected_condition.get("type", "years")
            values = selected_condition.get("values", [])
            
            # 创建WHERE条件
            where_condition = self._create_time_where_condition(condition_type, values)
            
            if where_condition:
                self.current_ast["where"] = where_condition
    
    def _create_time_where_condition(self, condition_type: str, values: List[Any]) -> Optional[Dict[str, Any]]:
        """创建时间WHERE条件"""
        if condition_type == "years" and values:
            # 创建年份条件
            year_conditions = []
            for year in values:
                year_condition = {
                    "type": "Binary",
                    "op": "AND",
                    "left": {
                        "type": "Func",
                        "name": "EXTRACT",
                        "args": [{
                            "type": "Literal",
                            "kind": "string",
                            "value": "YEAR"
                        }, {
                            "type": "Column",
                            "name": "PASS_TIME",
                            "alias": "",
                            "star": False
                        }]
                    },
                    "right": {
                        "type": "Literal",
                        "kind": "int",
                        "value": year
                    }
                }
                year_conditions.append(year_condition)
            
            if len(year_conditions) == 1:
                return year_conditions[0]
            elif len(year_conditions) > 1:
                # 多个年份用OR连接
                result = year_conditions[0]
                for condition in year_conditions[1:]:
                    result = {
                        "type": "Binary",
                        "op": "OR",
                        "left": result,
                        "right": condition
                    }
                return result
        
        return None
    
    def _update_group_by(self, confirmation_item: Any):
        """更新分组字段"""
        if not confirmation_item.selected_option is None:
            selected_group = confirmation_item.options[confirmation_item.selected_option]
            group_field = selected_group.get("field", "")
            
            # 创建分组项
            group_item = {
                "type": "Column",
                "name": group_field,
                "alias": "",
                "star": False
            }
            
            if "group_by" not in self.current_ast:
                self.current_ast["group_by"] = []
            
            # 检查是否已存在
            existing = False
            for existing_group in self.current_ast["group_by"]:
                if existing_group.get("name") == group_field:
                    existing = True
                    break
            
            if not existing:
                self.current_ast["group_by"].append(group_item)
    
    def _update_final_sql(self, confirmation_item: Any):
        """更新最终SQL"""
        # 这里可以添加最终SQL的验证和优化逻辑
        pass
    
    def add_table_relation(self, table_name: str, alias: Optional[str] = None):
        """添加表关系"""
        if "from" not in self.current_ast:
            self.current_ast["from"] = {"relations": []}
        
        table_relation = {
            "type": "Table",
            "name": table_name,
            "alias": alias or table_name.split(".")[-1]
        }
        
        # 检查是否已存在
        existing = False
        for relation in self.current_ast["from"]["relations"]:
            if relation.get("name") == table_name:
                existing = True
                break
        
        if not existing:
            self.current_ast["from"]["relations"].append(table_relation)
    
    def add_join_relation(self, left_table: str, right_table: str, join_condition: Dict[str, Any], 
                         join_type: str = "INNER"):
        """添加JOIN关系"""
        if "from" not in self.current_ast:
            self.current_ast["from"] = {"relations": []}
        
        join_relation = {
            "type": "Join",
            "left": {
                "type": "Table",
                "name": left_table,
                "alias": left_table.split(".")[-1]
            },
            "right": {
                "type": "Table",
                "name": right_table,
                "alias": right_table.split(".")[-1]
            },
            "on": join_condition,
            "kind": join_type
        }
        
        self.current_ast["from"]["relations"].append(join_relation)
    
    def generate_sql(self) -> str:
        """生成SQL语句"""
        if not self.current_ast:
            return ""
        
        try:
            # 这里应该调用SQL生成器，暂时返回简化的SQL
            return self._ast_to_sql_simple(self.current_ast)
        except Exception as e:
            return f"SQL生成失败: {e}"
    
    def _ast_to_sql_simple(self, ast: Dict[str, Any]) -> str:
        """简化的AST到SQL转换"""
        if ast.get("type") != "Select":
            return ""
        
        sql_parts = []
        
        # SELECT子句
        projections = ast.get("projections", [])
        if projections:
            select_items = []
            for proj in projections:
                if proj.get("type") == "Func":
                    func_name = proj.get("name", "")
                    args = proj.get("args", [])
                    if args and args[0].get("type") == "Column":
                        column_name = args[0].get("name", "")
                        alias = proj.get("alias", "")
                        if alias:
                            select_items.append(f"{func_name}({column_name}) AS {alias}")
                        else:
                            select_items.append(f"{func_name}({column_name})")
                elif proj.get("type") == "Column":
                    column_name = proj.get("name", "")
                    alias = proj.get("alias", "")
                    if alias:
                        select_items.append(f"{column_name} AS {alias}")
                    else:
                        select_items.append(column_name)
            
            if select_items:
                sql_parts.append(f"SELECT {', '.join(select_items)}")
        
        # FROM子句
        from_clause = ast.get("from", {})
        relations = from_clause.get("relations", [])
        if relations:
            from_items = []
            for relation in relations:
                if relation.get("type") == "Table":
                    table_name = relation.get("name", "")
                    alias = relation.get("alias", "")
                    if alias:
                        from_items.append(f"{table_name} {alias}")
                    else:
                        from_items.append(table_name)
                elif relation.get("type") == "Join":
                    # 简化处理JOIN
                    left = relation.get("left", {})
                    right = relation.get("right", {})
                    join_type = relation.get("kind", "INNER")
                    on_condition = relation.get("on", {})
                    
                    left_table = f"{left.get('name', '')} {left.get('alias', '')}"
                    right_table = f"{right.get('name', '')} {right.get('alias', '')}"
                    
                    if on_condition:
                        from_items.append(f"{left_table} {join_type} JOIN {right_table} ON {on_condition}")
                    else:
                        from_items.append(f"{left_table} {join_type} JOIN {right_table}")
            
            if from_items:
                sql_parts.append(f"FROM {', '.join(from_items)}")
        
        # WHERE子句
        where_clause = ast.get("where")
        if where_clause:
            sql_parts.append(f"WHERE {self._condition_to_sql(where_clause)}")
        
        # GROUP BY子句
        group_by = ast.get("group_by", [])
        if group_by:
            group_items = []
            for group in group_by:
                if group.get("type") == "Column":
                    group_items.append(group.get("name", ""))
            if group_items:
                sql_parts.append(f"GROUP BY {', '.join(group_items)}")
        
        # ORDER BY子句
        order_by = ast.get("order_by", [])
        if order_by:
            order_items = []
            for order in order_by:
                if order.get("type") == "OrderItem":
                    expr = order.get("expr", {})
                    direction = order.get("direction", "ASC")
                    if expr.get("type") == "Column":
                        order_items.append(f"{expr.get('name', '')} {direction}")
            if order_items:
                sql_parts.append(f"ORDER BY {', '.join(order_items)}")
        
        return " ".join(sql_parts)
    
    def _condition_to_sql(self, condition: Dict[str, Any]) -> str:
        """将条件转换为SQL"""
        if condition.get("type") == "Binary":
            op = condition.get("op", "")
            left = condition.get("left", {})
            right = condition.get("right", {})
            
            left_sql = self._condition_to_sql(left) if left else ""
            right_sql = self._condition_to_sql(right) if right else ""
            
            return f"({left_sql} {op} {right_sql})"
        elif condition.get("type") == "Func":
            func_name = condition.get("name", "")
            args = condition.get("args", [])
            if args:
                arg_sqls = [self._condition_to_sql(arg) for arg in args]
                return f"{func_name}({', '.join(arg_sqls)})"
        elif condition.get("type") == "Column":
            return condition.get("name", "")
        elif condition.get("type") == "Literal":
            value = condition.get("value", "")
            kind = condition.get("kind", "string")
            if kind == "string":
                return f"'{value}'"
            else:
                return str(value)
        
        return ""
    
    def get_ast_status(self) -> Dict[str, Any]:
        """获取AST状态"""
        if not self.current_ast:
            return {"status": "not_initialized"}
        
        return {
            "status": self.current_ast.get("meta", {}).get("status", "unknown"),
            "template_name": self.current_ast.get("meta", {}).get("template_name", "unknown"),
            "created_at": self.current_ast.get("meta", {}).get("created_at", ""),
            "last_updated": self.current_ast.get("meta", {}).get("last_updated", ""),
            "projections_count": len(self.current_ast.get("projections", [])),
            "relations_count": len(self.current_ast.get("from", {}).get("relations", [])),
            "has_where": self.current_ast.get("where") is not None,
            "has_group_by": len(self.current_ast.get("group_by", [])) > 0 if self.current_ast.get("group_by") else False,
            "has_order_by": len(self.current_ast.get("order_by", [])) > 0 if self.current_ast.get("order_by") else False
        }
    
    def export_ast(self) -> Dict[str, Any]:
        """导出AST"""
        if not self.current_ast:
            return {}
        
        return copy.deepcopy(self.current_ast)
    
    def import_ast(self, ast_data: Dict[str, Any]) -> bool:
        """导入AST"""
        try:
            self.current_ast = copy.deepcopy(ast_data)
            return True
        except Exception as e:
            print(f"导入AST失败: {e}")
            return False

def main():
    """测试AST模板引擎"""
    from intent_parser import IntentParser
    from field_matcher import FieldMatcher
    from confirmation_manager import ConfirmationManager, ConfirmationItem, ConfirmationType, ConfirmationStatus
    
    # 创建组件
    intent_parser = IntentParser()
    field_matcher = FieldMatcher()
    confirmation_manager = ConfirmationManager()
    ast_engine = ASTTemplateEngine()
    
    # # 测试问题
    # test_question = "请对比2023和2024年Q3长洲船闸的过闸艘次"
    
    # print("="*80)
    # print("🔧 AST模板引擎测试")
    # print("="*80)
    # print(f"测试问题：{test_question}")
    # print("="*80)
    
    # # 1. 解析意图
    # print("🔍 步骤1：解析意图")
    # intent_result = intent_parser.parse_intent(test_question)
    # print(intent_parser.format_intent_summary(intent_result))
    
    # # 2. 字段匹配
    # print("\n🎯 步骤2：字段匹配")
    # field_matches = field_matcher.match_metrics_to_fields(intent_result)
    # print(field_matcher.format_matching_results(field_matches))
    
    # # 3. 初始化查询
    # print("\n🔧 步骤3：初始化查询")
    # query_id = ast_engine.initialize_query(intent_result, field_matches)
    # print(f"查询ID：{query_id}")
    
    # # 4. 显示初始AST状态
    # print("\n📊 步骤4：初始AST状态")
    # status = ast_engine.get_ast_status()
    # print(json.dumps(status, ensure_ascii=False, indent=2))
    
    # # 5. 模拟确认项更新
    # print("\n✅ 步骤5：模拟确认项更新")
    
    # # 模拟字段匹配确认
    # if field_matches:
    #     field_match = field_matches[0]
    #     if field_match.matched_fields:
    #         # 创建模拟确认项
    #         mock_confirmation = ConfirmationItem(
    #             id="mock_field_match",
    #             type=ConfirmationType.FIELD_MATCH,
    #             title="模拟字段匹配确认",
    #             description="测试字段匹配",
    #             options=[{
    #                 "table_name": field_match.matched_fields[0].table_name,
    #                 "field_name": field_match.matched_fields[0].field_name,
    #                 "field_type": field_match.matched_fields[0].field_type,
    #                 "field_comment": field_match.matched_fields[0].field_comment,
    #                 "relevance_score": field_match.matched_fields[0].relevance_score,
    #                 "match_reason": field_match.matched_fields[0].match_reason,
    #                 "aggregation_type": field_match.matched_fields[0].aggregation_type
    #             }],
    #             selected_option=0,
    #             status=ConfirmationStatus.CONFIRMED
    #         )
            
    #         # 更新AST
    #         success = ast_engine.update_ast_on_confirmation(mock_confirmation)
    #         print(f"字段匹配更新：{'成功' if success else '失败'}")
    
    # # 6. 添加表关系
    # print("\n📋 步骤6：添加表关系")
    # ast_engine.add_table_relation("ZH_DWS.DWS_SHIPLOCK_DATA", "dws")
    # print("添加表关系：ZH_DWS.DWS_SHIPLOCK_DATA")
    
    # # 7. 显示更新后的AST状态
    # print("\n📊 步骤7：更新后的AST状态")
    # status = ast_engine.get_ast_status()
    # print(json.dumps(status, ensure_ascii=False, indent=2))
    
    # # 8. 生成SQL
    # print("\n🔧 步骤8：生成SQL")
    # sql = ast_engine.generate_sql()
    # print(f"生成的SQL：\n{sql}")
    
    # # 9. 导出AST
    # print("\n📤 步骤9：导出AST")
    # exported_ast = ast_engine.export_ast()
    # print(f"导出的AST包含 {len(exported_ast)} 个字段")

if __name__ == "__main__":
    main()

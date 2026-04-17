#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
field_matcher.py —— 字段语义匹配器

使用大模型将业务意图中的指标与数据库schema进行语义匹配，
生成候选字段列表供用户确认。
"""

import json
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from schema_data import get_schema_info, format_schema_for_llm
from langchain_ollama import ChatOllama
from experience_library import load_experience_library
from ast_to_sql import program_to_sql
from llm_field_processor import LLMFieldProcessor, FieldProcessingResult

class AstIncrementalBuilder:
    """将 FieldMatch 增量转换为统一 AST 并渲染 SQL 的小工具。

    增强要点：
    - 支持基于 intent 的时间条件 seed（years/quarters/months/date_range）
    - 支持基于 intent 的分组（如 月份/季度）
    - 基于字段语义推断聚合（COUNT/SUM），并添加到 projections
    - 优先使用匹配到的时间列（如 PASS_TIME）构造时间筛选
    """

    def __init__(self) -> None:
        self.program: Dict[str, Any] = {
            "type": "Program",
            "dialect": "dm",
            "meta": {"normalized_sql": "", "source_hash": "", "errors": [], "changes": []},
            "statements": [
                {
                    "type": "Select",
                    "distinct": False,
                    "projections": [],
                    "from": {"relations": []},
                    "where": None,
                    "group_by": [],
                    "having": None,
                    "order_by": None,
                    "limit": None,
                }
            ],
        }
        self.time_column_name: Optional[str] = None
        self._cached_intent: Dict[str, Any] = {}
        self._time_applied: bool = False
        self._group_applied: bool = False
        self.entity_id_column_name: Optional[str] = None
        self.entity_code_map: Dict[str, str] = {
            "长洲船闸": "CZ",
        }
        # 初始化LLM字段处理器
        self.llm_processor = LLMFieldProcessor()

    def _get_select(self) -> Dict[str, Any]:
        return self.program["statements"][0]

    def _ensure_table_in_from(self, table_name: str) -> None:
        sel = self._get_select()
        rels = sel["from"].get("relations") or []
        for r in rels:
            if r.get("type") == "Table" and r.get("name") == table_name:
                return
        rels.append({"type": "Table", "name": table_name, "alias": ""})
        sel["from"]["relations"] = rels

    def _append_projection_once(self, column_name: str, agg: Optional[str] = None, alias: str = "") -> None:
        sel = self._get_select()
        projs = sel.get("projections") or []

        def proj_key(p: Dict[str, Any]) -> str:
            if p.get("type") == "Func":
                args = p.get("args") or []
                arg_sql = args[0].get("name") if args and args[0].get("type") == "Column" else ""
                return f"FUNC::{p.get('name')}::{arg_sql}"
            if p.get("type") == "Column":
                return f"COL::{p.get('name')}"
            return str(p)

        existing = {proj_key(p) for p in projs}
        if agg:
            key = f"FUNC::{agg}::{column_name}"
            if key not in existing:
                projs.append({
                    "type": "Func",
                    "name": agg,
                    "args": [{"type": "Column", "name": column_name, "alias": "", "star": False}],
                    "alias": alias or "",
                })
        else:
            key = f"COL::{column_name}"
            if key not in existing:
                projs.append({"type": "Column", "name": column_name, "alias": "", "star": False})
        sel["projections"] = projs

    def _append_count_star_once(self, alias: str = "count_value") -> None:
        sel = self._get_select()
        projs = sel.get("projections") or []

        def proj_key(p: Dict[str, Any]) -> str:
            if p.get("type") == "Func" and p.get("name") == "COUNT":
                args = p.get("args") or []
                if args and args[0].get("type") == "Column" and args[0].get("star"):
                    return "FUNC::COUNT::*"
            return ""

        existing = {proj_key(p) for p in projs}
        if "FUNC::COUNT::*" in existing:
            return
        projs.append({
            "type": "Func",
            "name": "COUNT",
            "args": [{"type": "Column", "name": "", "alias": "", "star": True}],
            "alias": alias or "",
        })
        sel["projections"] = projs

    def _has_aggregate_projection(self) -> bool:
        sel = self._get_select()
        for p in sel.get("projections") or []:
            if p.get("type") == "Func" and p.get("name") in {"COUNT", "SUM", "AVG", "MAX", "MIN"}:
                return True
        return False

    def _append_count_on_column_once(self, column_name: str, alias: str = "count_value") -> None:
        sel = self._get_select()
        projs = sel.get("projections") or []
        key = f"FUNC::COUNT::{column_name}"
        def proj_key(p: Dict[str, Any]) -> str:
            if p.get("type") == "Func" and p.get("name") == "COUNT":
                args = p.get("args") or []
                if args and args[0].get("type") == "Column":
                    return f"FUNC::COUNT::{args[0].get('name')}"
            return ""
        if key in {proj_key(p) for p in projs}:
            return
        projs.append({
            "type": "Func",
            "name": "COUNT",
            "args": [{"type": "Column", "name": column_name, "alias": "", "star": False}],
            "alias": alias or "",
        })
        sel["projections"] = projs

    def _has_entity_condition(self, where_condition: Dict[str, Any], entity_column: str, entity_code: str) -> bool:
        """检查WHERE条件中是否已经存在指定的实体条件"""
        if not where_condition:
            return False
        
        # 递归检查WHERE条件树
        def check_condition(cond: Dict[str, Any]) -> bool:
            if not isinstance(cond, dict):
                return False
            
            cond_type = cond.get("type", "")
            
            # 检查Binary条件（如 STATION_ID = 'CZ'）
            if cond_type == "Binary" and cond.get("op") == "EQ":
                left = cond.get("left", {})
                right = cond.get("right", {})
                
                if (left.get("type") == "Column" and 
                    left.get("name") == entity_column and
                    right.get("type") == "Literal" and
                    right.get("value") == f"'{entity_code}'"):
                    return True
            
            # 检查AND条件
            elif cond_type == "Binary" and cond.get("op") == "AND":
                return (check_condition(cond.get("left", {})) or 
                        check_condition(cond.get("right", {})))
            
            return False
        
        return check_condition(where_condition)

    def _and_where(self, new_expr: Dict[str, Any]) -> None:
        sel = self._get_select()
        if not sel.get("where"):
            sel["where"] = new_expr
        else:
            sel["where"] = {
                "type": "Binary",
                "op": "AND",
                "left": sel["where"],
                "right": new_expr,
            }

    def _eq(self, column_name: str, literal_value: Any, kind: str = "string") -> Dict[str, Any]:
        return {
            "type": "Binary",
            "op": "EQ",
            "left": {"type": "Column", "name": column_name, "alias": "", "star": False},
            "right": {"type": "Literal", "kind": kind, "value": literal_value},
        }

    def _add_group_by_once(self, column_name: str) -> None:
        sel = self._get_select()
        gb = sel.get("group_by") or []
        names = {g.get("name") for g in gb if g.get("type") == "Column"}
        if column_name not in names:
            gb.append({"type": "Column", "name": column_name, "alias": "", "star": False})
            sel["group_by"] = gb

    def _guess_aggregation(self, field: "FieldMatch") -> Optional[str]:
        name = (field.field_name or "").lower()
        comment = (field.field_comment or "").lower()
        if any(k in name or k in comment for k in ["数量", "艘次", "count", "num"]):
            return "COUNT"
        if any(k in name or k in comment for k in ["金额", "吨", "吨位", "weight", "sum"]):
            return "SUM"
        return None

    def _ensure_metric_projection(self) -> None:
        """若还没有聚合投影，根据意图和上下文补一个 COUNT。"""
        if self._has_aggregate_projection():
            return
        if self.entity_id_column_name:
            self._append_count_on_column_once(self.entity_id_column_name, alias="count_value")
        else:
            self._append_count_star_once(alias="count_value")

    def apply_field(self, field: "FieldMatch") -> None:
        table = field.table_name
        col = f"{table}.{field.field_name}" if table else field.field_name
        if table:
            self._ensure_table_in_from(table)

        category = field.field_category or ""
        relation = field.business_relation or ""

        if ("核心" in category) or ("计算" in category) or ("直接" in relation):
            agg = self._guess_aggregation(field)
            self._append_projection_once(col, agg=agg)
            # 确保至少有一个聚合
            self._ensure_metric_projection()

        if ("筛选" in relation) or ("筛选" in category):
            # 仅当无法解析具体取值时再回退 Raw；常见的“时间/状态”类尝试具体表达
            note = (field.field_comment or "").lower()
            name_lower = (field.field_name or "").lower()
            # 标记时间列
            if any(k in name_lower or k in note for k in ["pass_time", "过闸时间", "时间"]):
                self.time_column_name = col
                # 若第一次识别到时间列，且已有意图缓存，立即应用时间与分组条件
                self._apply_time_from_cached_intent()
                self._apply_group_from_cached_intent()
            # 船闸实体：优先使用主键ID列 + 编码，而非名称等值
            # 但要避免重复添加条件（set_intent已经添加过了）
            elif ("名称" in note or name_lower.endswith("name")) and (self._cached_intent.get("entity")):
                # 检查是否已经在WHERE条件中存在相同的实体条件
                entity = self._cached_intent.get("entity")
                code = None
                try:
                    code = self.entity_code_map.get(entity)
                except Exception:
                    code = None
                if self.entity_id_column_name and code:
                    # 检查是否已经存在相同的条件，避免重复添加
                    existing_conditions = self._get_select().get("where", {})
                    if not self._has_entity_condition(existing_conditions, self.entity_id_column_name, code):
                        self._and_where(self._eq(self.entity_id_column_name, f"'{code}'"))
            # 船舶状态：若指标包含过闸，则默认选择 已过闸（按参考SQL：CURRSTATE_NAME = '4'）
            elif any(k in note for k in ["状态"]) and ("metrics" in self._cached_intent):
                metrics = "|".join(self._cached_intent.get("metrics", [])).lower()
                if "过闸" in metrics:
                    # 统一写成字符串码 '4'
                    self._and_where(self._eq(col, "'4'"))
            else:
                raw = {"type": "Raw", "repr": f"/* filter {col} */"}
                self._and_where(raw)

        if ("分组" in relation) or ("分组" in category):
            # 检查是否为时间字段，如果是时间字段且有具体的时间筛选条件，则不添加到分组中
            note = (field.field_comment or "").lower()
            name_lower = (field.field_name or "").lower()
            is_time_field = any(k in name_lower or k in note for k in ["pass_time", "过闸时间", "时间"])
            
            if is_time_field and self._cached_intent:
                time_conditions = (self._cached_intent or {}).get("time_conditions", {}) or {}
                has_specific_time_filters = (
                    time_conditions.get("years") or 
                    time_conditions.get("quarters") or 
                    time_conditions.get("months") or 
                    time_conditions.get("date_range")
                )
                # 如果是时间字段且有具体的时间筛选条件，跳过分组
                if has_specific_time_filters:
                    return
            
            self._add_group_by_once(col)

    def apply_categorical_choice(self, field: "FieldMatch", choice: str) -> None:
        """使用LLM动态处理分类字段的选择，支持回退到原有逻辑"""
        table = field.table_name
        col = f"{table}.{field.field_name}" if table else field.field_name
        if table:
            self._ensure_table_in_from(table)
        
        # 构建用户问题上下文（如果有缓存的intent）
        user_question = ""
        if hasattr(self, '_cached_intent') and self._cached_intent:
            user_question = self._cached_intent.get('original_question', '')
        
        # 使用LLM处理器处理分类字段
        field_info = {
            'name': field.field_name,
            'comment': field.field_comment,
            'table': field.table_name,
            'possible_values': []  # 可以根据需要扩展
        }
        context = {
            'question': user_question,
            'intent': self._cached_intent,
            'other_fields': []
        }
        
        result = self.llm_processor.process_categorical_field(
            field_info=field_info,
            user_choice=choice,
            context=context
        )
        
        if result.success:
            print(f"[DEBUG] LLM处理成功: {result.explanation}")
            
            # 应用WHERE条件
            if result.conditions:
                for condition_dict in result.conditions:
                    # 将字典格式的条件转换为AST节点
                    condition_ast = self._dict_to_ast_condition(condition_dict, col)
                    if condition_ast:
                        self._and_where(condition_ast)
            
            # 应用GROUP BY
            if result.group_columns:
                for field_name in result.group_columns:
                    if field_name == field.field_name:
                        self._add_group_by_once(col)
                    else:
                        # 处理其他字段的GROUP BY
                        self._add_group_by_once(field_name)
            
            # 应用时间过滤
            if result.action in ["both", "filter"] and self.time_column_name:
                # 如果LLM建议需要时间过滤，可以在这里添加逻辑
                pass
                
        else:
            # 回退到原有的硬编码逻辑
            print(f"[DEBUG] LLM处理失败，使用回退逻辑: {result.explanation}")
            self._apply_categorical_choice_fallback(field, choice)

    def _apply_categorical_choice_fallback(self, field: "FieldMatch", choice: str) -> None:
        """原有的硬编码分类字段处理逻辑作为回退"""
        table = field.table_name
        col = f"{table}.{field.field_name}" if table else field.field_name
        
        fname = (field.field_name or "").upper()
        comment = (field.field_comment or "").lower()
        is_pass_way = fname == "PASS_WAY" or ("上行" in comment and "下行" in comment)

        if is_pass_way:
            ch = choice.strip().lower()
            if ch in ("both", "all", "上下行都要", "both-directions"):
                # 生成IN条件：PASS_WAY IN ('上行', '下行')
                in_condition = {
                    "type": "In",
                    "expr": {"type": "Column", "name": col},
                    "set": [
                        {"type": "Literal", "kind": "string", "value": "上行"},
                        {"type": "Literal", "kind": "string", "value": "下行"}
                    ]
                }
                self._and_where(in_condition)
                self._add_group_by_once(col)
                return
            if ch in ("up", "上行"):
                self._and_where(self._eq(col, "'上行'"))
                return
            if ch in ("down", "下行"):
                self._and_where(self._eq(col, "'下行'"))
                return
        # 默认：作为分组维度
        self._add_group_by_once(col)

    def _dict_to_ast_condition(self, condition_dict: Dict[str, Any], column_name: str) -> Optional[Dict[str, Any]]:
        """将字典格式的条件转换为AST节点"""
        try:
            # 检查是否已经是完整的AST格式
            if condition_dict.get('type') == 'Binary':
                # 直接返回AST格式的条件
                return condition_dict
            
            # 处理简化格式
            op = condition_dict.get('operator')
            value = condition_dict.get('value')
            
            if op == '=' or op == 'EQ':
                return self._eq(column_name, f"'{value}'")
            elif op == 'IN':
                if isinstance(value, list):
                    # 构建IN条件 - 使用正确的AST格式，直接作为数组而不是List类型
                    return {
                        "type": "In",
                        "expr": {"type": "Column", "name": column_name},
                        "set": [{"type": "Literal", "kind": "string", "value": str(v)} for v in value]
                    }
            return None
        except Exception as e:
            print(f"[DEBUG] 条件转换失败: {e}")
            return None

    def _apply_time_filtering_from_llm_result(self, time_filtering: Dict[str, Any]) -> None:
        """根据LLM结果应用时间过滤"""
        try:
            filter_type = time_filtering.get('type')
            if filter_type == 'date_range':
                start_date = time_filtering.get('start_date')
                end_date = time_filtering.get('end_date')
                if start_date and end_date and self.time_column_name:
                    # 构建日期范围条件
                    condition = {
                        "type": "BinaryOp",
                        "op": "AND",
                        "left": {
                            "type": "BinaryOp",
                            "op": ">=",
                            "left": {"type": "Identifier", "name": self.time_column_name},
                            "right": {"type": "StringLiteral", "value": start_date}
                        },
                        "right": {
                            "type": "BinaryOp",
                            "op": "<=",
                            "left": {"type": "Identifier", "name": self.time_column_name},
                            "right": {"type": "StringLiteral", "value": end_date}
                        }
                    }
                    self._and_where(condition)
        except Exception as e:
            print(f"[DEBUG] 时间过滤应用失败: {e}")

    def apply_status_choice(self, field: "FieldMatch", choice: str) -> None:
        """使用LLM动态处理状态字段的选择，支持回退到原有逻辑"""
        table = field.table_name
        col = f"{table}.{field.field_name}" if table else field.field_name
        if table:
            self._ensure_table_in_from(table)
        
        # 构建用户问题上下文（如果有缓存的intent）
        user_question = ""
        if hasattr(self, '_cached_intent') and self._cached_intent:
            user_question = self._cached_intent.get('original_question', '')
        
        # 使用LLM处理器处理状态字段
        field_info = {
            'name': field.field_name,
            'comment': field.field_comment,
            'table': field.table_name,
            'possible_values': []  # 可以根据需要扩展
        }
        context = {
            'question': user_question,
            'intent': self._cached_intent,
            'other_fields': []
        }
        
        result = self.llm_processor.process_status_field(
            field_info=field_info,
            user_choice=choice,
            context=context
        )
        
        if result.success:
            print(f"[DEBUG] LLM状态处理成功: {result.explanation}")
            
            # 应用WHERE条件
            if result.conditions:
                for condition_dict in result.conditions:
                    # 将字典格式的条件转换为AST节点
                    condition_ast = self._dict_to_ast_condition(condition_dict, col)
                    if condition_ast:
                        self._and_where(condition_ast)
        else:
            # 回退到原有的硬编码逻辑
            print(f"[DEBUG] LLM状态处理失败，使用回退逻辑: {result.explanation}")
            self._apply_status_choice_fallback(field, choice)

    def _apply_status_choice_fallback(self, field: "FieldMatch", choice: str) -> None:
        """原有的硬编码状态字段处理逻辑作为回退"""
        table = field.table_name
        col = f"{table}.{field.field_name}" if table else field.field_name
        
        ch = choice.strip()
        
        # 状态码映射表
        status_code_map = {
            "已报闸缴费": "1",
            "调度中": "2", 
            "已过闸": "4"
        }
        
        if ch in status_code_map:
            # 使用状态码而不是中文名称
            status_code = status_code_map[ch]
            self._and_where(self._eq(col, f"'{status_code}'"))

    def _ensure_time_column(self, all_fields: List["FieldMatch"]) -> None:
        if self.time_column_name:
            return
        # 在匹配字段中寻找时间列
        for f in all_fields:
            nm = (f.field_name or "").lower()
            cm = (f.field_comment or "").lower()
            if any(k in nm or k in cm for k in ["pass_time", "过闸时间", "时间"]):
                table = f.table_name
                self.time_column_name = f"{table}.{f.field_name}" if table else f.field_name
                if table:
                    self._ensure_table_in_from(table)
                break

    def set_intent(self, intent_result: Dict[str, Any], all_field_matches: List["FieldMatch"]) -> None:
        """缓存意图并尽可能应用时间/分组条件（幂等，可多次调用）。"""
        self._cached_intent = intent_result or {}
        self._ensure_time_column(all_field_matches)
        # 实体 -> 主键ID 列规则（当前针对 ZH_DWS.DWS_SHIPLOCK_DATA.STATION_ID）
        entity = (self._cached_intent or {}).get("entity") or ""
        if entity:
            self._ensure_table_in_from("ZH_DWS.DWS_SHIPLOCK_DATA")
            self.entity_id_column_name = "ZH_DWS.DWS_SHIPLOCK_DATA.STATION_ID"
            code = self.entity_code_map.get(entity)
            if code:
                self._and_where(self._eq(self.entity_id_column_name, f"'{code}'"))
        # 如果已经有时间列，则尝试应用时间/分组条件
        self._apply_time_from_cached_intent()
        self._apply_group_from_cached_intent()
        # 确保存在度量聚合（如意图包含过闸艘次/数量）优先添加 COUNT(*) 兜底
        metrics = "|".join((self._cached_intent or {}).get("metrics", [])).lower()
        if any(k in metrics for k in ["过闸", "艘次", "数量", "count"]):
            self._ensure_metric_projection()

    def _apply_time_from_cached_intent(self) -> None:
        if self._time_applied:
            return
        if not self.time_column_name:
            return
        time_info = (self._cached_intent or {}).get("time_conditions", {}) or {}

        # 时间条件：完全使用 TO_CHAR 方案（参考 @长洲过闸统计.sql）
        if self.time_column_name and time_info:
            years = time_info.get("years") or []
            quarters = [str(q).upper() for q in (time_info.get("quarters") or [])]
            months = time_info.get("months") or []
            date_range = time_info.get("date_range") or ""

            # 年份：TO_CHAR(PASS_TIME, 'yyyy') = '2024'
            if years:
                exprs: List[Dict[str, Any]] = []
                for y in years:
                    exprs.append({
                        "type": "Binary",
                        "op": "EQ",
                        "left": {
                            "type": "Func",
                            "name": "TO_CHAR",
                            "args": [
                                {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                                {"type": "Literal", "kind": "string", "value": "'yyyy'"}
                            ],
                        },
                        "right": {"type": "Literal", "kind": "string", "value": f"'{int(y)}'"}
                    })
                cond = exprs[0]
                for e in exprs[1:]:
                    cond = {"type": "Binary", "op": "OR", "left": cond, "right": e}
                self._and_where(cond)

            # 月份：TO_CHAR(PASS_TIME, 'MM') IN ('07','08','09')
            if months:
                exprs: List[Dict[str, Any]] = []
                for m in months:
                    mm = int(m)
                    mm_s = f"'{mm:02d}'"
                    exprs.append({
                        "type": "Binary",
                        "op": "EQ",
                        "left": {
                            "type": "Func",
                            "name": "TO_CHAR",
                            "args": [
                                {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                                {"type": "Literal", "kind": "string", "value": "'MM'"}
                            ],
                        },
                        "right": {"type": "Literal", "kind": "string", "value": mm_s}
                    })
                if exprs:
                    cond = exprs[0]
                    for e in exprs[1:]:
                        cond = {"type": "Binary", "op": "OR", "left": cond, "right": e}
                    self._and_where(cond)

            # 季度：TO_CHAR(PASS_TIME, 'Q') = '3'
            if quarters:
                exprs: List[Dict[str, Any]] = []
                for q in quarters:
                    qn = q.replace('Q','') if 'Q' in q else q
                    exprs.append({
                        "type": "Binary",
                        "op": "EQ",
                        "left": {
                            "type": "Func",
                            "name": "TO_CHAR",
                            "args": [
                                {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                                {"type": "Literal", "kind": "string", "value": "'Q'"}
                            ],
                        },
                        "right": {"type": "Literal", "kind": "string", "value": f"'{qn}'"}
                    })
                if exprs:
                    cond = exprs[0]
                    for e in exprs[1:]:
                        cond = {"type": "Binary", "op": "OR", "left": cond, "right": e}
                    self._and_where(cond)

            # 日期范围（若传入 'YYYY-MM-DD ~ YYYY-MM-DD'）保留 Between
            if date_range and isinstance(date_range, str) and "~" in date_range:
                try:
                    start_s, end_s = [s.strip() for s in date_range.split("~", 1)]
                    between = {
                        "type": "Between",
                        "expr": {"type": "Column", "name": self.time_column_name},
                        "low": {"type": "Literal", "kind": "string", "value": start_s},
                        "high": {"type": "Literal", "kind": "string", "value": end_s},
                        "negated": False,
                    }
                    self._and_where(between)
                except Exception:
                    pass
        self._time_applied = True

    def _apply_group_from_cached_intent(self) -> None:
        if self._group_applied:
            return
        if not self.time_column_name:
            return
        
        # 检查是否有明确的时间条件，如果有具体的年份、季度等筛选条件，
        # 则不自动添加时间分组，避免将筛选条件误作为分组维度
        time_conditions = (self._cached_intent or {}).get("time_conditions", {}) or {}
        has_specific_time_filters = (
            time_conditions.get("years") or 
            time_conditions.get("quarters") or 
            time_conditions.get("months") or 
            time_conditions.get("date_range")
        )
        
        # 如果有具体的时间筛选条件，跳过自动分组
        if has_specific_time_filters:
            self._group_applied = True
            return
            
        group_info = (self._cached_intent or {}).get("group_by", []) or []
        for g in group_info:
            g_lower = str(g).lower()
            # 完全 TO_CHAR 分组
            if ("日" in g_lower) or ("天" in g_lower) or ("day" in g_lower):
                sel = self._get_select()
                gb = sel.get("group_by") or []
                gb.append({
                    "type": "Func",
                    "name": "TO_CHAR",
                    "args": [
                        {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                        {"type": "Literal", "kind": "string", "value": "'yyyy-MM-dd'"}
                    ],
                })
                sel["group_by"] = gb
            if ("年" in g_lower) or ("year" in g_lower):
                sel = self._get_select()
                gb = sel.get("group_by") or []
                gb.append({
                    "type": "Func",
                    "name": "TO_CHAR",
                    "args": [
                        {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                        {"type": "Literal", "kind": "string", "value": "'yyyy'"}
                    ],
                })
                sel["group_by"] = gb
            if ("季" in g_lower) or ("quarter" in g_lower):
                sel = self._get_select()
                gb = sel.get("group_by") or []
                gb.append({
                    "type": "Func",
                    "name": "TO_CHAR",
                    "args": [
                        {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                        {"type": "Literal", "kind": "string", "value": "'Q'"}
                    ],
                })
                sel["group_by"] = gb
            if ("月" in g_lower) or ("month" in g_lower):
                sel = self._get_select()
                gb = sel.get("group_by") or []
                gb.append({
                    "type": "Func",
                    "name": "TO_CHAR",
                    "args": [
                        {"type": "Column", "name": self.time_column_name, "alias": "", "star": False},
                        {"type": "Literal", "kind": "string", "value": "'yyyy-MM'"}
                    ],
                })
                sel["group_by"] = gb
        self._group_applied = True

@dataclass
class FieldMatch:
    """字段匹配结果"""
    table_name: str
    field_name: str
    # field_type: str
    field_comment: str
    # relevance_score: float
    # match_reason: str
    # aggregation_type: Optional[str] = None  # COUNT, SUM, AVG等
    field_category: str = "关联字段"  # 核心字段、辅助字段、关联字段、计算字段
    business_relation: str = "间接关联"  # 直接统计、间接计算、筛选条件

@dataclass
class MetricMatch:
    """指标匹配结果"""
    metric_name: str
    matched_fields: List[FieldMatch]
    # confidence: float
    suggested_aggregation: Optional[str] = None
    associative_fields: List[FieldMatch] = None  # 联想字段（1-5优先），多表语义相关
    related_tables: List[str] = None  # 相关表列表
    semantic_analysis: str = ""  # 语义分析说明

class FieldMatcher:
    """字段语义匹配器"""
    
    def __init__(self, model_name: str = "qwen2.5-coder:32b"):
        """
        初始化字段匹配器
        
        Args:
            model_name: 模型名称
        """
        self.model_name = model_name
        self.llm = ChatOllama(model=model_name, temperature=0)
        self.schema_info = get_schema_info()
        self.schema_text = format_schema_for_llm()
        self.confirmed_fields = []  # 已确认的字段
        self.remaining_fields = []  # 待确认的字段
        self.experience_lib = load_experience_library()
        self.ast_builder = AstIncrementalBuilder()

    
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
    
    def match_metrics_to_fields(self, intent_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        将意图中的指标与数据库字段进行语义匹配，并通过循环确认流程与用户交互
        
        Args:
            intent_result: 意图解析结果
            
        Returns:
            包含AST的字典，可直接用于生成SQL
        """
        metrics = intent_result.get("metrics", [])
        entity = intent_result.get("entity", "")
        query_type = intent_result.get("query_type", "")
        
        if not metrics:
            return self.ast_builder.program
        
        # 构建匹配提示词
        prompt = self._build_matching_prompt(metrics, entity, query_type)
        
        try:
            response = self._call_ollama(prompt)
            matches = self._parse_matching_response(response, metrics)
            
            # 重置确认状态
            self.confirmed_fields = []
            self.remaining_fields = []
            
            # 第一轮：处理直接相关字段（自动确认）
            print("\n===== 第一轮：直接相关字段（自动确认）=====")
            for match in matches:
                for field in match.matched_fields:
                    print(f"✅ 直接相关字段（已确认）：{field.table_name}.{field.field_name}")
                    print(f"   说明：{field.field_comment}")
                    self.confirmed_fields.append(field.field_name)
                    
                    # 首次先用意图信息seed时间/分组，再应用字段
                    try:
                        self.ast_builder.set_intent(intent_result, match.matched_fields)
                    except Exception:
                        pass
                    
                    try:
                        self.ast_builder.apply_field(field)
                    except Exception as e:
                        print(f"   警告：应用字段到AST失败：{e}")
                
                # 收集待确认的联想字段
                for field in match.associative_fields:
                    if field.field_name not in self.remaining_fields:
                        self.remaining_fields.append(field.field_name)
            
            # 显示第一轮后的SQL预览
            try:
                sql_preview = program_to_sql(self.ast_builder.program)
                print("\n当前SQL预览:")
                print(sql_preview)
                print("\n")
            except Exception as e:
                print(f"SQL预览生成失败: {e}")
            
            # 第二轮：循环确认流程
            print("\n===== 第二轮：口径确认流程 =====")
            
            # 按类别组织待确认字段，便于用户理解
            field_categories = {}
            for match in matches:
                for field in match.associative_fields:
                    category = field.field_category or "其他"
                    if category not in field_categories:
                        field_categories[category] = []
                    field_categories[category].append(field)
            
            # 循环确认流程
            while self.remaining_fields:
                print("\n请确认以下口径选项:")
                
                # 显示分类后的待确认字段
                options = []
                for category, fields in field_categories.items():
                    if not fields:  # 跳过空类别
                        continue
                    print(f"\n【{category}】类字段:")
                    for i, field in enumerate(fields, 1):
                        if field.field_name in self.remaining_fields:
                            print(f"{i}. {field.table_name}.{field.field_name} - {field.field_comment}")
                            options.append(field)
                
                if not options:  # 如果没有待确认选项，退出循环
                    break
                    
                print("\n请选择要确认的字段编号（多个用空格分隔，输入'完成'结束确认）：")
                user_input = input().strip()
                
                # 检查用户是否要结束确认
                if user_input.lower() in ["完成", "done", "exit", "quit"]:
                    break
                
                # 处理用户输入
                try:
                    selected_indices = [int(idx) - 1 for idx in user_input.split() if idx.strip()]
                    selected_fields = [options[idx] for idx in selected_indices if 0 <= idx < len(options)]
                    
                    if not selected_fields:
                        print("❌ 无效的选择，请重试")
                        continue
                    
                    # 处理每个选择的字段
                    for field in selected_fields:
                        fname_u = (field.field_name or "").upper()
                        fcomment = (field.field_comment or "").lower()
                        is_enum_dir = fname_u == "PASS_WAY" or ("上行" in fcomment and "下行" in fcomment)
                        is_status = ("状态" in fcomment) or fname_u.endswith("STATE") or fname_u.endswith("STATUS")
                        
                        # 从待确认列表中移除
                        if field.field_name in self.remaining_fields:
                            self.remaining_fields.remove(field.field_name)
                        
                        # 添加到已确认列表
                        if field.field_name not in self.confirmed_fields:
                            self.confirmed_fields.append(field.field_name)
                        
                        # 特殊字段需要额外确认选项
                        if is_enum_dir:
                            print(f"\n字段【{field.field_name}】支持选项：")
                            print("1) 上下行都要")
                            print("2) 仅上行")
                            print("3) 仅下行")
                            opt = input("请选择 1/2/3：").strip()
                            choice = "both" if opt == "1" else ("up" if opt == "2" else ("down" if opt == "3" else "both"))
                            try:
                                self.ast_builder.apply_categorical_choice(field, choice)
                                print(f"✅ 已应用选择：{choice}")
                            except Exception as e:
                                print(f"❌ 应用选择失败：{e}")
                        elif is_status:
                            print(f"\n字段【{field.field_name}】支持状态选项：")
                            print("1) 已报闸缴费")
                            print("2) 调度中")
                            print("3) 已过闸")
                            opt = input("请选择 1/2/3：").strip()
                            mapping = {"1": "已报闸缴费", "2": "调度中", "3": "已过闸"}
                            choice = mapping.get(opt, "已过闸")
                            try:
                                self.ast_builder.apply_status_choice(field, choice)
                                print(f"✅ 已应用状态：{choice}")
                            except Exception as e:
                                print(f"❌ 应用状态失败：{e}")
                        else:
                            # 普通字段直接应用
                            try:
                                self.ast_builder.apply_field(field)
                                print(f"✅ 已应用字段：{field.field_name}")
                            except Exception as e:
                                print(f"❌ 应用字段失败：{e}")
                    
                    # 显示更新后的SQL预览
                    try:
                        sql_preview = program_to_sql(self.ast_builder.program)
                        print("\n更新后的SQL预览:")
                        print(sql_preview)
                    except Exception as e:
                        print(f"SQL预览生成失败: {e}")
                    
                    # 询问是否继续确认
                    print("\n是否继续确认其他字段？(y/n)")
                    continue_confirm = input().strip().lower()
                    if continue_confirm != 'y':
                        break
                        
                except (ValueError, IndexError) as e:
                    print(f"❌ 输入处理错误：{e}，请重试")
            
            print("\n===== 口径确认完成 =====")
            print(f"已确认字段：{', '.join(self.confirmed_fields)}")
            
            # 返回构建好的AST
            return self.ast_builder.program
            
        except Exception as e:
            print(f"字段匹配失败: {e}")
            # 返回空AST
            return self.ast_builder.program
    
    def _build_matching_prompt(self, metrics: List[str], entity: str, query_type: str) -> str:
        """构建字段匹配的提示词（包含联想字段返回）"""
        return f"""
你是一个专业的数据库字段匹配专家。你的任务是：结合业务经验库和数据库schema，
对用户的查询指标进行深度语义分析，并区分：
- 用户在意图中明确提到的指标/字段：放入 matched_fields
- 用户未直接提到，但经验库/Schema语义上强相关的：放入 associative_fields
如果没有剩余的待确认字段，请直接输出：我已确认您的全部需求
业务上下文：
- 查询主体：{entity}
- 查询指标：{', '.join(metrics)}
- 查询类型：{query_type}

数据库表结构（schema）：
{self.schema_text}

业务经验库（经验规则，优先参考其中的 patterns, mapping, recommended_dimensions, related_conditions）：
{json.dumps(self.experience_lib, ensure_ascii=False, indent=2)}
如果没有剩余的待确认字段，请直接输出：我已确认您的全部需求
请进行深度语义分析，为每个指标找到所有相关的数据库字段，包括：
1. 直接相关字段：明确对应指标的字段，优先使用主键ID等作为查询主体
2. 间接相关字段：通过业务逻辑关联的字段（这个需要对所有的表进行分析，因为关联字段一般不会出现在当前列出的查询主体或查询指标中，我们需要尽量多的关联字段来降低问题的模糊程度，用于后面构建更精准的查询）

重要提示：
- 时间字段（如PASS_TIME等）应该主要用于筛选条件，而不是分组维度
- 当用户查询涉及时间范围筛选时，时间字段的business_relation应设为"筛选条件"
- 只有在用户明确要求按时间分组时，才将时间字段标记为分组相关

规则说明：
1. 用户意图里直接提到的字段 → 必须出现在 matched_fields，比如查询主体对应的列，以及查询问题中的时间筛选条件，分组条件，都是直接匹配的。
2. 经验库推荐的维度/条件（如上下行、过闸状态、货物类型） → 放到 associative_fields。
3. 区分 matched_fields 和 associative_fields 时，要在 match_reason 中明确说明来源（用户直接 vs 系统推荐）。
4. 每个指标至少要有1个 matched_field，比如查询主体对应的列，以及查询问题中的时间筛选条件，分组条件，都是直接匹配的。

确认流程规则：
1. 第一次返回时，必须返回完整 JSON 结构，包含 matched_fields 和 associative_fields。
2. 第二次及之后返回时，必须返回：
   - 已确认的字段（confirmed_fields）
   - 剩余待确认的字段（remaining_fields）
   - 不要再返回已经确认过的字段
3. 当 remaining_fields 为空时，必须输出：
   "我已确认您的全部需求"
   并且不能再返回任何 JSON。
4. 一旦输出上述结束语，表示匹配确认流程完成，必须跳出循环。
结束条件：
- 如果没有剩余的待确认字段，请直接输出：我已确认您的全部需求
- 输出这句话后，禁止再输出任何JSON或解释
- 一旦输出这句话，流程立即结束

请根据以上信息返回 JSON，格式如下：
{{
  "matches": [
    {{
      "metric_name": "指标名称",
      "matched_fields": [
        {{
          "table_name": "表名",
          "field_name": "字段名",
          "field_type": "字段类型",
          "field_comment": "字段注释",
          "relevance_score": 0.95,
          "match_reason": "为什么这是用户显式提到的核心字段",
          "aggregation_type": "COUNT",
          "field_category": "核心字段",
          "business_relation": "直接统计"
        }}
      ],
      "confidence": 0.9,
      "suggested_aggregation": "COUNT",
      "associative_fields": [
        {{
          "table_name": "表名",
          "field_name": "字段名",
          "field_type": "字段类型",
          "field_comment": "字段注释",
          "relevance_score": 0.75,
          "match_reason": "为什么是潜在有用的附加字段（用户未提到，但经验库推荐考虑）",
          "aggregation_type": "SUM",
          "field_category": "联想字段",
          "business_relation": "筛选条件/间接计算"
        }}
      ],
      "related_tables": ["相关表1", "相关表2"],
      "semantic_analysis": "语义分析说明：说明 matched_fields 来自用户意图，associative_fields 来自经验库/Schema补充。"
    }}
  ]
}}

"""
    
    def _parse_matching_response(self, response: str, original_metrics: List[str]) -> List[MetricMatch]:
        """解析大模型返回的匹配结果"""
        try:
            # 尝试解析JSON响应
            result = json.loads(response.strip())
            matches = []
            
            for match_data in result.get("matches", []):
                metric_name = match_data.get("metric_name", "")
                matched_fields = []
                assoc_fields = []
                
                for field_data in match_data.get("matched_fields", []):
                    field_match = FieldMatch(
                        table_name=field_data.get("table_name", ""),
                        field_name=field_data.get("field_name", ""),
                        # field_type=field_data.get("field_type", ""),
                        field_comment=field_data.get("field_comment", ""),
                        # relevance_score=field_data.get("relevance_score", 0.0),
                        # match_reason=field_data.get("match_reason", ""),
                        # aggregation_type=field_data.get("aggregation_type")
                    )
                    # 添加扩展字段信息
                    field_match.field_category = field_data.get("field_category", "问题主体字段")
                    field_match.business_relation = field_data.get("business_relation", "间接关联")
                    # 调试输出：查看字段的business_relation
                    # print(f"DEBUG: 字段 {field_match.field_name} 的 business_relation: {field_match.business_relation}")
                    matched_fields.append(field_match)
                
                # 解析联想字段
                for field_data in match_data.get("associative_fields", []) or []:
                    af = FieldMatch(
                        table_name=field_data.get("table_name", ""),
                        field_name=field_data.get("field_name", ""),
                        # field_type=field_data.get("field_type", ""),
                        field_comment=field_data.get("field_comment", ""),
                        # relevance_score=field_data.get("relevance_score", 0.0),
                        # match_reason=field_data.get("match_reason", ""),
                        # aggregation_type=field_data.get("aggregation_type")
                    )
                    af.field_category = field_data.get("field_category", "联想字段")
                    af.business_relation = field_data.get("business_relation", "间接关联")
                    # 调试输出：查看联想字段的business_relation
                    # print(f"DEBUG: 联想字段 {af.field_name} 的 business_relation: {af.business_relation}")
                    assoc_fields.append(af)

                metric_match = MetricMatch(
                    metric_name=metric_name,
                    matched_fields=matched_fields,
                    # confidence=match_data.get("confidence", 0.0),
                    suggested_aggregation=match_data.get("suggested_aggregation"),
                    associative_fields=assoc_fields,
                    related_tables=match_data.get("related_tables", []),
                    semantic_analysis=match_data.get("semantic_analysis", "")
                )
                matches.append(metric_match)
            
            return matches
            
        except json.JSONDecodeError:
            # 如果JSON解析失败，尝试提取JSON部分
            try:
                start = response.find('{')
                end = response.rfind('}') + 1
                if start != -1 and end > start:
                    json_str = response[start:end]
                    result = json.loads(json_str)
                    return self._parse_matching_response(json_str, original_metrics)
            except:
                pass
            
            # 如果都失败了，返回空结果
            return []
    
    def build_prompt_with_confirmation(self, confirmed_fields: List[FieldMatch], remaining_fields: List[FieldMatch]) -> str:
        """用户确认字段加入到confirmed_fields中，剩余字段加入到remaining_fields中，重新构建提示词"""
        return f"""
用户确认的字段：{confirmed_fields}
用户剩余的字段：{remaining_fields}
"""


    def _fallback_matching(self, metrics: List[str]) -> List[MetricMatch]:
        """备用匹配策略，当大模型调用失败时使用"""
        matches = []
        
        for metric in metrics:
            # 简单的关键词匹配
            matched_fields = []
            
            # 遍历所有表的所有字段
            for table in self.schema_info["tables"]:
                for field in table["fields"]:
                    # 简单的关键词匹配逻辑
                    if self._simple_keyword_match(metric, field):
                        field_match = FieldMatch(
                            table_name=table["name"],
                            field_name=field["name"],
                            field_type=field["type"],
                            field_comment=field["comment"],
                            relevance_score=0.5,  # 默认分数
                            match_reason="关键词匹配",
                            aggregation_type="COUNT"
                        )
                        matched_fields.append(field_match)
            
            if matched_fields:
                metric_match = MetricMatch(
                    metric_name=metric,
                    matched_fields=matched_fields,
                    confidence=0.3,  # 较低的置信度
                    suggested_aggregation="COUNT"
                )
                matches.append(metric_match)
        
        return matches
    
    def _simple_keyword_match(self, metric: str, field: Dict[str, str]) -> bool:
        """简单的关键词匹配"""
        metric_lower = metric.lower()
        field_name_lower = field["name"].lower()
        field_comment_lower = field["comment"].lower()
        
        # 定义一些关键词映射
        keyword_mappings = {
            "过闸艘次": ["ship", "num", "count"],
            "货物吨位": ["tonnage", "cargo", "weight"],
            "船舶数量": ["ship", "num", "count"],
            "调度": ["dz", "job", "schedule"],
            "时间": ["time", "date", "pass"],
            "状态": ["state", "status", "curr"]
        }
        
        for keyword, synonyms in keyword_mappings.items():
            if keyword in metric_lower:
                for synonym in synonyms:
                    if synonym in field_name_lower or synonym in field_comment_lower:
                        return True
        
        return False
    
    def format_matching_results(self, matches: List[MetricMatch]) -> str:
        """格式化匹配结果为可读的摘要"""
        if not matches:
            return "❌ 未找到匹配的字段"
        
        summary = "🎯 深度语义字段匹配结果：\n\n"
        
        for i, match in enumerate(matches, 1):
            summary += f"📊 指标 {i}：{match.metric_name}\n"
            summary += f"   置信度：{match.confidence:.2f}\n"
            summary += f"   建议聚合：{match.suggested_aggregation or '无'}\n"
            
            if match.semantic_analysis:
                summary += f"   语义分析：{match.semantic_analysis}\n"
            
            if match.related_tables:
                summary += f"   相关表：{', '.join(match.related_tables)}\n"
            
            summary += "   匹配字段：\n"
            
            # 按分类显示字段
            core_fields = [f for f in match.matched_fields if f.field_category == "核心字段"]
            aux_fields = [f for f in match.matched_fields if f.field_category == "辅助字段"]
            related_fields = [f for f in match.matched_fields if f.field_category == "关联字段"]
            calc_fields = [f for f in match.matched_fields if f.field_category == "计算字段"]
            
            if core_fields:
                summary += "     🔥 核心字段：\n"
                for j, field in enumerate(core_fields, 1):
                    summary += f"       {j}. {field.table_name}.{field.field_name}\n"
                    summary += f"           类型：{field.field_type}\n"
                    summary += f"           说明：{field.field_comment}\n"
                    summary += f"           相关性：{field.relevance_score:.2f}\n"
                    summary += f"           业务关系：{field.business_relation}\n"
                    summary += f"           原因：{field.match_reason}\n"
                    if field.aggregation_type:
                        summary += f"           聚合：{field.aggregation_type}\n"
                    summary += "\n"
            
            if aux_fields:
                summary += "     🔧 辅助字段：\n"
                for j, field in enumerate(aux_fields, 1):
                    summary += f"       {j}. {field.table_name}.{field.field_name}\n"
                    summary += f"           类型：{field.field_type}\n"
                    summary += f"           说明：{field.field_comment}\n"
                    summary += f"           相关性：{field.relevance_score:.2f}\n"
                    summary += f"           业务关系：{field.business_relation}\n"
                    summary += f"           原因：{field.match_reason}\n"
                    if field.aggregation_type:
                        summary += f"           聚合：{field.aggregation_type}\n"
                    summary += "\n"
            
            if calc_fields:
                summary += "     🧮 计算字段：\n"
                for j, field in enumerate(calc_fields, 1):
                    summary += f"       {j}. {field.table_name}.{field.field_name}\n"
                    summary += f"           类型：{field.field_type}\n"
                    summary += f"           说明：{field.field_comment}\n"
                    summary += f"           相关性：{field.relevance_score:.2f}\n"
                    summary += f"           业务关系：{field.business_relation}\n"
                    summary += f"           原因：{field.match_reason}\n"
                    if field.aggregation_type:
                        summary += f"           聚合：{field.aggregation_type}\n"
                    summary += "\n"
            
            if related_fields:
                summary += "     🔗 关联字段：\n"
                for j, field in enumerate(related_fields, 1):
                    summary += f"       {j}. {field.table_name}.{field.field_name}\n"
                    summary += f"           类型：{field.field_type}\n"
                    summary += f"           说明：{field.field_comment}\n"
                    summary += f"           相关性：{field.relevance_score:.2f}\n"
                    summary += f"           业务关系：{field.business_relation}\n"
                    summary += f"           原因：{field.match_reason}\n"
                    if field.aggregation_type:
                        summary += f"           聚合：{field.aggregation_type}\n"
                    summary += "\n"
            
            summary += "-" * 60 + "\n\n"
        
        return summary.strip()
    
    def get_high_confidence_matches(self, matches: List[MetricMatch], threshold: float = 0.7) -> List[MetricMatch]:
        """获取高置信度的匹配结果"""
        return [match for match in matches if match.confidence >= threshold]
    
    def get_best_match_per_metric(self, matches: List[MetricMatch]) -> List[MetricMatch]:
        """为每个指标获取最佳匹配"""
        best_matches = []
        
        for match in matches:
            if match.matched_fields:
                # 按相关性分数排序，取最高分
                best_field = max(match.matched_fields, key=lambda x: x.relevance_score)
                best_match = MetricMatch(
                    metric_name=match.metric_name,
                    matched_fields=[best_field],
                    confidence=match.confidence,
                    suggested_aggregation=match.suggested_aggregation
                )
                best_matches.append(best_match)
        
        return best_matches

def main():
    """测试字段匹配功能"""
    from intent_parser import IntentParser
    
    # 创建意图解析器和字段匹配器
    intent_parser = IntentParser()
    field_matcher = FieldMatcher()
    
    # 测试问题
    test_question = "请对比2023和2024年Q3长洲船闸的过闸艘次"
    
    print("="*80)
    print("🔍 字段语义匹配测试")
    print("="*80)
    print(f"测试问题：{test_question}")
    print("="*80)
    
    # 解析意图
    intent_result = intent_parser.parse_intent(test_question)
    print("📋 意图解析结果：")
    print(intent_parser.format_intent_summary(intent_result))
    print("\n" + "="*80)
    
    # 字段匹配
    matches = field_matcher.match_metrics_to_fields(intent_result)
    print(matches)

if __name__ == "__main__":
    main()

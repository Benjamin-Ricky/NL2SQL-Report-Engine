#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ast_templates.py —— 通用 AST 模板（无数据库字段硬编码）

提供一组与业务无关的通用AST模板片段，供中间推理过程填充。
注意：仅包含占位符，不出现任何真实库表字段名。
"""

from typing import Dict, Any, List


def make_count_template() -> Dict[str, Any]:
    """计数型查询的通用模板。

    占位符说明：
    - ${TARGET_COLUMN}: 统计对象列（如唯一标识）
    - ${SOURCE_TABLE}: 来源表
    - ${PREDICATES}: 由若干 AND 连接的条件表达式列表，稍后替换
    """
    return {
        "type": "Select",
        "distinct": False,
        "projections": [
            {
                "type": "Func",
                "name": "COUNT",
                "args": [
                    {"type": "Column", "name": "${TARGET_COLUMN}"}
                ],
                "alias": "count_value"
            }
        ],
        "from": {
            "relations": [
                {"type": "Table", "name": "${SOURCE_TABLE}"}
            ]
        },
        "where": None,
        "group_by": None,
        "having": None,
        "order_by": None,
        "limit": None
    }


def attach_and_predicates(select_ast: Dict[str, Any], predicate_exprs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """把一组二元条件用 AND 连接后挂到 where。
    传入的 predicate_exprs 均为 {type:"Binary", op:"EQ"/..., left:Expr, right:Expr}
    """
    if not predicate_exprs:
        return select_ast
    if len(predicate_exprs) == 1:
        select_ast["where"] = predicate_exprs[0]
        return select_ast

    cur = {
        "type": "Binary",
        "op": "AND",
        "left": predicate_exprs[0],
        "right": predicate_exprs[1]
    }
    for i in range(2, len(predicate_exprs)):
        cur = {
            "type": "Binary",
            "op": "AND",
            "left": cur,
            "right": predicate_exprs[i]
        }
    select_ast["where"] = cur
    return select_ast


def make_eq_predicate(column_name: str, literal_value: Any, kind: str = "string") -> Dict[str, Any]:
    """构造简单 EQ 条件。"""
    return {
        "type": "Binary",
        "op": "EQ",
        "left": {"type": "Column", "name": column_name},
        "right": {"type": "Literal", "kind": kind, "value": literal_value}
    }


def wrap_program(select_ast: Dict[str, Any], dialect: str = "oracle") -> Dict[str, Any]:
    """包装为 Program AST。"""
    return {
        "type": "Program",
        "dialect": dialect,
        "statements": [select_ast],
        "meta": {"normalized_sql": "", "source_hash": "", "errors": [], "changes": []}
    }



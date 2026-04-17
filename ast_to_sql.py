#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ast_to_sql.py —— Unified SQL AST -> SQL 渲染器

支持 parse_sql_to_ast.py 生成的统一 AST 结构，尽量完整覆盖：
- Program / Select / CTE / Insert / CreateTable / AlterTable / CommentOn / Raw
- Expr: Column, Literal, Func, Binary, Unary, Case, Cast, Between, In, Like,
        Exists, Subquery, Array, Struct, Raw
- From: Table, Join, SubqueryRef

注意：
- 渲染为通用 ANSI 风格 SQL，不做方言特定格式化
- 对无法识别的节点回退 Raw.repr
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


# ----------------------------
# Helpers
# ----------------------------
def _quote_ident(name: str) -> str:
    # 简单实现：不强制引用；如需强制可使用 "name"
    return name


def _render_literal(node: Dict[str, Any]) -> str:
    kind = node.get("kind")
    value = node.get("value")
    if kind == "string":
        return f'{str(value)}'
    if kind in {"int", "float", "decimal"}:
        return str(value)
    if kind == "bool":
        return "TRUE" if value else "FALSE"
    if kind == "null":
        return "NULL"
    # 日期/时间/interval等，直接回退原始文本
    return str(value)


def _render_column(node: Dict[str, Any]) -> str:
    name = node.get("name", "")
    if node.get("star"):
        return f"{name}*" if name else "*"
    return name or ""


def _render_func(node: Dict[str, Any]) -> str:
    name = node.get("name", "")
    args = node.get("args", []) or []
    # Special rendering for EXTRACT to "EXTRACT(part FROM expr)"
    if name.upper() == "EXTRACT" and len(args) == 2:
        part = _render_expr(args[0])
        expr = _render_expr(args[1])
        return f"EXTRACT({part} FROM {expr})"
    # Render TO_CHAR with single quotes preserved in pattern
    if name.upper() == "TO_CHAR" and len(args) == 2:
        expr = _render_expr(args[0])
        pattern = _render_expr(args[1])
        return f"TO_CHAR({expr}, {pattern})"
    args_sql = ", ".join(_render_expr(a) for a in args)
    return f"{name}({args_sql})"


def _render_unary(node: Dict[str, Any]) -> str:
    op = node.get("op", "")
    operand = _render_expr(node.get("operand"))
    return f"{op} {operand}".strip()


def _render_binary(node: Dict[str, Any]) -> str:
    # op 多为类名大写，做映射
    op_map = {
        "EQ": "=", "NEQ": "<>", "GT": ">", "GTE": ">=", "LT": "<", "LTE": "<=",
        "AND": "AND", "OR": "OR", "PLUS": "+", "MINUS": "-", "MUL": "*", "DIV": "/",
    }
    op = op_map.get(node.get("op", "").upper(), node.get("op", ""))
    left = _render_expr(node.get("left"))
    right = _render_expr(node.get("right"))
    return f"({left} {op} {right})"


def _render_case(node: Dict[str, Any]) -> str:
    base = node.get("base")
    whens = node.get("whens", [])
    else_ = node.get("else")
    parts = ["CASE"]
    if base:
        parts.append(_render_expr(base))
    for w in whens:
        parts.append("WHEN " + _render_expr(w.get("when")) + " THEN " + _render_expr(w.get("then")))
    if else_:
        parts.append("ELSE " + _render_expr(else_))
    parts.append("END")
    return " ".join(parts)


def _render_cast(node: Dict[str, Any]) -> str:
    expr = _render_expr(node.get("expr"))
    to = node.get("to") or ""
    return f"CAST({expr} AS {to})"


def _render_between(node: Dict[str, Any]) -> str:
    expr = _render_expr(node.get("expr"))
    low = _render_expr(node.get("low"))
    high = _render_expr(node.get("high"))
    not_ = "NOT " if node.get("negated") else ""
    return f"({expr} {not_}BETWEEN {low} AND {high})"


def _render_in(node: Dict[str, Any]) -> str:
    expr = _render_expr(node.get("expr"))
    not_ = "NOT " if node.get("negated") else ""
    set_ = node.get("set")
    if isinstance(set_, dict) and set_.get("type") == "Subquery":
        return f"({expr} {not_}IN ({_render_select(set_.get('query'))}))"
    elems = ", ".join(_render_expr(e) for e in (set_ or []))
    return f"({expr} {not_}IN ({elems}))"


def _render_like(node: Dict[str, Any]) -> str:
    expr = _render_expr(node.get("expr"))
    pat = _render_expr(node.get("pattern"))
    not_ = "NOT " if node.get("negated") else ""
    return f"({expr} {not_}LIKE {pat})"


def _render_exists(node: Dict[str, Any]) -> str:
    not_ = "NOT " if node.get("negated") else ""
    sub = node.get("subquery")
    return f"{not_}EXISTS ({_render_select(sub.get('query'))})"


def _render_array(node: Dict[str, Any]) -> str:
    elems = ", ".join(_render_expr(e) for e in node.get("elements", []))
    return f"[{elems}]"


def _render_struct(node: Dict[str, Any]) -> str:
    fields = node.get("fields", [])
    parts = []
    for f in fields:
        parts.append(f"{_quote_ident(f.get('name'))}: {_render_expr(f.get('value'))}")
    return f"STRUCT<{' ,'.join(parts)}>"


def _render_expr(node: Optional[Dict[str, Any]]) -> str:
    if node is None:
        return ""
    t = node.get("type")
    if t == "Column":
        return _render_column(node)
    if t == "Literal":
        return _render_literal(node)
    if t == "Func":
        return _render_func(node)
    if t == "Unary":
        return _render_unary(node)
    if t == "Binary":
        return _render_binary(node)
    if t == "Case":
        return _render_case(node)
    if t == "Cast":
        return _render_cast(node)
    if t == "Between":
        return _render_between(node)
    if t == "In":
        return _render_in(node)
    if t == "Like":
        return _render_like(node)
    if t == "Exists":
        return _render_exists(node)
    if t == "Subquery":
        return f"({_render_select(node.get('query'))})"
    if t == "Array":
        return _render_array(node)
    if t == "Struct":
        return _render_struct(node)
    if t == "Raw":
        return node.get("repr", "")
    return ""


def _render_order_item(item: Dict[str, Any]) -> str:
    expr = _render_expr(item.get("expr"))
    direction = item.get("direction") or "ASC"
    nulls = item.get("nulls")
    sql = f"{expr} {direction}"
    if nulls:
        sql += f" NULLS {nulls}"
    return sql


def _render_limit(node: Dict[str, Any]) -> str:
    count = _render_expr(node.get("count")) if node.get("count") else ""
    offset = _render_expr(node.get("offset")) if node.get("offset") else ""
    if count and offset:
        return f"OFFSET {offset} ROWS FETCH FIRST {count} ROWS ONLY"
    if count:
        return f"FETCH FIRST {count} ROWS ONLY"
    return ""


def _render_from_relation(rel: Dict[str, Any]) -> str:
    t = rel.get("type")
    if t == "Table":
        name = rel.get("name", "")
        alias = rel.get("alias")
        return f"{name} {alias}".strip()
    if t == "SubqueryRef":
        alias = rel.get("alias")
        sub = _render_select(rel.get("subquery"))
        return f"({sub}) {alias}" if alias else f"({sub})"
    if t in {"InnerJoin", "LeftJoin", "RightJoin", "FullJoin", "CrossJoin", "SemiJoin", "AntiJoin", "NaturalJoin"}:
        # 递归展开成 "left <JOIN> right ON ..."，这里简化为线性 FROM 片段
        left = _render_from_relation(rel.get("left", {}))
        right = _render_from_relation(rel.get("right", {}))
        kind_map = {
            "InnerJoin": "INNER JOIN", "LeftJoin": "LEFT JOIN", "RightJoin": "RIGHT JOIN",
            "FullJoin": "FULL JOIN", "CrossJoin": "CROSS JOIN", "SemiJoin": "SEMI JOIN",
            "AntiJoin": "ANTI JOIN", "NaturalJoin": "NATURAL JOIN",
        }
        kind = kind_map.get(t, "JOIN")
        on_expr = _render_expr(rel.get("on")) if rel.get("on") else ""
        on_sql = f" ON {on_expr}" if on_expr else ""
        return f"{left} {kind} {right}{on_sql}"
    if t == "Raw":
        return rel.get("repr", "")
    return ""


def _render_from(from_obj: Optional[Dict[str, Any]]) -> str:
    if not from_obj:
        return ""
    rels = from_obj.get("relations", []) or []
    if not rels:
        return ""
    # 用逗号连接（对于 JOIN，我们在 _render_from_relation 中会带上 JOIN 关键字）
    parts: List[str] = []
    for r in rels:
        parts.append(_render_from_relation(r))
    return ", ".join(p for p in parts if p)


def _render_select(sel: Dict[str, Any]) -> str:
    if not sel or sel.get("type") != "Select":
        if sel and sel.get("type") == "Raw":
            return sel.get("repr", "")
        return ""

    parts: List[str] = []
    parts.append("SELECT")
    if sel.get("distinct"):
        parts.append("DISTINCT")

    # projections
    projs = sel.get("projections", []) or []
    if projs:
        parts.append(", ".join(_render_expr(p) if p.get("type") != "Func" or not p.get("alias")
                                 else f"{_render_expr(p)} AS {p.get('alias')}"
                                 for p in projs))
    else:
        parts.append("*")

    # FROM
    from_sql = _render_from(sel.get("from"))
    if from_sql:
        parts.append("FROM " + from_sql)

    # WHERE
    if sel.get("where"):
        parts.append("WHERE " + _render_expr(sel.get("where")))

    # GROUP BY
    group_by = sel.get("group_by") or []
    if group_by:
        parts.append("GROUP BY " + ", ".join(_render_expr(g) for g in group_by))

    # HAVING
    if sel.get("having"):
        parts.append("HAVING " + _render_expr(sel.get("having")))

    # ORDER BY
    order_by = sel.get("order_by") or []
    if order_by:
        parts.append("ORDER BY " + ", ".join(_render_order_item(o) for o in order_by))

    # LIMIT/OFFSET
    if sel.get("limit"):
        lim = _render_limit(sel.get("limit"))
        if lim:
            parts.append(lim)

    # QUALIFY/WINDOW 等可按需扩展

    return " ".join(parts)


def _render_insert(stmt: Dict[str, Any]) -> str:
    table = stmt.get("table", {})
    table_sql = table.get("name", "")
    cols = stmt.get("columns") or []
    cols_sql = f"({', '.join(cols)})" if cols else ""
    src = stmt.get("source")
    if src and src.get("type") == "Select":
        return f"INSERT INTO {table_sql} {cols_sql} {_render_select(src)}"
    return f"INSERT INTO {table_sql} {cols_sql}"


def _render_create_table(stmt: Dict[str, Any]) -> str:
    table = stmt.get("table", {})
    name = table.get("name", "")
    cols = stmt.get("columns") or []
    col_defs = []
    for c in cols:
        line = f"{c.get('name')} {c.get('data_type')}"
        if c.get("nullable") is False:
            line += " NOT NULL"
        if c.get("default"):
            line += f" DEFAULT {_render_expr(c.get('default'))}"
        col_defs.append(line)
    cols_block = f"({', '.join(col_defs)})" if col_defs else ""
    return f"CREATE TABLE {name} {cols_block}"


def _render_alter_table(stmt: Dict[str, Any]) -> str:
    table = stmt.get("table", {}).get("name", "")
    actions = stmt.get("actions") or []
    parts: List[str] = [f"ALTER TABLE {table}"]
    action_sql = []
    for a in actions:
        t = a.get("type")
        if t == "AddColumn":
            c = a.get("column", {})
            action_sql.append(f"ADD COLUMN {c.get('name')} {c.get('data_type')}")
        elif t == "DropColumn":
            action_sql.append(f"DROP COLUMN {a.get('name')}")
        elif t == "ModifyColumn":
            c = a.get("column", {})
            action_sql.append(f"MODIFY COLUMN {c.get('name')} {c.get('data_type')}")
        else:
            action_sql.append(a.get("repr", ""))
    parts.append(", ".join(action_sql))
    return " ".join(parts)


def _render_comment_on(stmt: Dict[str, Any]) -> str:
    target = stmt.get("target")
    name = stmt.get("name")
    comment = stmt.get("comment", "")
    return f"COMMENT ON {target.upper()} {name} IS '{comment}'"


def _render_statement(stmt: Dict[str, Any]) -> str:
    t = stmt.get("type")
    if t == "Select":
        return _render_select(stmt)
    if t == "Insert":
        return _render_insert(stmt)
    if t == "CreateTable":
        return _render_create_table(stmt)
    if t == "AlterTable":
        return _render_alter_table(stmt)
    if t == "CommentOn":
        return _render_comment_on(stmt)
    if t == "CTE":
        # WITH name AS (select ...) , ... SELECT ...
        withs = stmt.get("with", [])
        with_sql = []
        for w in withs:
            name = w.get("name")
            q = _render_select(w.get("query"))
            cols = w.get("columns") or []
            cols_sql = f"({', '.join(cols)})" if cols else ""
            with_sql.append(f"{name}{cols_sql} AS ({q})")
        body = _render_statement(stmt.get("body", {}))
        return f"WITH {', '.join(with_sql)} {body}"
    if t == "Raw":
        return stmt.get("repr", "")
    return ""


def program_to_sql(program: Dict[str, Any]) -> str:
    statements = program.get("statements", []) or []
    sql_list = []
    for st in statements:
        s = _render_statement(st)
        if s:
            sql_list.append(s.rstrip(" ;"))
    return ";\n".join(sql_list) + (";" if sql_list else "")


# ----------------------------
# CLI
# ----------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ast_input", dest="ast_infile", required=True, help="input unified AST json")
    ap.add_argument("--sql_output", dest="sql_outfile", required=False, help="output SQL file")
    args = ap.parse_args()

    program = json.loads(Path(args.ast_infile).read_text(encoding="utf-8"))
    sql = program_to_sql(program)
    if args.sql_outfile:
        Path(args.sql_outfile).write_text(sql, encoding="utf-8")
        print(f"[OK] Wrote SQL -> {args.sql_outfile}")
    else:
        print(sql)


if __name__ == "__main__":
    main()



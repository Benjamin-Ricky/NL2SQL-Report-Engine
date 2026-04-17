#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
parse_sql_to_ast.py —— 将 SQL 解析为“统一 AST JSON”

本版按你的“方案 B”要求，把原本建议手工修补的几处改写（HOUR/DATEADD/LIMIT 与
“--前天”区块中损坏的 JOIN 条件）固化为**解析前的预处理补丁**，从而无需手动改 SQL。

要点：
  - 混方言安全归一：HOUR() / DATEADD() / LIMIT → Oracle 可解析写法
  - 针对你那份 SQL，在“--前天”子查询段的损坏 dateadd(year, …) 位置做**强力修复**
  - 方言别名解析：dm/dameng/dm8/ansi → oracle
  - COMMENT ON 用正则兜底
  - LLM 修复钩子保留（默认不启用）

依赖：
  pip install sqlglot pyyaml orjson

示例：
  python parse_sql_to_ast.py \
    -i "./长洲过闸统计.sql" \
    -o "./长洲过闸统计.ast.json" \
    --dialect dm \
    --target_dialect dm \
    --config "./dialect_map.yaml"
"""

import argparse
import hashlib
import re
from pathlib import Path

import orjson
import yaml
import sqlglot
from sqlglot import parse_one, exp

# ----------------------------
# 方言解析：把 dm/ansi 映射到 sqlglot 可识别的方言
# ----------------------------
SUPPORTED = {
    "oracle","mysql","postgres","trino","presto","spark","hive","duckdb",
    "sqlite","snowflake","databricks","bigquery","clickhouse","starrocks","teradata"
}

def resolve_dialect(name: str, config: dict) -> str:
    n = (name or "").lower()
    if n in SUPPORTED:
        return n
    try:
        read_as = (config or {}).get("dialects", {}).get(n, {}).get("read_as")
        if read_as and read_as.lower() in SUPPORTED:
            return read_as.lower()
    except Exception:
        pass
    if n in {"dm", "dameng", "dm8", "ansi"}:
        return "oracle"
    return "oracle"

# ----------------------------
# LLM 修复钩子（占位实现）
# ----------------------------
def llm_normalize(sql_text: str, dialect_hint: str = None, config: dict = None) -> dict:
    # 如需启用大模型纠错，把这里替换成你的调用逻辑即可
    return {"normalized_sql": sql_text, "changes": []}

# ----------------------------
# COMMENT ON 兜底
# ----------------------------
COMMENT_COL_RE = re.compile(
    r"^\s*comment\s+on\s+column\s+([A-Z0-9_\.]+)\s+is\s+'([^']*)'\s*;?\s*$",
    re.IGNORECASE
)
COMMENT_TBL_RE = re.compile(
    r"^\s*comment\s+on\s+table\s+([A-Z0-9_\.]+)\s+is\s+'([^']*)'\s*;?\s*$",
    re.IGNORECASE
)

def try_parse_comment_stmt(sql: str):
    m = COMMENT_COL_RE.match(sql)
    if m:
        return {"type":"CommentOn","target":"Column","name":m.group(1),"comment":m.group(2)}
    m = COMMENT_TBL_RE.match(sql)
    if m:
        return {"type":"CommentOn","target":"Table","name":m.group(1),"comment":m.group(2)}
    return None

# ----------------------------
# 方案 B：解析前的“手工修补”预处理
# ----------------------------
def normalize_sql_with_config(sql_text: str, src_dialect: str, target_dialect: str, config: dict) -> str:
    """
    1) 把混方言片段改写为 Oracle 能解析的等价表达：
       - HOUR(ts)               → EXTRACT(HOUR FROM ts)
       - DATEADD(unit,n,expr)   → (expr + INTERVAL 'n' UNIT)
       - LIMIT k                → FETCH FIRST k ROWS ONLY
    2) 对“--前天”子查询段中损坏的 dateadd(year, …) 进行**强力修复**：
       - 任何形如 dateadd(year, <被污染任意内容>, to_timestamp(b.tj_date,'yyyy-MM-dd'))
         （可跨多行）一律替换为： (to_timestamp(b.tj_date,'yyyy-MM-dd') + INTERVAL '1' YEAR)
       - 若其前面恰好是 on to_timestamp(a.tj_date,'yyyy-MM-dd') = dateadd(...)，
         则整体替换为等价的 ON 条件。
    """
    text = sql_text

    # a) 清理分隔线/注释线（可选）
    text = re.sub(r"^[\-\s]{10,}$", "", text, flags=re.MULTILINE)

    # b) HOUR(ts) → EXTRACT(HOUR FROM ts)
    text = re.sub(r"\bHOUR\s*\(", "EXTRACT(HOUR FROM ", text, flags=re.IGNORECASE)

    # c) DATEADD(unit, n, expr) → (expr + INTERVAL 'n' UNIT)
    def _dateadd(m):
        unit = m.group(1).strip().upper()
        n    = m.group(2).strip()
        expr = m.group(3).strip()
        unit_map = {
            "DAY":"DAY","DD":"DAY","D":"DAY",
            "HOUR":"HOUR","HH":"HOUR",
            "YEAR":"YEAR","YYYY":"YEAR","YY":"YEAR",
            "MONTH":"MONTH","MM":"MONTH"
        }
        u = unit_map.get(unit, unit)
        return f"({expr} + INTERVAL '{n}' {u})"
    text = re.sub(
        r"\bDATEADD\s*\(\s*([A-Za-z]+)\s*,\s*([+-]?\d+)\s*,\s*(.+?)\)",
        _dateadd, text, flags=re.IGNORECASE
    )

    # d) LIMIT k → FETCH FIRST k ROWS ONLY
    text = re.sub(r"\bLIMIT\s+(\d+)\b", r"FETCH FIRST \1 ROWS ONLY", text, flags=re.IGNORECASE)

    # e) **强力修复**：把被污染的 dateadd(year, …, to_timestamp(b.tj_date,...)) 直接纠正
    #    允许中间被插入任意脏文本（含换行），只要前后两端匹配就替换。
    text = re.sub(
        r"dateadd\s*\(\s*year\s*,.*?,\s*to_timestamp\s*\(\s*b\.tj_date\s*,\s*'yyyy-MM-dd'\s*\)\s*\)",
        r"(to_timestamp(b.tj_date, 'yyyy-MM-dd') + INTERVAL '1' YEAR)",
        text,
        flags=re.IGNORECASE | re.DOTALL
    )

    # f) 若出现完整的 ON = dateadd(year, …) 模式，则整体替换为 ON = (b + 1 year)
    text = re.sub(
        r"on\s+to_timestamp\(\s*a\.tj_date\s*,\s*'yyyy-MM-dd'\s*\)\s*=\s*dateadd\s*\(\s*year\s*,.*?,\s*to_timestamp\s*\(\s*b\.tj_date\s*,\s*'yyyy-MM-dd'\s*\)\s*\)",
        r"on to_timestamp(a.tj_date, 'yyyy-MM-dd') = (to_timestamp(b.tj_date, 'yyyy-MM-dd') + INTERVAL '1' YEAR)",
        text,
        flags=re.IGNORECASE | re.DOTALL
    )

    # g) 交给 sqlglot 做一次规范化（read/write 方言都用解析可识别的名）
    read_d  = resolve_dialect(src_dialect, config)
    write_d = resolve_dialect(target_dialect, config)
    try:
        normalized = sqlglot.transpile(text, read=read_d, write=write_d)
        if isinstance(normalized, list):
            return ";\n".join(normalized)
        return normalized
    except Exception:
        # 如果转译失败，返回文本本身，后续 parse_one 仍会尝试
        return text

# ----------------------------
# AST 映射（精简但实用；可按需继续充实）
# ----------------------------
def expr_to_unified(node: exp.Expression) -> dict:
    if node is None:
        return None
    if isinstance(node, exp.Column):
        name = ".".join(part.name for part in node.parts)
        return {"type":"Column","name":name,"alias":node.alias_or_name,"star":node.is_star}
    if isinstance(node, exp.Literal):
        kind = "string" if node.is_string else "int" if node.is_int else "float" if node.is_number else "unknown"
        return {"type":"Literal","kind":kind,"value":node.this}
    if isinstance(node, exp.Func):
        return {"type":"Func","name":node.sql_name().upper(),
                "args":[expr_to_unified(a) for a in node.expressions],
                "alias": node.alias}
    if isinstance(node, exp.Binary):
        return {"type":"Binary","op":node.__class__.__name__.upper(),
                "left":expr_to_unified(node.left),"right":expr_to_unified(node.right),
                "alias":node.alias}
    if isinstance(node, exp.Unary):
        return {"type":"Unary","op":node.__class__.__name__.upper(),
                "operand":expr_to_unified(node.this),"alias":node.alias}
    if isinstance(node, exp.Case):
        whens = []
        for w in node.args.get("ifs", []) or []:
            whens.append({"when": expr_to_unified(w.args.get("this")),
                          "then": expr_to_unified(w.args.get("true"))})
        return {"type":"Case","base":expr_to_unified(node.args.get("this")),
                "whens":whens,"else":expr_to_unified(node.args.get("default")),
                "alias":node.alias}
    if isinstance(node, exp.Cast):
        return {"type":"Cast","expr":expr_to_unified(node.this),
                "to": node.args.get("to").sql() if node.args.get("to") else None,
                "alias": node.alias}
    if isinstance(node, exp.Subquery):
        return {"type":"Subquery","query": select_to_unified(node.this)}
    return {"type":"Raw","repr": node.sql(dialect="oracle")}

def table_to_unified(tbl: exp.Expression) -> dict:
    if isinstance(tbl, exp.Table):
        return {"type":"Table","name":tbl.sql(dialect="oracle"),"alias":tbl.alias}
    if isinstance(tbl, exp.Subquery):
        return {"type":"SubqueryRef","alias":tbl.alias,"subquery":select_to_unified(tbl.this)}
    if isinstance(tbl, exp.Join):
        kind = (tbl.args.get("kind") or "INNER")
        kmap = {"INNER":"InnerJoin","LEFT":"LeftJoin","RIGHT":"RightJoin","FULL":"FullJoin",
                "CROSS":"CrossJoin","SEMI":"SemiJoin","ANTI":"AntiJoin","NATURAL":"NaturalJoin"}
        return {"type": kmap.get(kind, "InnerJoin"),
                "left": table_to_unified(tbl.this),
                "right": table_to_unified(tbl.args.get("expression")),
                "on": expr_to_unified(tbl.args.get("on")),
                "using": [c.name for c in (tbl.args.get("using") or [])]}
    return {"type":"Raw","repr": tbl.sql(dialect="oracle")}

def select_to_unified(sel: exp.Expression) -> dict:
    if not isinstance(sel, exp.Select):
        if isinstance(sel, (exp.Union, exp.Intersect, exp.Except)):
            left, right = sel.left, sel.right
            base = select_to_unified(left) if isinstance(left, exp.Select) else {"type":"Raw","repr":left.sql(dialect="oracle")}
            sop = "UNION"
            if isinstance(sel, exp.Union) and sel.args.get("distinct") is False:
                sop = "UNION ALL"
            elif isinstance(sel, exp.Intersect): sop = "INTERSECT"
            elif isinstance(sel, exp.Except): sop = "EXCEPT"
            base["set_op"] = {"op": sop, "right": select_to_unified(right)}
            return base
        return {"type":"Raw","repr": sel.sql(dialect="oracle")}

    projs = [expr_to_unified(p.this if hasattr(p, "this") else p) for p in sel.expressions]

    from_obj = None
    if sel.args.get("from"):
        rels = [table_to_unified(r) for r in sel.args["from"].expressions]
        from_obj = {"relations": rels}

    order_items = []
    if sel.args.get("order"):
        for it in sel.args["order"].expressions:
            order_items.append({
                "expr": expr_to_unified(it.this),
                "direction": "DESC" if it.args.get("desc") else "ASC",
                "nulls": None
            })

    group_items = []
    if sel.args.get("group"):
        for g in sel.args["group"].expressions:
            group_items.append(expr_to_unified(g))

    limit_obj = None
    if sel.args.get("limit"):
        limit_obj = {
            "count": expr_to_unified(sel.args["limit"].args.get("expression")),
            "offset": expr_to_unified(sel.args["limit"].args.get("offset"))
        }

    return {
        "type":"Select",
        "distinct": bool(sel.args.get("distinct")),
        "projections": projs,
        "from": from_obj,
        "where": expr_to_unified(sel.args.get("where")),
        "group_by": group_items or None,
        "having": expr_to_unified(sel.args.get("having")),
        "order_by": order_items or None,
        "limit": limit_obj
    }

def column_def_to_unified(cdef: exp.Expression) -> dict:
    name = None
    data_type = None
    default_expr = None
    nullable = True
    comment = None
    try:
        if hasattr(cdef, "this"):
            if isinstance(cdef.this, exp.Column):
                name = cdef.this.name
            else:
                name = cdef.this.sql(dialect="oracle")
        k = cdef.args.get("kind")
        if k is not None:
            data_type = k.sql(dialect="oracle")
        for cons in cdef.args.get("constraints", []) or []:
            if isinstance(cons, exp.Default):
                default_expr = expr_to_unified(cons.this)
            elif isinstance(cons, exp.NotNull):
                nullable = False
            elif isinstance(cons, exp.Comment):
                comment = cons.this.name if hasattr(cons.this, "name") else cons.this.sql(dialect="oracle")
    except Exception:
        pass
    return {"name": name or "","data_type": data_type or "","nullable": nullable,"default": default_expr,"comment": comment}

def statement_to_unified(stmt: exp.Expression) -> dict:
    if isinstance(stmt, exp.With):
        ctes = []
        for e in stmt.find_all(exp.CTE):
            ctes.append({
                "name": e.alias,
                "columns": [c.name for c in (e.args.get("columns") or [])],
                "query": select_to_unified(e.this),
                "recursive": False
            })
        return {"type":"CTE","with":ctes,"body": statement_to_unified(stmt.this)}
    if isinstance(stmt, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        return select_to_unified(stmt)
    if isinstance(stmt, exp.Insert):
        src = stmt.args.get("expression")
        source_u = select_to_unified(src) if isinstance(src, (exp.Select, exp.Union, exp.Intersect, exp.Except)) else None
        return {"type":"Insert","overwrite":False,
                "table":{"type":"Table","name":stmt.this.sql(dialect="oracle"),"alias":None},
                "columns":[c.name for c in (stmt.args.get("columns") or [])] or None,
                "source": source_u}
    if isinstance(stmt, exp.Create) and stmt.args.get("kind") == "TABLE":
        cols = []
        for c in (stmt.args.get("expressions") or []):
            cols.append(column_def_to_unified(c))
        return {"type":"CreateTable","if_not_exists": bool(stmt.args.get("exists")),
                "table":{"type":"Table","name":stmt.this.sql(dialect="oracle"),"alias":None},
                "columns": cols or None, "partition_by": None, "cluster_by": None,
                "properties": None, "as_select": select_to_unified(stmt.args["expression"]) if stmt.args.get("expression") else None}
    if isinstance(stmt, exp.Alter):
        table_name = stmt.this.sql(dialect="oracle")
        actions = []
        for a in (stmt.expressions or []):
            if isinstance(a, exp.ColumnDef):
                actions.append({"type": "AddColumn", "column": column_def_to_unified(a)})
            elif isinstance(a, exp.AddColumn):
                for c in (a.expressions or []):
                    actions.append({"type": "AddColumn", "column": column_def_to_unified(c)})
            elif isinstance(a, exp.ModifyColumn):
                for c in (a.expressions or []):
                    actions.append({"type": "ModifyColumn", "column": column_def_to_unified(c)})
            elif isinstance(a, exp.Drop):
                tgt = a.args.get("this")
                if isinstance(tgt, exp.Column):
                    actions.append({"type": "DropColumn", "name": tgt.name})
                else:
                    actions.append({"type": "Raw", "repr": a.sql(dialect="oracle")})
            else:
                actions.append({"type": "Raw", "repr": a.sql(dialect="oracle")})
        return {"type":"AlterTable","table":{"type":"Table","name":table_name,"alias":None},"actions":actions}
    return {"type":"Raw","repr": stmt.sql(dialect="oracle")}

# ----------------------------
# 切句：按分号拆分，保序
# ----------------------------
def split_statements(sql_text: str):
    parts = re.split(r";\s*\n?|;\s*$", sql_text)
    return [p.strip() for p in parts if p and p.strip()]

# ----------------------------
# 主流程
# ----------------------------
def process_sql_program(sql_text: str, src_dialect: str, target_dialect: str, config: dict):
    statements, errors, changes_all = [], [], []

    for raw_stmt in split_statements(sql_text):
        cm = try_parse_comment_stmt(raw_stmt)
        if cm:
            statements.append(cm)
            continue

        # 方案 B 预修补 → 解析
        norm = normalize_sql_with_config(raw_stmt, src_dialect, target_dialect, config)

        # 解析用的 read 方言：dm/ansi → oracle
        read_for_parse = resolve_dialect(target_dialect, config)
        try:
            node = parse_one(norm, read=read_for_parse)
            statements.append(statement_to_unified(node))
            continue
        except Exception as e:
            errors.append(f"parse error: {repr(e)} for: {raw_stmt[:200]}...")
            # LLM 修复兜底（默认原样返回）
            llm_res = llm_normalize(raw_stmt, dialect_hint=src_dialect, config=config)
            norm2 = llm_res.get("normalized_sql", raw_stmt)
            changes_all.extend(llm_res.get("changes", []))
            try:
                node2 = parse_one(norm2, read=read_for_parse)
                statements.append(statement_to_unified(node2))
                continue
            except Exception as e2:
                errors.append(f"after LLM: {repr(e2)} for: {raw_stmt[:200]}...")
                statements.append({"type":"Raw","repr": norm2})

    return {
        "type":"Program",
        "dialect": src_dialect,
        "statements": statements,
        "meta": {
            "normalized_sql": "",
            "source_hash": hashlib.sha256(sql_text.encode("utf-8")).hexdigest(),
            "errors": errors,
            "changes": changes_all
        }
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-i","--input",dest="infile",required=True,help="input .sql file")
    ap.add_argument("-o","--output",dest="outfile",required=True,help="output .json AST file")
    ap.add_argument("--dialect",dest="src_dialect",default="oracle",help="source dialect hint (dm/oracle/postgres/mysql/...)")
    ap.add_argument("--target_dialect",dest="target_dialect",default="oracle",help="target normalized dialect (dm/oracle/postgres/mysql/...)")
    ap.add_argument("--config",dest="config",default=None,help="dialect_map.yaml (optional)")
    args = ap.parse_args()

    src = Path(args.infile).read_text(encoding="utf-8")
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8")) if args.config else {}

    program = process_sql_program(src, args.src_dialect, args.target_dialect, cfg)
    Path(args.outfile).write_bytes(orjson.dumps(program, option=orjson.OPT_INDENT_2 | orjson.OPT_SORT_KEYS))
    print(f"[OK] Wrote AST -> {args.outfile}")

if __name__ == "__main__":
    main()
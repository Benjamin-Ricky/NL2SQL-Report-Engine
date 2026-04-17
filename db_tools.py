#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
db_tools.py —— Schema/DB 工具接口

默认读取本地 schema_data 中的结构；保留预留接口以便后续替换为真实数据库连接与查询。
"""

from typing import Dict, Any, List
from schema_data import get_schema_info


def list_tables() -> List[Dict[str, Any]]:
    schema = get_schema_info()
    return schema.get("tables", [])


def get_table_fields(table_name: str) -> List[Dict[str, Any]]:
    for t in list_tables():
        if t.get("name") == table_name:
            return t.get("fields", [])
    return []


def search_fields_by_hint(hint: str) -> List[Dict[str, Any]]:
    """简单根据注释/字段名包含关系返回候选。真实环境应由LLM/向量检索处理。"""
    res = []
    h = (hint or "").lower()
    for t in list_tables():
        for f in t.get("fields", []):
            if h in (f.get("name", "").lower()) or h in (f.get("comment", "").lower()):
                res.append({"table": t.get("name"), **f})
    return res


def run_preview_sql(sql: str) -> List[Dict[str, Any]]:
    """预留：真实场景下连接DB执行小查询。这里返回空列表以避免副作用。"""
    return []



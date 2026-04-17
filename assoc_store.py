#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
assoc_store.py —— 字段关联规则存取组件

以JSON文件维护“问题字段 ↔ 库字段 ↔ 关联字段”的关系，用于后续复用。
不在代码中写死任何真实字段名，由上游LLM决策后写入。
"""

from pathlib import Path
from typing import Dict, Any, List
import json


class AssocStore:
    def __init__(self, file_path: str = "./field_assoc_rules.json"):
        self.path = Path(file_path)
        if not self.path.exists():
            self.path.write_text(json.dumps({"rules": []}, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_all(self) -> Dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {"rules": []}

    def append_rule(self, query_field: str, matched_columns: List[Dict[str, Any]], reason: str, task_id: str) -> None:
        data = self.load_all()
        data.setdefault("rules", []).append({
            "task_id": task_id,
            "query_field": query_field,
            "matched_columns": matched_columns,
            "reason": reason
        })
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def search_by_query_field(self, keyword: str) -> List[Dict[str, Any]]:
        data = self.load_all()
        res = []
        for r in data.get("rules", []):
            if keyword in (r.get("query_field") or ""):
                res.append(r)
        return res



#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
pipeline_entry.py —— 串联入口

串联：已有意图提取 → ReAct串行子任务 → 字段候选返回（待用户确认）→ 根据确认填充AST → 交给现有 ast_to_sql 生成SQL。
此入口不直接做交互，返回候选与可用的填充函数调用方式。
"""

from typing import Dict, Any, List
from intent_extractor import IntentExtractor
from react_agent_workflow import SerialTaskPlanner
from ast_to_sql import ASTToSQLConverter


def plan_candidates(question: str) -> Dict[str, Any]:
    """返回：子任务列表、每步字段候选，用于外部逐步确认。"""
    intent = IntentExtractor().extract_intent(question)
    planner = SerialTaskPlanner()
    subtasks = planner.suggest_subtasks(intent.abstract_intent)
    suggestions = planner.plan_and_suggest_fields(subtasks)
    return {
        "intent": intent.model_dump(),
        "subtasks": suggestions["subtasks"],
        "candidates": suggestions["candidates"]
    }


def fill_and_render_sql(intent_dict: Dict[str, Any], confirm_map: Dict[str, Dict[str, str]], dialect: str = "oracle") -> Dict[str, Any]:
    """根据确认映射填充模板并生成SQL。"""
    planner = SerialTaskPlanner()
    ast_program = planner.fill_ast_iteratively(intent_dict.get("task_type", "COUNT"), confirm_map)
    sql = ASTToSQLConverter().convert_ast_to_sql(ast_program, target_dialect=dialect)
    return {"ast": ast_program, "sql": sql}


def demo():
    q = "昨天长洲船闸过闸的船舶数量是多少？"
    stage1 = plan_candidates(q)
    print("子任务：", stage1["subtasks"]) 
    for k, v in stage1["candidates"].items():
        print(f"候选[{k}]: {len(v)} 个")

    # 假定用户确认映射（示例）
    confirm = {
        "统计对象唯一标识列": {"table":"ZH_DWS.DWS_SHIPLOCK_DATA","column":"SHIP_ID"},
        "来源表": {"table":"ZH_DWS.DWS_SHIPLOCK_DATA"},
        "地点过滤字段及编码": {"table":"ZH_DWS.DWS_SHIPLOCK_DATA","column":"STATION_ID","value":"CZ"},
        "时间过滤字段及范围": {"table":"ZH_DWS.DWS_SHIPLOCK_DATA","column":"PASS_TIME","range":"yesterday"}
    }
    rendered = fill_and_render_sql(stage1["intent"], confirm)
    print("\nSQL:\n", rendered["sql"]) 


if __name__ == "__main__":
    demo()



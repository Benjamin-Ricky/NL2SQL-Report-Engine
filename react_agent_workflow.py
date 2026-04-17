#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
react_agent_workflow.py —— 串行任务分解 ReAct Agent

职责：
- 接收初步意图（来自现有 IntentExtractor/SQLWorkflow）
- 由ReAct Agent 串行拆解子任务（非并行），每步：
  1) 提议需要确认的业务字段语义
  2) 使用工具检索可能的库字段（不在模板里出现真实字段）
  3) 向用户输出候选，待确认（此版本先返回候选，调用方自行交互）
  4) 保存关联规则到 AssocStore
  5) 生成/填充通用AST模板片段，逐步完善

注意：不在代码中写死任何数据库字段，均通过工具返回候选，由上层/用户确认。
"""

from typing import Dict, Any, List
import json
from langchain_ollama import ChatOllama
from typing import TypedDict
from langgraph.prebuilt import create_react_agent
from langchain_core.tools import tool

from db_tools import list_tables, get_table_fields, search_fields_by_hint
from assoc_store import AssocStore
from ast_templates import make_count_template, attach_and_predicates, make_eq_predicate, wrap_program
from schema_data import format_schema_for_llm


@tool()
def tool_list_tables() -> List[Dict[str, Any]]:
    """列出可用表(schema模拟)。"""
    return list_tables()


@tool()
def tool_get_table_fields(table_name: str) -> List[Dict[str, Any]]:
    """查看某表的字段列表及注释。参数: table_name: 表名"""
    return get_table_fields(table_name)


@tool()
def tool_search_fields(hint: str) -> List[Dict[str, Any]]:
    """根据提示语义检索候选字段（基于注释/名称包含）。参数: hint: 提示词"""
    return search_fields_by_hint(hint)


class AgentState(TypedDict):
    messages: list
    remaining_steps: int


class SerialTaskPlanner:
    def __init__(self, model_name: str = "qwen2.5:32b", assoc_file: str = "./field_assoc_rules.json"):
        self.model = ChatOllama(model=model_name, temperature=0.1)
        self.assoc = AssocStore(assoc_file)
        # 作为知识上下文提供数据库schema（表/字段/注释）
        self.schema_context = format_schema_for_llm()
        self.agent = create_react_agent(
            self.model,
            tools=[tool_list_tables, tool_get_table_fields, tool_search_fields],
            prompt=(
                "你是“指标/维度口径确认与字段联想”助手。以下是数据库Schema（表/字段/注释），作为知识上下文：\n\n"
                f"{format_schema_for_llm()}\n\n"
                "规则：\n"
                "- 优先依据schema/comment进行匹配；必要时调用工具获取字段详情，不要杜撰；\n"
                "- 子任务聚焦‘指标/维度口径确认’，问题里已有的就不要重复确认；\n"
                "- 严格只输出JSON: {'query_field':'...','candidates':[{'table':'...','name':'...','comment':'...'}]}；\n"
                "- 候选应包含问题未提及但语义关联度高的字段，以缩小不确定性。"
            ),
            state_schema=AgentState
        )

    def suggest_subtasks(self, abstract_intent: str) -> List[str]:
        prompt = f"""
你是“SQL AST 填充规划”专家，请以“指标/维度口径确认”为中心拆分串行子任务（非并行）。
强约束：
- 问题里已经明确的对象/指标/时间等就不要重复确认（依据schema/comment直接判定）。
- 每一步都需调用工具获取表/字段及其comment，给出语义匹配度高（允许问题未出现但语义相关）的字段候选供确认。
- 禁止提出与AST无关的动作（如外部网页检索/下载/爬取等）。
- 仅返回JSON数组（元素为字符串），不要输出任何解释或多余文本。
- 候选应包含问题未提及但语义关联度高的字段，以缩小不确定性
Few-shot 示例：
输入："请对比2023和2024的Q3长洲船闸的过闸艘次"
根据数据库字段"{format_schema_for_llm()}"与问题之间的语义关联，一个子任务里可以包括的问题（高语义关联度）：
[
  "口径澄清：是否合并上下行，仅上行，仅下行, 试航剔除"
]

查询目标：{abstract_intent}
"""
        try:
            resp = self.model.invoke(prompt)
            text = resp.content.strip()
            if text.startswith("```json"):
                text = text.replace("```json", "").replace("```", "").strip()
            return json.loads(text)
        except Exception:
            return ["确定统计对象唯一标识列","确定来源表","确定时间过滤字段及范围","确定地点过滤字段及编码"]

    def plan_and_suggest_fields(self, subtasks: List[str]) -> Dict[str, Any]:
        """逐步执行：对每个子任务让Agent提出候选字段，并保存关联规则。"""
        # 展示所有子任务概览
        print("\n=== ReAct 子任务总览 ===")
        for i, st in enumerate(subtasks, 1):
            print(f"  {i}. {st}")
        candidates: Dict[str, List[Dict[str, Any]]] = {}
        for idx, step in enumerate(subtasks, 1):
            # 标注当前子任务
            print(f"\n>>> 当前子任务 {idx}/{len(subtasks)}：{step}")
            query = (
                f"子任务{idx}:{step}\n"
                "上下文schema：\n" + self.schema_context + "\n"
                "目标：先验证口径（若已存在则采用），再用语义+comment比对产出候选（含未在问题中出现但语义相关的字段）。\n"
                "行动：\n"
                "1) 优先调用 tool_search_fields(hint=业务关键词)；\n"
                "2) 必要时列出表与字段注释（tool_list_tables + tool_get_table_fields）交叉比对注释(comment)；\n"
                "3) 汇总候选（语义相似 + 注释包含），严格输出JSON，且只输出JSON：\n"
                "{\n"
                "  'query_field': '<把当前子任务概括成一个字段需求>' ,\n"
                "  'candidates': [ {'table':'<表名>','name':'<字段名>','comment':'<字段注释或为空>'}, ... ]\n"
                "}\n"
                "硬性要求：不要向用户提问，不要输出解释，不要输出除JSON外的任何文本；没有匹配时返回空数组。"
            )
            result = self.agent.invoke({
                "messages":[{"role":"user","content":query}],
                "remaining_steps": 3
            })
            # 打印 ReAct 过程的完整消息轨迹
            print(f"\n--- ReAct trace: 子任务{idx} ---")
            for msg in result.get("messages", []) or []:
                role = getattr(msg, "type", None) or getattr(msg, "role", None) or "message"
                content = getattr(msg, "content", None)
                if content is None and isinstance(msg, dict):
                    content = msg.get("content", "")
                print(f"[{role}] {content}")
                # 展示工具调用（若模型返回）
                tool_calls = getattr(msg, "tool_calls", None)
                if tool_calls is None and isinstance(msg, dict):
                    tool_calls = msg.get("tool_calls")
                if tool_calls:
                    print(f"[ai.tool_calls] {tool_calls}")
            # 读取最后消息文本
            messages = result.get("messages", [])
            if messages:
                last = messages[-1].content if hasattr(messages[-1], 'content') else str(messages[-1])
                try:
                    data = json.loads(last)
                    qf = data.get("query_field", step)
                    cands = data.get("candidates", [])
                    candidates[qf] = cands
                    self.assoc.append_rule(qf, cands, reason=f"auto-step-{idx}", task_id=f"task-{idx}")
                except Exception as e:
                    print(f"解析子任务{idx}结果失败: {str(e)}")
                    pass
        return {"subtasks": subtasks, "candidates": candidates}

    def propose_caliber_options(self, intent: Dict[str, Any]) -> Dict[str, Any]:
        """围绕'口径确认'给出可选项：指标、分组、对比、口径澄清，以及字段候选。
        返回结构：{
          'metrics': [...], 'groups': [...], 'compares': [...], 'clarifications': [...],
          'field_candidates': [{'table':'...','name':'...','comment':'...'}]
        }
        """
        question_intent = json.dumps(intent, ensure_ascii=False, indent=2)
        prompt = (
            "你是指标/维度口径确认与字段联想助手。以下是数据库Schema（表/字段/注释），作为知识上下文：\n\n"
            + self.schema_context + "\n\n"
            + "当前问题意图（JSON）：\n" + question_intent + "\n\n"
            + "任务：根据意图与schema/comment，直接提出'口径确认'可选项：\n"
            + "- metrics：指标候选（如 艘次/吨位/过闸艘次 等）；\n"
            + "- groups：分组候选（如 月份/船型/方向 等）；\n"
            + "- compares：对比候选（如 同比/环比 等）；\n"
            + "- clarifications：口径细粒度（如 上/下行、试航剔除 选项）；\n"
            + "并给出 field_candidates（语义相关字段，允许问题未出现但相关）。\n"
            + "可用工具：tool_search_fields / tool_list_tables / tool_get_table_fields。\n"
            + "严格只输出JSON，不要解释：\n"
            + "{\n  'metrics': [...],\n  'groups': [...],\n  'compares': [...],\n  'clarifications': [...],\n  'field_candidates': [ {'table':'...','name':'...','comment':'...'}, ... ]\n}"
        )

        # 调用Agent，让其自行使用工具并产出JSON
        result = self.agent.invoke({
            "messages":[{"role":"user","content":prompt}],
            "remaining_steps": 5
        })

        print("\n--- ReAct trace: 口径确认轮 ---")
        for msg in result.get("messages", []) or []:
            role = getattr(msg, "type", None) or getattr(msg, "role", None) or "message"
            content = getattr(msg, "content", None)
            if content is None and isinstance(msg, dict):
                content = msg.get("content", "")
            print(f"[{role}] {content}")
            tool_calls = getattr(msg, "tool_calls", None)
            if tool_calls is None and isinstance(msg, dict):
                tool_calls = msg.get("tool_calls")
            if tool_calls:
                print(f"[ai.tool_calls] {tool_calls}")

        try:
            messages = result.get("messages", [])
            if not messages:
                return {"metrics":[],"groups":[],"compares":[],"clarifications":[],"field_candidates":[]}
            
            last = messages[-1].content if hasattr(messages[-1], 'content') else str(messages[-1])
            data = json.loads(last)
            # 规则库记录（简单落盘一条）
            self.assoc.append_rule("caliber_options", data.get("field_candidates", []), reason="caliber-round", task_id="caliber-1")
            return data
        except Exception as e:
            print(f"解析口径确认选项失败: {str(e)}")
            return {"metrics":[],"groups":[],"compares":[],"clarifications":[],"field_candidates":[]}

    def fill_ast_iteratively(self, high_level_type: str, confirm_map: Dict[str, Dict[str,str]]) -> Dict[str, Any]:
        """根据用户确认的映射填充模板：
        confirm_map 例：{
          '统计对象唯一标识列': {'table':'ZH_DWS.DWS_SHIPLOCK_DATA','column':'SHIP_ID'},
          '来源表': {'table':'ZH_DWS.DWS_SHIPLOCK_DATA'},
          '地点过滤字段及编码': {'table':'ZH_DWS.DWS_SHIPLOCK_DATA','column':'STATION_ID','value':'CZ'},
          '时间过滤字段及范围': {'table':'ZH_DWS.DWS_SHIPLOCK_DATA','column':'PASS_TIME','range':'yesterday'}
        }
        """
        if high_level_type.upper() == "COUNT":
            tpl = make_count_template()
        else:
            tpl = make_count_template()

        # source table
        source = confirm_map.get("来源表") or {}
        if source.get("table"):
            tpl["from"]["relations"][0]["name"] = source["table"]

        # target column
        ident = confirm_map.get("统计对象唯一标识列") or {}
        if ident.get("column"):
            tpl["projections"][0]["args"][0]["name"] = ident["column"]

        predicates: List[Dict[str, Any]] = []
        # location
        loc = confirm_map.get("地点过滤字段及编码") or {}
        if loc.get("column") and loc.get("value"):
            predicates.append(make_eq_predicate(loc["column"], loc["value"], kind="string"))

        # time (简化为 CURRENT_DATE 与 TRUNC 形式)：
        # range == 'yesterday' → PASS_TIME >= TRUNC(CURRENT_DATE - 1) AND PASS_TIME < TRUNC(CURRENT_DATE)
        tm = confirm_map.get("时间过滤字段及范围") or {}
        if tm.get("column") and tm.get("range") == "yesterday":
            gte = {
                "type": "Binary","op": "GTE",
                "left": {"type":"Column","name": tm["column"]},
                "right": {
                    "type":"Func","name":"TRUNC",
                    "args":[{"type":"Binary","op":"SUB","left":{"type":"Func","name":"CURRENT_DATE","args":[]},"right":{"type":"Literal","kind":"int","value":1}}]
                }
            }
            lt = {
                "type": "Binary","op": "LT",
                "left": {"type":"Column","name": tm["column"]},
                "right": {"type":"Func","name":"TRUNC","args":[{"type":"Func","name":"CURRENT_DATE","args":[]}]} 
            }
            predicates.extend([gte, lt])

        tpl = attach_and_predicates(tpl, predicates)
        return wrap_program(tpl)



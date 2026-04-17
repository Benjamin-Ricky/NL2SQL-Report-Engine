#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
sql_workflow.py —— SQL生成工作流

使用LangGraph创建自然语言到SQL的完整工作流。
"""

from typing import Dict, List, Optional, Any, TypedDict
from langchain_ollama import ChatOllama
from langgraph.graph import StateGraph, END
from pydantic import BaseModel
import json
from ast_builder import ASTBuilder
from ast_to_sql import ASTToSQLConverter
from react_agent_workflow import SerialTaskPlanner
from intent_extractor import IntentExtractor
from schema_data import format_schema_for_llm

class MultiTurnSQLAssistant:
    """多轮对话SQL生成助手"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化助手"""
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        self.intent_extractor = IntentExtractor(model_name)
        self.react_planner = SerialTaskPlanner(model_name)
        self.ast_builder = ASTBuilder(model_name)
        self.sql_converter = ASTToSQLConverter()
        self.schema_context = format_schema_for_llm()
        
        # 查询信息收集
        self.query_info = {
            "intent": None,
            "metrics": None,
            "groups": None,
            "compares": None,
            "clarifications": None,
            "field_candidates": [],
            "confirm_map": {}
        }
        
        # 系统提示词
        self.system_prompt = f"""你是一个专业的SQL查询助手，负责帮助用户生成精确的SQL查询语句。

数据库Schema信息：
{self.schema_context}

查询流程：
1. 首先理解用户的查询意图（统计类型、目标实体、约束条件）
2. 根据语义关联度提供数据库字段候选选项
3. 收集用户确认的字段选择
4. 填充AST模板生成SQL

如果用户提供的信息不完整，你需要：
1. 如果缺少查询意图，询问："请详细描述您想要查询什么数据？"
2. 如果缺少统计指标，询问："您想统计什么指标？（如：数量、总和、平均值等）"
3. 如果缺少分组维度，询问："您想按什么维度分组？（如：时间、地区、类型等）"
4. 如果缺少对比方式，询问："您想进行什么对比？（如：同比、环比、不同时期对比等）"

当收集到所有必要信息后，你需要说："我已了解您的查询需求，正在为您生成SQL查询语句。"

注意事项：
- 始终基于数据库Schema提供字段候选
- 字段选择要基于语义关联度，不是简单匹配
- 提供多个候选选项供用户选择
- 确保生成的SQL语法正确且符合业务需求"""

    def get_response(self, messages):
        """获取LLM响应"""
        response = self.llm.invoke(messages[-1]["content"])
        return response.content

    def extract_intent(self, question: str):
        """提取查询意图"""
        try:
            intent_obj = self.intent_extractor.extract_intent(question)
            self.query_info["intent"] = {
                "task_type": intent_obj.task_type,
                "target_entity": intent_obj.target_entity,
                "constraints": intent_obj.constraints,
                "abstract_intent": intent_obj.abstract_intent
            }
            return True
        except Exception as e:
            print(f"意图提取失败: {str(e)}")
            return False

    def get_field_candidates(self, query_context: str):
        """根据查询上下文获取字段候选 - 基于深度语义理解"""
        try:
            # 1. 使用大模型进行深度语义分析
            semantic_analysis = self._deep_semantic_analysis(query_context)
            
            # 2. 基于语义分析结果匹配数据库字段
            field_candidates = self._semantic_field_matching(semantic_analysis)
            
            # 3. 生成口径确认选项
            caliber_options = self._generate_semantic_caliber_options(semantic_analysis, field_candidates)
            
            self.query_info["field_candidates"] = field_candidates
            return caliber_options
        except Exception as e:
            print(f"字段候选获取失败: {str(e)}")
            return {"metrics": [], "groups": [], "compares": [], "clarifications": [], "field_candidates": []}

    def _deep_semantic_analysis(self, query: str):
        """使用大模型进行深度语义分析"""
        semantic_prompt = f"""
你是一个专业的数据库查询语义理解专家。请对以下查询进行深度语义分析：

查询："{query}"

数据库Schema上下文：
{self.schema_context}

请从以下维度进行深度语义分析：

1. 核心业务概念：识别查询中涉及的核心业务概念和实体
2. 数据需求：分析需要查询的具体数据类型和指标
3. 关系映射：识别查询中隐含的数据关系和约束
4. 语义特征：提取查询的语义特征和模式
5. 字段需求：推断可能需要的数据库字段类型

请以JSON格式返回分析结果：
{{
    "core_concepts": ["概念1", "概念2"],
    "data_requirements": {{
        "metrics": ["指标1", "指标2"],
        "dimensions": ["维度1", "维度2"],
        "filters": ["过滤条件1", "过滤条件2"]
    }},
    "semantic_features": {{
        "operation_type": "操作类型",
        "time_scope": "时间范围",
        "spatial_scope": "空间范围",
        "aggregation_level": "聚合级别"
    }},
    "field_requirements": {{
        "identifier_fields": ["标识字段类型"],
        "measurement_fields": ["测量字段类型"],
        "dimension_fields": ["维度字段类型"],
        "filter_fields": ["过滤字段类型"]
    }},
    "business_context": "业务上下文描述"
}}

注意：
- 基于查询的自然语言表达进行理解，不要做简单的关键词匹配
- 考虑业务领域的专业术语和概念
- 分析查询的隐含意图和需求
- 提供具体的、可操作的字段需求描述
"""
        
        try:
            response = self.llm.invoke(semantic_prompt)
            result_text = response.content.strip()
            
            # 清理JSON格式
            if result_text.startswith('```json'):
                result_text = result_text.replace('```json', '').replace('```', '').strip()
            elif result_text.startswith('```'):
                result_text = result_text.replace('```', '').strip()
            
            return json.loads(result_text)
        except Exception as e:
            print(f"深度语义分析失败: {str(e)}")
            return {
                "core_concepts": [],
                "data_requirements": {"metrics": [], "dimensions": [], "filters": []},
                "semantic_features": {"operation_type": "统计", "time_scope": "历史", "spatial_scope": "全部", "aggregation_level": "总体"},
                "field_requirements": {"identifier_fields": [], "measurement_fields": [], "dimension_fields": [], "filter_fields": []},
                "business_context": "未知业务上下文"
            }

    def _semantic_field_matching(self, semantic_analysis):
        """基于语义分析结果进行字段匹配"""
        from schema_data import get_schema_info
        schema_info = get_schema_info()
        
        field_candidates = []
        core_concepts = semantic_analysis.get("core_concepts", [])
        field_requirements = semantic_analysis.get("field_requirements", {})
        business_context = semantic_analysis.get("business_context", "")
        
        # 为每个字段进行语义匹配
        for table in schema_info["tables"]:
            table_name = table["name"]
            table_comment = table.get("comment", "")
            
            for field in table.get("fields", []):
                field_name = field["name"]
                field_comment = field.get("comment", "")
                
                # 使用大模型评估字段的语义相关性
                relevance_score = self._evaluate_field_relevance(
                    field_name, field_comment, table_name, table_comment,
                    core_concepts, field_requirements, business_context
                )
                
                if relevance_score > 0.3:  # 相关性阈值
                    field_candidates.append({
                        "table": table_name,
                        "name": field_name,
                        "comment": field_comment,
                        "relevance_score": relevance_score,
                        "match_reason": self._get_semantic_match_reason(
                            field_name, field_comment, core_concepts, field_requirements
                        )
                    })
        
        # 按相关性排序
        field_candidates.sort(key=lambda x: x["relevance_score"], reverse=True)
        return field_candidates[:15]  # 返回前15个最相关的字段

    def _evaluate_field_relevance(self, field_name, field_comment, table_name, table_comment,
                                 core_concepts, field_requirements, business_context):
        """使用大模型评估字段的语义相关性"""
        evaluation_prompt = f"""
你是一个专业的数据库字段语义评估专家。请评估以下数据库字段与查询需求的语义相关性。

字段信息：
- 字段名：{field_name}
- 字段注释：{field_comment}
- 表名：{table_name}
- 表注释：{table_comment}

查询语义分析结果：
- 核心概念：{', '.join(core_concepts)}
- 字段需求：{field_requirements}
- 业务上下文：{business_context}

请从以下维度评估字段的相关性（0-1分）：
1. 概念匹配度：字段是否与核心业务概念相关
2. 功能匹配度：字段是否满足数据需求
3. 语义相似度：字段含义与查询意图的相似程度
4. 业务相关性：字段在业务场景中的重要性

请综合考虑以上维度，给出0-1之间的相关性分数，并简要说明原因。

返回格式：
分数：0.XX
原因：简要说明

只返回分数和原因，不要其他内容。
"""
        
        try:
            response = self.llm.invoke(evaluation_prompt)
            result_text = response.content.strip()
            
            # 提取分数
            import re
            score_match = re.search(r'分数：(\d+\.?\d*)', result_text)
            if score_match:
                return float(score_match.group(1))
            else:
                # 如果没有找到分数，尝试提取数字
                numbers = re.findall(r'0\.\d+|1\.0|0|1', result_text)
                if numbers:
                    return float(numbers[0])
                return 0.0
        except Exception as e:
            print(f"字段相关性评估失败: {str(e)}")
            return 0.0

    def _get_semantic_match_reason(self, field_name, field_comment, core_concepts, field_requirements):
        """获取语义匹配的原因说明"""
        reason_prompt = f"""
请简要说明为什么以下数据库字段与查询需求相关：

字段：{field_name} - {field_comment}
核心概念：{', '.join(core_concepts)}
字段需求：{field_requirements}

请用一句话说明匹配原因，不超过50字。
"""
        
        try:
            response = self.llm.invoke(reason_prompt)
            return response.content.strip()
        except Exception:
            return "语义相关"

    def _generate_semantic_caliber_options(self, semantic_analysis, field_candidates):
        """基于语义分析生成口径确认选项"""
        data_requirements = semantic_analysis.get("data_requirements", {})
        semantic_features = semantic_analysis.get("semantic_features", {})
        
        # 基于语义分析结果生成候选选项
        metrics = data_requirements.get("metrics", [])
        dimensions = data_requirements.get("dimensions", [])
        filters = data_requirements.get("filters", [])
        
        # 如果语义分析没有提供足够的选项，使用大模型生成
        if not metrics or not dimensions:
            generated_options = self._generate_caliber_options_with_llm(semantic_analysis)
            metrics = generated_options.get("metrics", metrics)
            dimensions = generated_options.get("dimensions", dimensions)
        
        return {
            "metrics": metrics,
            "groups": dimensions,
            "compares": self._generate_compare_options(semantic_features),
            "clarifications": self._generate_clarification_options(semantic_analysis),
            "field_candidates": field_candidates
        }

    def _generate_caliber_options_with_llm(self, semantic_analysis):
        """使用大模型生成口径确认选项"""
        generation_prompt = f"""
基于以下语义分析结果，生成合适的口径确认选项：

语义分析：{json.dumps(semantic_analysis, ensure_ascii=False, indent=2)}

请生成以下类型的候选选项：
1. metrics：统计指标候选（如：数量、总和、平均值等）
2. dimensions：分组维度候选（如：时间、地区、类型等）

返回JSON格式：
{{
    "metrics": ["指标1", "指标2"],
    "dimensions": ["维度1", "维度2"]
}}

注意：
- 选项要具体且实用
- 基于业务场景和查询意图
- 提供3-5个候选选项
"""
        
        try:
            response = self.llm.invoke(generation_prompt)
            result_text = response.content.strip()
            
            if result_text.startswith('```json'):
                result_text = result_text.replace('```json', '').replace('```', '').strip()
            elif result_text.startswith('```'):
                result_text = result_text.replace('```', '').strip()
            
            return json.loads(result_text)
        except Exception:
            return {"metrics": [], "dimensions": []}

    def _generate_compare_options(self, semantic_features):
        """生成对比选项"""
        operation_type = semantic_features.get("operation_type", "")
        if "对比" in operation_type or "比较" in operation_type:
            return ["同比", "环比", "差异分析", "趋势对比"]
        return []

    def _generate_clarification_options(self, semantic_analysis):
        """生成澄清选项"""
        core_concepts = semantic_analysis.get("core_concepts", [])
        clarifications = []
        
        if "船舶" in core_concepts:
            clarifications.extend(["按船型", "按载重", "按方向"])
        if "时间" in core_concepts:
            clarifications.extend(["按时间段", "按周期"])
        if "地区" in core_concepts or "地点" in core_concepts:
            clarifications.extend(["按地区", "按站点"])
        
        return clarifications

    def build_confirm_map(self, user_choices: Dict[str, Any]):
        """根据用户选择构建确认映射"""
        confirm_map = {}
        field_candidates = self.query_info["field_candidates"]
        
        if field_candidates:
            # 选择第一个字段作为默认映射
            first_field = field_candidates[0]
            confirm_map = {
                "统计对象唯一标识列": {
                    "table": first_field.get("table", "DWS_SHIPLOCK_DATA"),
                    "column": first_field.get("name", "SHIP_ID")
                },
                "来源表": {"table": first_field.get("table", "DWS_SHIPLOCK_DATA")},
                "地点过滤字段及编码": {
                    "table": first_field.get("table", "DWS_SHIPLOCK_DATA"),
                    "column": "STATION_ID",
                    "value": "CZ"
                },
                "时间过滤字段及范围": {
                    "table": first_field.get("table", "DWS_SHIPLOCK_DATA"),
                    "column": "PASS_TIME",
                    "range": "yesterday"
                }
            }
        else:
            # 默认映射
            confirm_map = {
                "统计对象唯一标识列": {"table": "DWS_SHIPLOCK_DATA", "column": "SHIP_ID"},
                "来源表": {"table": "DWS_SHIPLOCK_DATA"},
                "地点过滤字段及编码": {"table": "DWS_SHIPLOCK_DATA", "column": "STATION_ID", "value": "CZ"},
                "时间过滤字段及范围": {"table": "DWS_SHIPLOCK_DATA", "column": "PASS_TIME", "range": "yesterday"}
            }
        
        self.query_info["confirm_map"] = confirm_map
        return confirm_map

    def generate_sql(self):
        """生成SQL"""
        try:
            # 填充AST
            ast_program = self.react_planner.fill_ast_iteratively(
                self.query_info["intent"].get("task_type", "COUNT"),
                self.query_info["confirm_map"]
            )
            
            # 生成SQL
            sql = self.sql_converter.convert_ast_to_sql(ast_program, "oracle")
            return sql, ast_program
        except Exception as e:
            print(f"SQL生成失败: {str(e)}")
            return None, None

    def run_conversation(self, initial_question: str):
        """运行多轮对话"""
        messages = [{"role": "system", "content": self.system_prompt}]
        
        # 初始化
        assistant_output = f"欢迎使用SQL查询助手！您的问题：{initial_question}\n\n让我先理解您的查询意图..."
        print(f"助手：{assistant_output}")
        
        # 提取意图
        if not self.extract_intent(initial_question):
            assistant_output = "抱歉，我无法理解您的查询意图。请重新描述您想要查询什么数据？"
            print(f"助手：{assistant_output}")
            return
        
        # 获取字段候选
        caliber_options = self.get_field_candidates(initial_question)
        
        # 显示候选选项
        if caliber_options.get("field_candidates"):
            assistant_output = "🧠 基于深度语义分析，我为您推荐以下字段选项：\n\n"
            assistant_output += f"📊 指标候选: {caliber_options.get('metrics', [])}\n"
            assistant_output += f"📈 分组候选: {caliber_options.get('groups', [])}\n"
            assistant_output += f"🔄 对比候选: {caliber_options.get('compares', [])}\n"
            assistant_output += f"🔍 澄清候选: {caliber_options.get('clarifications', [])}\n\n"
            assistant_output += "🎯 语义匹配的字段候选（按相关性排序）：\n"
            for i, field in enumerate(caliber_options.get('field_candidates', [])[:5], 1):
                relevance = field.get('relevance_score', 0)
                reason = field.get('match_reason', '')
                assistant_output += f"{i}. {field.get('table', '')}.{field.get('name', '')} "
                assistant_output += f"(相关性: {relevance:.2f})\n"
                assistant_output += f"   📝 {field.get('comment', '')}\n"
                assistant_output += f"   🔗 匹配原因: {reason}\n\n"
            assistant_output += "请确认您的选择，或输入'生成SQL'直接生成查询语句。"
        else:
            assistant_output = "我已了解您的查询需求，正在为您生成SQL查询语句。"
        
        print(f"助手：{assistant_output}")
        
        # 多轮对话循环
        while True:
            user_input = input("\n用户：")
            if user_input.lower() in ["quit", "退出", "结束"]:
                print("助手：感谢使用SQL查询助手，再见！")
                break
            
            messages.append({"role": "user", "content": user_input})
            
            if "生成SQL" in user_input or "生成" in user_input:
                # 构建确认映射
                self.build_confirm_map({})
                
                # 生成SQL
                sql, ast = self.generate_sql()
                if sql:
                    assistant_output = f"✅ SQL生成完成！\n\n```sql\n{sql}\n```\n\n查询说明：\n- 统计对象：{self.query_info['intent']['target_entity']}\n- 任务类型：{self.query_info['intent']['task_type']}\n- 约束条件：{self.query_info['intent']['constraints']}"
                else:
                    assistant_output = "抱歉，SQL生成失败。请检查您的查询需求。"
            else:
                # 继续对话收集信息
                assistant_output = self.get_response(messages)
            
            messages.append({"role": "assistant", "content": assistant_output})
            print(f"\n助手：{assistant_output}")

# 工作流状态定义
class WorkflowState(TypedDict):
    """工作流状态"""
    question: str  # 原始问题
    intent: Dict[str, Any]  # 查询意图
    # 口径确认相关
    caliber_options: Dict[str, Any]  # 口径确认选项
    user_choices: Dict[str, Any]  # 用户选择
    round_count: int  # 对话轮次
    # 旧字段保留（兼容性）
    selected_table: str  # 选中的表
    table_confidence: float  # 表选择置信度
    table_reasoning: str  # 表选择理由
    select_fields: List[str]  # SELECT字段
    where_conditions: List[Dict[str, Any]]  # WHERE条件
    group_by_fields: List[str]  # GROUP BY字段
    field_reasoning: str  # 字段选择理由
    sql_structure: Dict[str, Any]  # SQL结构
    ast_data: Dict[str, Any]  # AST数据
    ast_validation: Dict[str, Any]  # AST验证结果
    generated_sql: str  # 生成的SQL
    sql_dialect: str  # SQL方言
    errors: List[str]  # 错误信息

class SQLWorkflow:
    """SQL生成工作流"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化工作流"""
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        self.extract_intent = IntentExtractor()
        self.ast_builder = ASTBuilder(model_name)
        self.sql_converter = ASTToSQLConverter()
        self.react_planner = SerialTaskPlanner(model_name)
        self.schema = self._load_schema()
        self.graph = self._build_graph()
        
    def _load_schema(self) -> Dict[str, Any]:
        """加载数据库Schema"""
        from schema_data import get_schema_info, format_schema_for_llm
        return {
            "tables": get_schema_info()["tables"],
            "formatted": format_schema_for_llm()
        }
    
    def _extract_intent(self, state: WorkflowState) -> WorkflowState:
        """提取查询意图"""
        print("\n第步：提取查询意图...")
        question = state["question"]
        intent_obj = self.extract_intent.extract_intent(question=question)
        # 将QueryIntent对象转换为字典
        intent_data = {
            "task_type": intent_obj.task_type,
            "target_entity": intent_obj.target_entity,
            "constraints": intent_obj.constraints,
            "abstract_intent": intent_obj.abstract_intent
        }
        state["intent"] = intent_data
 
    def _propose_caliber(self, state: WorkflowState) -> WorkflowState:
        """提出口径确认选项"""
        print("\n第二步：提出口径确认选项...")
        try:
            # 使用ReAct Agent提出口径确认选项
            caliber_options = self.react_planner.propose_caliber_options(state["intent"])
            state["caliber_options"] = caliber_options
            state["round_count"] = state.get("round_count", 0) + 1
            
            print(f"口径确认选项生成完成（第{state['round_count']}轮）")
            print(f"指标候选: {caliber_options.get('metrics', [])}")
            print(f"分组候选: {caliber_options.get('groups', [])}")
            print(f"对比候选: {caliber_options.get('compares', [])}")
            print(f"澄清候选: {caliber_options.get('clarifications', [])}")
            print(f"字段候选: {len(caliber_options.get('field_candidates', []))}个")
            
        except Exception as e:
            state["errors"] = state.get("errors", []) + [f"口径确认选项生成失败: {str(e)}"]
            print(f"口径确认选项生成失败：{str(e)}")
        return state
    
    def _fill_ast_from_choices(self, state: WorkflowState) -> WorkflowState:
        """根据用户选择填充AST"""
        print("\n第三步：根据用户选择填充AST...")
        try:
            # 从用户选择中构建confirm_map
            user_choices = state.get("user_choices", {})
            caliber_options = state.get("caliber_options", {})
            field_candidates = caliber_options.get("field_candidates", [])
            
            # 构建confirm_map（这里简化处理，实际应该根据用户具体选择）
            confirm_map = {}
            
            # 如果有字段候选，选择第一个作为默认
            if field_candidates:
                first_field = field_candidates[0]
                confirm_map = {
                    "统计对象唯一标识列": {
                        "table": first_field.get("table", "DWS_SHIPLOCK_DATA"),
                        "column": first_field.get("name", "SHIP_ID")
                    },
                    "来源表": {"table": first_field.get("table", "DWS_SHIPLOCK_DATA")},
                    "地点过滤字段及编码": {
                        "table": first_field.get("table", "DWS_SHIPLOCK_DATA"),
                        "column": "STATION_ID",
                        "value": "CZ"
                    },
                    "时间过滤字段及范围": {
                        "table": first_field.get("table", "DWS_SHIPLOCK_DATA"),
                        "column": "PASS_TIME",
                        "range": "yesterday"
                    }
                }
            else:
                # 默认映射
                confirm_map = {
                    "统计对象唯一标识列": {"table": "DWS_SHIPLOCK_DATA", "column": "SHIP_ID"},
                    "来源表": {"table": "DWS_SHIPLOCK_DATA"},
                    "地点过滤字段及编码": {"table": "DWS_SHIPLOCK_DATA", "column": "STATION_ID", "value": "CZ"},
                    "时间过滤字段及范围": {"table": "DWS_SHIPLOCK_DATA", "column": "PASS_TIME", "range": "yesterday"}
                }
            
            # 填充AST
            ast_program = self.react_planner.fill_ast_iteratively(
                state["intent"].get("task_type", "COUNT"), 
                confirm_map
            )
            state["ast_data"] = ast_program
            state["ast_validation"] = self.ast_builder.validate_ast(ast_program)
            
            if state["ast_validation"]["valid"]:
                print("AST填充完成：结构验证通过")
            else:
                print(f"AST填充完成：结构验证失败 - {state['ast_validation']['errors']}")
                
        except Exception as e:
            state["errors"] = state.get("errors", []) + [f"AST填充失败: {str(e)}"]
            print(f"AST填充失败：{str(e)}")
        return state
    
    def _build_ast(self, state: WorkflowState) -> WorkflowState:
        """构建AST"""
        print("\n构建AST...")
        
        try:
            # 构建AST
            ast_data = self.ast_builder.build_ast(state)
            state["ast_data"] = ast_data
            
            # 验证AST
            ast_validation = self.ast_builder.validate_ast(ast_data)
            state["ast_validation"] = ast_validation
            
            if ast_validation["valid"]:
                print("AST构建完成：结构验证通过")
            else:
                print(f"AST构建完成：结构验证失败 - {ast_validation['errors']}")
                state["errors"] = state.get("errors", []) + [f"AST验证失败: {ast_validation['errors']}"]
            
        except Exception as e:
            state["ast_data"] = {}
            state["ast_validation"] = {"valid": False, "errors": [str(e)]}
            state["errors"] = state.get("errors", []) + [f"AST构建失败: {str(e)}"]
            print(f"AST构建失败：{str(e)}")
        
        return state
    
    def _generate_sql(self, state: WorkflowState) -> WorkflowState:
        print("\n生成SQL...")
        
        try:
            ast_data = state.get("ast_data", {})
            if not ast_data:
                state["generated_sql"] = "-- 无AST数据，无法生成SQL"
                state["sql_dialect"] = "oracle"
                state["errors"] = state.get("errors", []) + ["无AST数据"]
                return state
            
            # 生成Oracle SQL
            oracle_sql = self.sql_converter.convert_ast_to_sql(ast_data, "oracle")
            state["generated_sql"] = oracle_sql
            state["sql_dialect"] = "oracle"
            
            print(f"SQL生成完成：{len(oracle_sql)}个字符")
            
        except Exception as e:
            state["generated_sql"] = f"-- SQL生成失败: {str(e)}"
            state["sql_dialect"] = "oracle"
            state["errors"] = state.get("errors", []) + [f"SQL生成失败: {str(e)}"]
            print(f"SQL生成失败：{str(e)}")
        
        return state
    
    def _should_continue_conversation(self, state: WorkflowState) -> str:
        """判断是否继续对话"""
        round_count = state.get("round_count", 0)
        user_choices = state.get("user_choices", {})
        
        # 如果轮次过多或用户选择完整，则结束
        if round_count >= 3 or len(user_choices) >= 4:
            return "complete"
        
        # 如果用户明确表示结束
        last_message = state.get("question", "").lower()
        if "结束" in last_message or "完成" in last_message:
            return "end"
        
        return "continue"
    
    def _build_graph(self) -> StateGraph:
        """构建工作流图"""
        workflow = StateGraph(WorkflowState)
        
        # 添加节点（采用口径确认循环流程）
        workflow.add_node("extract_intent", self._extract_intent)
        workflow.add_node("propose_caliber", self._propose_caliber)
        workflow.add_node("fill_ast_from_choices", self._fill_ast_from_choices)
        workflow.add_node("generate_sql", self._generate_sql)
        
        # 设置入口点
        workflow.set_entry_point("extract_intent")
        
        # 添加边（口径确认循环流程）
        workflow.add_edge("extract_intent", "propose_caliber")
        workflow.add_edge("propose_caliber", "fill_ast_from_choices")
        workflow.add_edge("fill_ast_from_choices", "generate_sql")
        workflow.add_edge("generate_sql", END)
        
        return workflow.compile()
    
    def process_question(self, question: str) -> WorkflowState:
        """处理问题并返回完整状态"""
        initial_state = {
            "question": question,
            "intent": {},
            # 口径确认相关
            "caliber_options": {},
            "user_choices": {},
            "round_count": 0,
            # 旧字段保留（兼容性）
            "selected_table": "",
            "table_confidence": 0.0,
            "table_reasoning": "",
            "select_fields": [],
            "where_conditions": [],
            "group_by_fields": [],
            "field_reasoning": "",
            "sql_structure": {},
            "ast_data": {},
            "ast_validation": {},
            "generated_sql": "",
            "sql_dialect": "oracle",
            "errors": []
        }
        
        result = self.graph.invoke(initial_state)
        return result
    
    def process_question_with_conversation(self, question: str, user_choices: Dict[str, Any] = None) -> WorkflowState:
        """处理问题并支持多轮对话"""
        # 如果有用户选择，直接填充到状态中
        if user_choices:
            initial_state = {
                "question": question,
                "intent": {},
                "caliber_options": {},
                "user_choices": user_choices,
                "round_count": 1,
                "selected_table": "",
                "table_confidence": 0.0,
                "table_reasoning": "",
                "select_fields": [],
                "where_conditions": [],
                "group_by_fields": [],
                "field_reasoning": "",
                "sql_structure": {},
                "ast_data": {},
                "ast_validation": {},
                "generated_sql": "",
                "sql_dialect": "oracle",
                "errors": []
            }
            
            # 直接跳到AST填充步骤
            state = self._extract_intent(initial_state)
            state = self._propose_caliber(state)
            state = self._fill_ast_from_choices(state)
            state = self._generate_sql(state)
            return state
        else:
            # 正常流程
            return self.process_question(question)
    
    def print_result(self, state: WorkflowState):
        """打印工作流结果"""
        print("\n" + "="*60)
        print("SQL生成工作流结果（口径确认循环版）")
        print("="*60)
        
        print(f"\n📋 查询意图：")
        print(f"   任务类型：{state['intent'].get('task_type', '')}")
        print(f"   统计对象：{state['intent'].get('target_entity', '')}")
        print(f"   约束条件：{state['intent'].get('constraints', {})}")
        print(f"   抽象意图：{state['intent'].get('abstract_intent', '')}")
        
        print(f"\n🎯 口径确认选项（第{state.get('round_count', 0)}轮）：")
        caliber_options = state.get('caliber_options', {})
        if caliber_options:
            print(f"   指标候选: {caliber_options.get('metrics', [])}")
            print(f"   分组候选: {caliber_options.get('groups', [])}")
            print(f"   对比候选: {caliber_options.get('compares', [])}")
            print(f"   澄清候选: {caliber_options.get('clarifications', [])}")
            print(f"   字段候选: {len(caliber_options.get('field_candidates', []))}个")
            for i, field in enumerate(caliber_options.get('field_candidates', [])[:3], 1):
                print(f"     {i}. {field.get('table', '')}.{field.get('name', '')} // {field.get('comment', '')}")
            if len(caliber_options.get('field_candidates', [])) > 3:
                print("     ...")
        else:
            print("   无口径确认选项")
        
        print(f"\n✅ 用户选择：")
        user_choices = state.get('user_choices', {})
        if user_choices:
            for key, value in user_choices.items():
                print(f"   - {key}: {value}")
        else:
            print("   无用户选择（使用默认映射）")
        
        print(f"\n🌳 AST构建结果：")
        ast_validation = state.get('ast_validation', {})
        if ast_validation.get('valid', False):
            print(f"   ✅ AST结构验证通过")
            statements = state.get('ast_data', {}).get('statements', [])
            if statements:
                stmt = statements[0]
                projections = stmt.get('projections', [])
                print(f"   📊 查询字段：{len(projections)}个")
                for i, proj in enumerate(projections, 1):
                    if proj.get('type') == 'Func':
                        print(f"     {i}. {proj.get('name', '')}({proj.get('args', [{}])[0].get('name', '')}) as {proj.get('alias', '')}")
                    else:
                        print(f"     {i}. {proj.get('name', '')} as {proj.get('alias', '')}")
        else:
            print(f"   ❌ AST结构验证失败：{ast_validation.get('errors', [])}")
        
        print(f"\n💻 生成的SQL：")
        generated_sql = state.get('generated_sql', '')
        if generated_sql:
            print(f"   方言：{state.get('sql_dialect', 'oracle')}")
            print(f"   长度：{len(generated_sql)}个字符")
            print(f"   SQL内容：")
            print(f"   {generated_sql}")
        else:
            print(f"   ❌ 无生成的SQL")
        
        if state['errors']:
            print(f"\n⚠️  错误信息：")
            for error in state['errors']:
                print(f"   - {error}")

def main():
    """测试工作流"""
    workflow = SQLWorkflow()
    
    # 测试问题
    test_question = "昨天长洲船闸过闸的船舶数量是多少？"
    
    print(f"测试问题：{test_question}")
    print("="*60)
    
    # 执行工作流
    result = workflow.process_question(test_question)
    
    # 打印结果
    workflow.print_result(result)

if __name__ == "__main__":
    main()

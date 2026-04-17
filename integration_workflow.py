#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
integration_workflow.py —— 集成工作流

集成所有组件形成完整的渐进式SQL生成工作流，通过大模型与用户真实交互确认字段。
"""

import json
import time
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from langchain_ollama import ChatOllama

from intent_parser import IntentParser
from field_matcher import FieldMatcher
from confirmation_manager import ConfirmationManager, ConfirmationItem, ConfirmationType, ConfirmationStatus
from ast_template_engine import ASTTemplateEngine
from dm_conn import fetch_dm_schema
from schema_data import set_schema_info

@dataclass
class WorkflowSession:
    """工作流会话"""
    session_id: str
    original_question: str
    intent_result: Dict[str, Any]
    field_matches: List[Any]
    confirmation_session_id: str
    ast_query_id: str
    current_round: int = 1
    max_rounds: int = 5
    status: str = "active"  # active, completed, cancelled, error
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    generated_sql: str = ""
    final_ast: Optional[Dict[str, Any]] = None

class IntegrationWorkflow:
    """集成工作流"""
    
    def __init__(self, model_name: str = "qwen2.5:32b", max_rounds: int = 5, export_dir: str = "./"):
        """
        初始化集成工作流
        
        Args:
            model_name: 模型名称
            max_rounds: 最大确认轮次
        """
        self.model_name = model_name
        self.llm = ChatOllama(model=model_name, temperature=0.1)
        self.max_rounds = max_rounds
        self.export_dir = str(Path(export_dir))
        try:
            Path(self.export_dir).mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        
        # 初始化组件
        self.intent_parser = IntentParser(model_name)
        self.field_matcher = FieldMatcher(model_name)
        self.confirmation_manager = ConfirmationManager(max_rounds)
        self.ast_engine = ASTTemplateEngine()
        
        # 会话管理
        self.active_sessions: Dict[str, WorkflowSession] = {}
        self.session_counter = 0
    
    def _call_ollama(self, prompt: str, stream: bool = True) -> str:
        """调用ChatOllama模型"""
        try:
            if stream:
                response = ""
                for chunk in self.llm.stream(prompt):
                    content = chunk.content
                    print(content, end='', flush=True)
                    response += content
                print()
                return response
            else:
                res = self.llm.invoke(prompt)
                return res.content
        except Exception as e:
            raise Exception(f"调用ChatOllama失败: {e}")
    
    def start_workflow(self, question: str) -> str:
        """
        启动工作流
        
        Args:
            question: 用户问题
            
        Returns:
            会话ID
        """
        # 创建会话ID
        self.session_counter += 1
        session_id = f"workflow_{self.session_counter}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        try:
            # 0. 实时拉取达梦 schema 并注入（可按需改成参数化调用）
            try:
                dm_schema = fetch_dm_schema(
                    host_port="192.168.112.71:5236",
                    user="ZH_AI",
                    password="REDACTED",
                    schemas=["ZH_ADS","ZH_DWS"],
                    target_tables=[
                        "ZH_ADS.ADS_HYDROLOGICAL_REAL_TIME_DATA",
                        "ZH_DWS.DWS_SHIPLOCK_DATA",
                        "ZH_DWS.DWS_SHIPLOCK_MIN_WATER_DEEPTH_CZ",
                        "ZH_DWS.DWS_SHIPLOCK_WAIT_INFO_STAT"
                    ]
                )
                set_schema_info(dm_schema)
                print(f"✅ 已加载达梦schema：{len(dm_schema.get('tables', []))}张表")
            except Exception as e:
                print(f"❌ 达梦schema拉取失败，将继续使用本地schema：{e}")

            # 1. 解析意图
            print("🔍 步骤1：解析用户意图...")
            print("🤖 大模型正在分析问题...")
            intent_result = self.intent_parser.parse_intent(question)
            print("\n✅ 意图解析完成")
            
            # 2. 字段匹配
            print("🎯 步骤2：进行字段语义匹配...")
            print("🤖 大模型正在匹配字段...")
            field_matches = self.field_matcher.match_metrics_to_fields(intent_result)
            print("\n✅ 字段匹配完成")
            
            # 3. 创建确认会话
            print("📋 步骤3：创建确认会话...")
            confirmation_session_id = self.confirmation_manager.create_session(
                question, intent_result, field_matches
            )
            
            # 创建确认项
            self.confirmation_manager.create_field_match_confirmations(
                confirmation_session_id, field_matches
            )
            self.confirmation_manager.create_aggregation_confirmations(
                confirmation_session_id, field_matches
            )
            self.confirmation_manager.create_time_condition_confirmations(
                confirmation_session_id, intent_result
            )
            self.confirmation_manager.create_group_by_confirmations(
                confirmation_session_id, intent_result
            )
            print("✅ 确认会话创建完成")
            
            # 4. 初始化AST
            print("🔧 步骤4：初始化AST模板...")
            ast_query_id = self.ast_engine.initialize_query(intent_result, field_matches)
            print("✅ AST初始化完成")
            
            # 5. 创建工作流会话
            workflow_session = WorkflowSession(
                session_id=session_id,
                original_question=question,
                intent_result=intent_result,
                field_matches=field_matches,
                confirmation_session_id=confirmation_session_id,
                ast_query_id=ast_query_id
            )
            
            self.active_sessions[session_id] = workflow_session
            
            print(f"✅ 工作流启动成功，会话ID：{session_id}")
            return session_id
            
        except Exception as e:
            print(f"❌ 工作流启动失败：{e}")
            return ""
    
    def run_interactive_confirmation(self, session_id: str) -> bool:
        """
        运行交互式确认流程
        
        Args:
            session_id: 会话ID
            
        Returns:
            是否成功完成
        """
        if session_id not in self.active_sessions:
            print(f"❌ 会话不存在：{session_id}")
            return False
        
        session = self.active_sessions[session_id]
        
        try:
            print(f"\n{'='*80}")
            print(f"🚀 开始交互式确认流程 - 会话：{session_id}")
            print(f"{'='*80}")
            
            # 获取待确认的确认项
            pending_items = self.confirmation_manager.get_pending_confirmations(
                session.confirmation_session_id
            )
            
            if not pending_items:
                print("✅ 没有待确认的项，工作流完成")
                return self._complete_workflow(session_id)
            
            # 逐项进行交互式确认
            for i, item in enumerate(pending_items, 1):
                print(f"\n📋 确认项 {i}/{len(pending_items)}：{item.title}")
                print(f"📝 描述：{item.description}")
                
                # 显示选项
                print("\n📊 可用选项：")
                for j, option in enumerate(item.options):
                    marker = "👉" if j == item.default_selection else "  "
                    if isinstance(option, dict):
                        # 格式化字段选项显示
                        field_name = option.get('field_name', '')
                        table_name = option.get('table_name', '')
                        field_category = option.get('field_category', '关联字段')
                        relevance_score = option.get('relevance_score', 0.0)
                        business_relation = option.get('business_relation', '间接关联')
                        match_reason = option.get('match_reason', '')
                        
                        # 根据分类添加图标
                        category_icon = {
                            "核心字段": "🔥",
                            "辅助字段": "🔧", 
                            "关联字段": "🔗",
                            "计算字段": "🧮"
                        }.get(field_category, "📋")
                        
                        print(f"   {marker} {j}. {category_icon} {table_name}.{field_name}")
                        print(f"       分类：{field_category} | 相关性：{relevance_score:.2f} | 关系：{business_relation}")
                        print(f"       原因：{match_reason}")
                        if option.get('aggregation_type'):
                            print(f"       聚合：{option['aggregation_type']}")
                    else:
                        print(f"   {marker} {j}. {option.get('description', str(option))}")
                
                # 使用大模型进行交互式确认
                print("🤖 大模型正在分析选项...")
                user_response = self._interactive_confirmation_with_llm(
                    session, item, i, len(pending_items)
                )
                
                if user_response is None:
                    print("❌ 用户取消确认，工作流终止")
                    return False
                
                # 处理用户响应
                success = self.confirmation_manager.process_user_response(
                    session.confirmation_session_id,
                    item.id,
                    user_response["selected_option"],
                    user_response.get("feedback", "")
                )
                
                if success:
                    print(f"\n✅ 确认项 {item.title} 处理成功")
                    
                    # 更新AST
                    self._update_ast_from_confirmation(session, item)
                    self.ast_engine.export_ast()
                    
                    # 显示当前SQL
                    current_sql = self.ast_engine.generate_sql()
                    if current_sql:
                        print(f"\n🔧 当前生成的SQL：")
                        print(f"{'─'*60}")
                        print(current_sql)
                        print(f"{'─'*60}")
                else:
                    print(f"\n❌ 确认项 {item.title} 处理失败")
                    return False
            
            # 完成工作流
            return self._complete_workflow(session_id)
            
        except Exception as e:
            print(f"❌ 交互式确认失败：{e}")
            session.status = "error"
            return False

    # ----------------------------
    # 三轮编排：round1/round2/round3
    # ----------------------------
    def run_three_rounds(self, session_id: str) -> bool:
        """最小编排：三轮联想-补充-定稿"""
        ok = self.round_one(session_id)
        if not ok:
            return False
        ok = self.round_two(session_id)
        if not ok:
            return False
        return self.round_three(session_id)

    def round_one(self, session_id: str) -> bool:
        if session_id not in self.active_sessions:
            return False
        session = self.active_sessions[session_id]
        # 创建第一轮确认项：主要字段/时间/分组 + 联想字段(1-5)
        self.confirmation_manager.create_field_match_confirmations(session.confirmation_session_id, session.field_matches)
        self.confirmation_manager.create_time_condition_confirmations(session.confirmation_session_id, session.intent_result)
        self.confirmation_manager.create_group_by_confirmations(session.confirmation_session_id, session.intent_result)
        self.confirmation_manager.create_associative_field_confirmations(session.confirmation_session_id, session.field_matches, max_items=5)
        return self.run_interactive_confirmation(session_id)

    def round_two(self, session_id: str) -> bool:
        if session_id not in self.active_sessions:
            return False
        session = self.active_sessions[session_id]
        # 第二轮：针对未选中的联想字段继续创建确认项（同方法，交给用户二次挑选）
        self.confirmation_manager.create_associative_field_confirmations(session.confirmation_session_id, session.field_matches, max_items=5)
        return self.run_interactive_confirmation(session_id)

    def round_three(self, session_id: str) -> bool:
        # 第三轮：直接完成工作流并导出
        return self._complete_workflow(session_id)
    
    def _interactive_confirmation_with_llm(self, session: WorkflowSession, 
                                        item: ConfirmationItem, 
                                        current_index: int, 
                                        total_items: int) -> Optional[Dict[str, Any]]:
        """
        使用大模型进行交互式确认
        
        Args:
            session: 工作流会话
            item: 确认项
            current_index: 当前项索引
            total_items: 总项数
            
        Returns:
            用户响应或None（取消）
        """
        # 构建交互式确认提示词
        prompt = self._build_interactive_prompt(session, item, current_index, total_items)
        
        try:
            # 调用大模型（流式输出）
            print("💭 大模型思考中...")
            response = self._call_ollama(prompt, stream=True)
            
            # 解析响应
            user_response = self._parse_llm_response(response, item)
            
            if user_response:
                print(f"\n🤖 大模型建议：选择选项 {user_response['selected_option']}")
                if user_response.get("feedback"):
                    print(f"💭 反馈：{user_response['feedback']}")
                
                return user_response
            else:
                print("\n❌ 无法解析大模型响应，使用默认选择")
                return {
                    "selected_option": item.default_selection or 0,
                    "feedback": "使用默认选择"
                }
                
        except Exception as e:
            print(f"❌ 大模型交互失败：{e}")
            print("🔄 使用默认选择")
            return {
                "selected_option": item.default_selection or 0,
                "feedback": "大模型交互失败，使用默认选择"
            }
    
    def _build_interactive_prompt(self, session: WorkflowSession, 
                                item: ConfirmationItem, 
                                current_index: int, 
                                total_items: int) -> str:
        """构建交互式确认提示词"""
        return f"""
你是一个专业的SQL查询助手，正在帮助用户确认查询字段。

用户原始问题：{session.original_question}

当前确认项 ({current_index}/{total_items})：
- 标题：{item.title}
- 描述：{item.description}

可用选项：
{self._format_options_for_llm(item.options)}

请根据用户的问题和上下文，选择最合适的选项。请按照以下JSON格式返回：

{{
    "selected_option": 0,
    "feedback": "选择原因说明",
    "confidence": 0.95
}}

选择规则：
1. 优先选择与用户问题最相关的选项
2. 考虑字段的业务含义和数据类型
3. 考虑查询的完整性和准确性
4. 如果多个选项都合适，选择相关性最高的
5. 如果都不合适，选择最接近的选项

请直接返回JSON，不要包含其他内容。
"""
    
    def _format_options_for_llm(self, options: List[Dict[str, Any]]) -> str:
        """格式化选项供大模型使用"""
        formatted = ""
        for i, option in enumerate(options):
            if isinstance(option, dict):
                # 格式化字段选项
                field_name = option.get('field_name', '')
                table_name = option.get('table_name', '')
                field_category = option.get('field_category', '关联字段')
                relevance_score = option.get('relevance_score', 0.0)
                business_relation = option.get('business_relation', '间接关联')
                match_reason = option.get('match_reason', '')
                aggregation_type = option.get('aggregation_type', '')
                
                formatted += f"{i}. {table_name}.{field_name}\n"
                formatted += f"   分类：{field_category} | 相关性：{relevance_score:.2f} | 关系：{business_relation}\n"
                formatted += f"   原因：{match_reason}\n"
                if aggregation_type:
                    formatted += f"   聚合：{aggregation_type}\n"
                formatted += "\n"
            else:
                formatted += f"{i}. {option.get('description', str(option))}\n"
        return formatted
    
    def _parse_llm_response(self, response: str, item: ConfirmationItem) -> Optional[Dict[str, Any]]:
        """解析大模型响应"""
        try:
            # 尝试解析JSON
            result = json.loads(response.strip())
            
            selected_option = result.get("selected_option", 0)
            feedback = result.get("feedback", "")
            confidence = result.get("confidence", 0.5)
            
            # 验证选项索引
            if 0 <= selected_option < len(item.options):
                return {
                    "selected_option": selected_option,
                    "feedback": feedback,
                    "confidence": confidence
                }
            else:
                return None
                
        except json.JSONDecodeError:
            # 如果JSON解析失败，尝试提取数字
            import re
            numbers = re.findall(r'\d+', response)
            if numbers:
                selected_option = int(numbers[0])
                if 0 <= selected_option < len(item.options):
                    return {
                        "selected_option": selected_option,
                        "feedback": "从文本中提取的选择",
                        "confidence": 0.3
                    }
            return None
    
    def _update_ast_from_confirmation(self, session: WorkflowSession, item: ConfirmationItem):
        """根据确认项更新AST"""
        try:
            # 更新AST
            success = self.ast_engine.update_ast_on_confirmation(item)
            
            if success:
                print(f"✅ AST更新成功：{item.title}")
            else:
                print(f"❌ AST更新失败：{item.title}")
                
        except Exception as e:
            print(f"❌ AST更新异常：{e}")
    
    def _complete_workflow(self, session_id: str) -> bool:
        """
        完成工作流
        
        Args:
            session_id: 会话ID
            
        Returns:
            是否成功完成
        """
        if session_id not in self.active_sessions:
            return False
        
        session = self.active_sessions[session_id]
        
        try:
            # 添加必要的表关系
            self._add_necessary_table_relations(session)
            
            # 生成最终SQL
            final_sql = self.ast_engine.generate_sql()
            session.generated_sql = final_sql
            
            # 导出最终AST
            final_ast = self.ast_engine.export_ast()
            session.final_ast = final_ast

            # 写入文件（基于会话ID区分文件名）
            try:
                ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                base = f"{session_id}_{ts}"
                ast_path = Path(self.export_dir) / f"{base}.ast.json"
                sql_path = Path(self.export_dir) / f"{base}.sql"
                # 写 AST
                with ast_path.open('w', encoding='utf-8') as f:
                    json.dump(final_ast, f, ensure_ascii=False, indent=2)
                # 写 SQL（若为空也输出占位注释）
                with sql_path.open('w', encoding='utf-8') as f:
                    f.write(final_sql.strip() or "-- SQL is empty")
                print(f"\n📤 已导出 AST 到：{ast_path}")
                print(f"📤 已导出 SQL 到：{sql_path}")
            except Exception as e:
                print(f"❌ 导出文件失败：{e}")
            
            # 完成确认会话
            self.confirmation_manager.complete_session(session.confirmation_session_id)
            
            # 更新会话状态
            session.status = "completed"
            session.completed_at = datetime.now()
            
            print(f"\n{'='*80}")
            print("🎉 工作流完成！")
            print(f"{'='*80}")
            print(f"📊 会话ID：{session_id}")
            print(f"📝 原始问题：{session.original_question}")
            print(f"🔧 生成的SQL：\n{session.generated_sql}")
            print(f"📈 确认轮次：{session.current_round}")
            
            
            return True
            
        except Exception as e:
            print(f"❌ 完成工作流失败：{e}")
            session.status = "error"
            return False
    
    def _add_necessary_table_relations(self, session: WorkflowSession):
        """添加必要的表关系"""
        # 根据字段匹配结果添加表关系
        for field_match in session.field_matches:
            for matched_field in field_match.matched_fields:
                table_name = matched_field.table_name
                if table_name:
                    self.ast_engine.add_table_relation(table_name, table_name.split(".")[-1])
    
    def get_workflow_status(self, session_id: str) -> Dict[str, Any]:
        """获取工作流状态"""
        if session_id not in self.active_sessions:
            return {"error": "会话不存在"}
        
        session = self.active_sessions[session_id]
        confirmation_status = self.confirmation_manager.get_session_status(
            session.confirmation_session_id
        )
        ast_status = self.ast_engine.get_ast_status()
        
        return {
            "session_id": session_id,
            "status": session.status,
            "original_question": session.original_question,
            "current_round": session.current_round,
            "max_rounds": session.max_rounds,
            "created_at": session.created_at.isoformat(),
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
            "confirmation_status": confirmation_status,
            "ast_status": ast_status,
            "generated_sql": session.generated_sql,
            "has_final_ast": session.final_ast is not None
        }
    
    def get_workflow_summary(self, session_id: str) -> Dict[str, Any]:
        """获取工作流摘要"""
        if session_id not in self.active_sessions:
            return {"error": "会话不存在"}
        
        session = self.active_sessions[session_id]
        confirmation_summary = self.confirmation_manager.get_session_summary(
            session.confirmation_session_id
        )
        
        return {
            "session_id": session_id,
            "status": session.status,
            "original_question": session.original_question,
            "total_rounds": session.current_round,
            "created_at": session.created_at.isoformat(),
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
            "confirmation_summary": confirmation_summary,
            "generated_sql": session.generated_sql,
            "sql_length": len(session.generated_sql) if session.generated_sql else 0
        }
    
    def cancel_workflow(self, session_id: str) -> bool:
        """取消工作流"""
        if session_id not in self.active_sessions:
            return False
        
        session = self.active_sessions[session_id]
        session.status = "cancelled"
        session.completed_at = datetime.now()
        
        # 取消确认会话
        self.confirmation_manager.cancel_session(session.confirmation_session_id)
        
        print(f"❌ 工作流已取消：{session_id}")
        return True

def main():
    """测试集成工作流"""
    print("="*80)
    print("🚀 集成工作流测试")
    print("="*80)
    
    # 创建集成工作流
    workflow = IntegrationWorkflow(max_rounds=3)
    
    # 测试问题
    test_questions = [
        "请对比2023和2024年Q3长洲船闸的过闸艘次",
        "分析2024年各月份长洲船闸的货物吞吐量趋势",
        "统计2024年Q1长洲船闸的过闸艘次和货物吨位"
    ]
    
    for i, question in enumerate(test_questions, 1):
        print(f"\n{'='*80}")
        print(f"🧪 测试问题 {i}：{question}")
        print(f"{'='*80}")
        
        # 启动工作流
        session_id = workflow.start_workflow(question)
        
        if session_id:
            print(f"✅ 工作流启动成功，会话ID：{session_id}")
            
            # 运行交互式确认
            success = workflow.run_interactive_confirmation(session_id)
            
            if success:
                print(f"🎉 工作流完成：{session_id}")
                
                # 显示工作流状态
                status = workflow.get_workflow_status(session_id)
                print(f"\n📊 工作流状态：")
                print(json.dumps(status, ensure_ascii=False, indent=2))
            else:
                print(f"❌ 工作流失败：{session_id}")
        else:
            print(f"❌ 工作流启动失败")
        
        print(f"\n{'='*80}")

if __name__ == "__main__":
    main()

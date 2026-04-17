#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
confirmation_manager.py —— 用户确认管理器

管理多轮确认流程，收集用户反馈，控制迭代次数和终止条件。
"""

from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import json
from datetime import datetime

class ConfirmationStatus(Enum):
    """确认状态枚举"""
    PENDING = "pending"          # 等待确认
    CONFIRMED = "confirmed"      # 已确认
    REJECTED = "rejected"        # 已拒绝
    MODIFIED = "modified"        # 已修改
    SKIPPED = "skipped"          # 已跳过

class ConfirmationType(Enum):
    """确认类型枚举"""
    FIELD_MATCH = "field_match"      # 字段匹配确认
    AGGREGATION = "aggregation"      # 聚合方式确认
    TIME_CONDITION = "time_condition"  # 时间条件确认
    GROUP_BY = "group_by"            # 分组字段确认
    FINAL_SQL = "final_sql"          # 最终SQL确认
    ASSOCIATIVE_FIELDS = "associative_fields"  # 联想字段确认

@dataclass
class ConfirmationItem:
    """确认项"""
    id: str
    type: ConfirmationType
    title: str
    description: str
    options: List[Dict[str, Any]]
    default_selection: Optional[int] = None
    status: ConfirmationStatus = ConfirmationStatus.PENDING
    user_feedback: Optional[str] = None
    selected_option: Optional[int] = None
    created_at: datetime = field(default_factory=datetime.now)
    confirmed_at: Optional[datetime] = None

@dataclass
class ConfirmationSession:
    """确认会话"""
    session_id: str
    original_question: str
    intent_result: Dict[str, Any]
    field_matches: List[Any]  # MetricMatch列表
    confirmation_items: List[ConfirmationItem] = field(default_factory=list)
    current_round: int = 1
    max_rounds: int = 5
    status: str = "active"  # active, completed, cancelled
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None

class ConfirmationManager:
    """用户确认管理器"""
    
    def __init__(self, max_rounds: int = 5):
        """
        初始化确认管理器
        
        Args:
            max_rounds: 最大确认轮次
        """
        self.max_rounds = max_rounds
        self.active_sessions: Dict[str, ConfirmationSession] = {}
        self.session_counter = 0
    
    def create_session(self, question: str, intent_result: Dict[str, Any], 
                      field_matches: List[Any]) -> str:
        """
        创建新的确认会话
        
        Args:
            question: 原始问题
            intent_result: 意图解析结果
            field_matches: 字段匹配结果
            
        Returns:
            会话ID
        """
        self.session_counter += 1
        session_id = f"session_{self.session_counter}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        session = ConfirmationSession(
            session_id=session_id,
            original_question=question,
            intent_result=intent_result,
            field_matches=field_matches,
            max_rounds=self.max_rounds
        )
        
        self.active_sessions[session_id] = session
        return session_id
    
    def create_field_match_confirmations(self, session_id: str, field_matches: List[Any]) -> List[ConfirmationItem]:
        """
        创建字段匹配确认项
        
        Args:
            session_id: 会话ID
            field_matches: 字段匹配结果
            
        Returns:
            确认项列表
        """
        if session_id not in self.active_sessions:
            return []
        
        session = self.active_sessions[session_id]
        confirmation_items = []
        
        for i, metric_match in enumerate(field_matches):
            item_id = f"field_match_{i}_{metric_match.metric_name}"
            
            # 构建选项
            options = []
            for j, field_match in enumerate(metric_match.matched_fields):
                option = {
                    "index": j,
                    "table_name": field_match.table_name,
                    "field_name": field_match.field_name,
                    "field_type": field_match.field_type,
                    "field_comment": field_match.field_comment,
                    "relevance_score": field_match.relevance_score,
                    "match_reason": field_match.match_reason,
                    "aggregation_type": field_match.aggregation_type
                }
                options.append(option)
            
            # 创建确认项
            item = ConfirmationItem(
                id=item_id,
                type=ConfirmationType.FIELD_MATCH,
                title=f"字段匹配确认：{metric_match.metric_name}",
                description=f"请为指标 '{metric_match.metric_name}' 选择最合适的数据库字段",
                options=options,
                default_selection=0 if options else None
            )
            
            confirmation_items.append(item)
        
        session.confirmation_items.extend(confirmation_items)
        return confirmation_items
    
    def create_aggregation_confirmations(self, session_id: str, field_matches: List[Any]) -> List[ConfirmationItem]:
        """
        创建聚合方式确认项
        
        Args:
            session_id: 会话ID
            field_matches: 字段匹配结果
            
        Returns:
            确认项列表
        """
        if session_id not in self.active_sessions:
            return []
        
        session = self.active_sessions[session_id]
        confirmation_items = []
        
        for i, metric_match in enumerate(field_matches):
            if not metric_match.matched_fields:
                continue
                
            item_id = f"aggregation_{i}_{metric_match.metric_name}"
            
            # 构建聚合选项
            options = [
                {"index": 0, "type": "COUNT", "description": "计数（适用于过闸艘次等）"},
                {"index": 1, "type": "SUM", "description": "求和（适用于货物吨位等）"},
                {"index": 2, "type": "AVG", "description": "平均值（适用于平均指标）"},
                {"index": 3, "type": "MAX", "description": "最大值"},
                {"index": 4, "type": "MIN", "description": "最小值"}
            ]
            
            # 根据建议的聚合方式设置默认选择
            default_selection = 0
            if metric_match.suggested_aggregation:
                for j, option in enumerate(options):
                    if option["type"] == metric_match.suggested_aggregation:
                        default_selection = j
                        break
            
            item = ConfirmationItem(
                id=item_id,
                type=ConfirmationType.AGGREGATION,
                title=f"聚合方式确认：{metric_match.metric_name}",
                description=f"请为指标 '{metric_match.metric_name}' 选择聚合方式",
                options=options,
                default_selection=default_selection
            )
            
            confirmation_items.append(item)
        
        session.confirmation_items.extend(confirmation_items)
        return confirmation_items
    
    def create_time_condition_confirmations(self, session_id: str, intent_result: Dict[str, Any]) -> List[ConfirmationItem]:
        """
        创建时间条件确认项
        
        Args:
            session_id: 会话ID
            intent_result: 意图解析结果
            
        Returns:
            确认项列表
        """
        if session_id not in self.active_sessions:
            return []
        
        session = self.active_sessions[session_id]
        confirmation_items = []
        
        time_conditions = intent_result.get("time_conditions", {})
        years = time_conditions.get("years", [])
        quarters = time_conditions.get("quarters", [])
        months = time_conditions.get("months", [])
        
        if years or quarters or months:
            item_id = "time_condition_1"
            
            # 构建时间条件选项
            options = []
            if years:
                options.append({
                    "index": 0,
                    "type": "years",
                    "values": years,
                    "description": f"年份：{', '.join(map(str, years))}"
                })
            if quarters:
                options.append({
                    "index": 1,
                    "type": "quarters", 
                    "values": quarters,
                    "description": f"季度：{', '.join(quarters)}"
                })
            if months:
                options.append({
                    "index": 2,
                    "type": "months",
                    "values": months,
                    "description": f"月份：{', '.join(map(str, months))}"
                })
            
            item = ConfirmationItem(
                id=item_id,
                type=ConfirmationType.TIME_CONDITION,
                title="时间条件确认",
                description="请确认时间筛选条件",
                options=options,
                default_selection=0
            )
            
            confirmation_items.append(item)
        
        session.confirmation_items.extend(confirmation_items)
        return confirmation_items
    
    def create_group_by_confirmations(self, session_id: str, intent_result: Dict[str, Any]) -> List[ConfirmationItem]:
        """
        创建分组字段确认项
        
        Args:
            session_id: 会话ID
            intent_result: 意图解析结果
            
        Returns:
            确认项列表
        """
        if session_id not in self.active_sessions:
            return []
        
        session = self.active_sessions[session_id]
        confirmation_items = []
        
        group_by = intent_result.get("group_by", [])
        if group_by:
            item_id = "group_by_1"
            
            # 构建分组选项
            options = []
            for i, group_field in enumerate(group_by):
                options.append({
                    "index": i,
                    "field": group_field,
                    "description": f"按{group_field}分组"
                })
            
            item = ConfirmationItem(
                id=item_id,
                type=ConfirmationType.GROUP_BY,
                title="分组字段确认",
                description="请确认分组字段",
                options=options,
                default_selection=0
            )
            
            confirmation_items.append(item)
        
        session.confirmation_items.extend(confirmation_items)
        return confirmation_items

    def create_associative_field_confirmations(self, session_id: str, field_matches: List[Any], max_items: int = 5) -> List[ConfirmationItem]:
        """
        创建联想字段确认项（从每个指标的 associative_fields 中提取，最多1-5个）
        """
        if session_id not in self.active_sessions:
            return []
        session = self.active_sessions[session_id]
        confirmation_items: List[ConfirmationItem] = []

        for i, metric_match in enumerate(field_matches):
            assoc = getattr(metric_match, 'associative_fields', None)
            if not assoc:
                continue

            # 取前 max_items 个
            options = []
            for j, field in enumerate(assoc[:max_items]):
                options.append({
                    "index": j,
                    "table_name": field.table_name,
                    "field_name": field.field_name,
                    "field_type": field.field_type,
                    "field_comment": field.field_comment,
                    "relevance_score": field.relevance_score,
                    "match_reason": field.match_reason,
                    "aggregation_type": field.aggregation_type,
                    "field_category": getattr(field, 'field_category', '联想字段'),
                    "business_relation": getattr(field, 'business_relation', '间接关联')
                })

            if not options:
                continue

            item_id = f"assoc_fields_{i}_{metric_match.metric_name}"
            item = ConfirmationItem(
                id=item_id,
                type=ConfirmationType.ASSOCIATIVE_FIELDS,
                title=f"联想字段确认：{metric_match.metric_name}",
                description="请选择问题中未提及但语义相关、需要补充体现的业务字段（1-5个）",
                options=options,
                default_selection=0
            )
            confirmation_items.append(item)

        session.confirmation_items.extend(confirmation_items)
        return confirmation_items
    
    def process_user_response(self, session_id: str, item_id: str, 
                            selected_option: int, feedback: Optional[str] = None) -> bool:
        """
        处理用户响应
        
        Args:
            session_id: 会话ID
            item_id: 确认项ID
            selected_option: 选择的选项索引
            feedback: 用户反馈
            
        Returns:
            是否处理成功
        """
        if session_id not in self.active_sessions:
            return False
        
        session = self.active_sessions[session_id]
        
        # 查找确认项
        item = None
        for conf_item in session.confirmation_items:
            if conf_item.id == item_id:
                item = conf_item
                break
        
        if not item:
            return False
        
        # 更新确认项状态
        item.selected_option = selected_option
        item.user_feedback = feedback
        item.status = ConfirmationStatus.CONFIRMED
        item.confirmed_at = datetime.now()
        
        return True
    
    def get_pending_confirmations(self, session_id: str) -> List[ConfirmationItem]:
        """
        获取待确认的确认项
        
        Args:
            session_id: 会话ID
            
        Returns:
            待确认的确认项列表
        """
        if session_id not in self.active_sessions:
            return []
        
        session = self.active_sessions[session_id]
        return [item for item in session.confirmation_items if item.status == ConfirmationStatus.PENDING]
    
    def get_session_status(self, session_id: str) -> Dict[str, Any]:
        """
        获取会话状态
        
        Args:
            session_id: 会话ID
            
        Returns:
            会话状态信息
        """
        if session_id not in self.active_sessions:
            return {"error": "会话不存在"}
        
        session = self.active_sessions[session_id]
        
        total_items = len(session.confirmation_items)
        confirmed_items = len([item for item in session.confirmation_items if item.status == ConfirmationStatus.CONFIRMED])
        pending_items = len([item for item in session.confirmation_items if item.status == ConfirmationStatus.PENDING])
        
        return {
            "session_id": session_id,
            "status": session.status,
            "current_round": session.current_round,
            "max_rounds": session.max_rounds,
            "total_items": total_items,
            "confirmed_items": confirmed_items,
            "pending_items": pending_items,
            "progress": f"{confirmed_items}/{total_items}" if total_items > 0 else "0/0"
        }
    
    def format_confirmation_display(self, session_id: str) -> str:
        """
        格式化确认项显示
        
        Args:
            session_id: 会话ID
            
        Returns:
            格式化的显示文本
        """
        if session_id not in self.active_sessions:
            return "❌ 会话不存在"
        
        session = self.active_sessions[session_id]
        pending_items = self.get_pending_confirmations(session_id)
        
        if not pending_items:
            return "✅ 所有确认项已完成"
        
        display = f"📋 确认轮次 {session.current_round}/{session.max_rounds}\n"
        display += f"📊 进度：{self.get_session_status(session_id)['progress']}\n\n"
        
        for i, item in enumerate(pending_items, 1):
            display += f"🔍 {i}. {item.title}\n"
            display += f"   {item.description}\n\n"
            
            for j, option in enumerate(item.options):
                marker = "👉" if j == item.default_selection else "  "
                display += f"   {marker} {j}. {option.get('description', str(option))}\n"
            
            display += "\n" + "-" * 50 + "\n\n"
        
        return display.strip()
    
    def complete_session(self, session_id: str) -> bool:
        """
        完成会话
        
        Args:
            session_id: 会话ID
            
        Returns:
            是否完成成功
        """
        if session_id not in self.active_sessions:
            return False
        
        session = self.active_sessions[session_id]
        session.status = "completed"
        session.completed_at = datetime.now()
        
        return True
    
    def cancel_session(self, session_id: str) -> bool:
        """
        取消会话
        
        Args:
            session_id: 会话ID
            
        Returns:
            是否取消成功
        """
        if session_id not in self.active_sessions:
            return False
        
        session = self.active_sessions[session_id]
        session.status = "cancelled"
        session.completed_at = datetime.now()
        
        return True
    
    def get_session_summary(self, session_id: str) -> Dict[str, Any]:
        """
        获取会话摘要
        
        Args:
            session_id: 会话ID
            
        Returns:
            会话摘要信息
        """
        if session_id not in self.active_sessions:
            return {"error": "会话不存在"}
        
        session = self.active_sessions[session_id]
        
        # 统计各类型确认项
        type_counts = {}
        for item in session.confirmation_items:
            item_type = item.type.value
            if item_type not in type_counts:
                type_counts[item_type] = {"total": 0, "confirmed": 0}
            type_counts[item_type]["total"] += 1
            if item.status == ConfirmationStatus.CONFIRMED:
                type_counts[item_type]["confirmed"] += 1
        
        return {
            "session_id": session_id,
            "original_question": session.original_question,
            "status": session.status,
            "created_at": session.created_at.isoformat(),
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
            "type_counts": type_counts,
            "total_rounds": session.current_round
        }

def main():
    """测试确认管理器功能"""
    from intent_parser import IntentParser
    from field_matcher import FieldMatcher
    
    # 创建组件
    intent_parser = IntentParser()
    field_matcher = FieldMatcher()
    confirmation_manager = ConfirmationManager()
    
    # 测试问题
    test_question = "请对比2023和2024年Q3长洲船闸的过闸艘次"
    
    print("="*80)
    print("📋 用户确认管理器测试")
    print("="*80)
    print(f"测试问题：{test_question}")
    print("="*80)
    
    # 解析意图
    intent_result = intent_parser.parse_intent(test_question)
    print("📋 意图解析结果：")
    print(intent_parser.format_intent_summary(intent_result))
    
    # 字段匹配
    field_matches = field_matcher.match_metrics_to_fields(intent_result)
    print("\n🎯 字段匹配结果：")
    print(field_matcher.format_matching_results(field_matches))
    
    # 创建确认会话
    session_id = confirmation_manager.create_session(test_question, intent_result, field_matches)
    print(f"\n📝 创建确认会话：{session_id}")
    
    # 创建各种确认项
    field_confirmations = confirmation_manager.create_field_match_confirmations(session_id, field_matches)
    aggregation_confirmations = confirmation_manager.create_aggregation_confirmations(session_id, field_matches)
    time_confirmations = confirmation_manager.create_time_condition_confirmations(session_id, intent_result)
    group_confirmations = confirmation_manager.create_group_by_confirmations(session_id, intent_result)
    
    print(f"\n📊 创建确认项：")
    print(f"  - 字段匹配：{len(field_confirmations)} 项")
    print(f"  - 聚合方式：{len(aggregation_confirmations)} 项")
    print(f"  - 时间条件：{len(time_confirmations)} 项")
    print(f"  - 分组字段：{len(group_confirmations)} 项")
    
    # 显示确认界面
    print("\n" + "="*80)
    print("📋 确认界面：")
    print("="*80)
    print(confirmation_manager.format_confirmation_display(session_id))
    
    # 显示会话状态
    print("\n📊 会话状态：")
    status = confirmation_manager.get_session_status(session_id)
    print(json.dumps(status, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

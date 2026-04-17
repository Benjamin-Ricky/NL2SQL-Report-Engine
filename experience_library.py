#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
experience_library.py —— 业务经验库

提供船闸、航运、水文等业务场景的经验知识，用于指导智能筛选候选条件的生成。
"""

import json
import os
from typing import Dict, List, Any

def load_experience_library(path="experience_library.json") -> Dict[str, Any]:
    """
    加载业务经验库
    
    Args:
        path: 经验库文件路径
        
    Returns:
        业务经验库字典
    """
    # 优先使用JSON文件
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"加载经验库文件失败: {e}")
            return {}
    else:
        print(f"经验库文件不存在: {path}")
        return {}

def find_experience_rules(library, metrics):
    """
    基于关键词匹配找到与指标相关的业务规则
    
    Args:
        library: 业务经验库
        metrics: 用户查询的指标列表
        
    Returns:
        匹配的业务规则列表
    """
    results = []
    for metric in metrics:
        for rule in library.get("experience_rules", []):
            # 检查指标是否与语义关键词匹配
            if any(keyword in metric for keyword in rule.get("semantic_keywords", [])):
                if rule not in results:
                    results.append(rule)
            # 检查指标是否与业务描述匹配
            elif metric in rule.get("business_description", ""):
                if rule not in results:
                    results.append(rule)
            # 检查指标是否与类别匹配
            elif metric in rule.get("category", ""):
                if rule not in results:
                    results.append(rule)
    return results

def get_relevant_experience(entity: str, metrics: List[str]) -> Dict[str, Any]:
    """
    根据查询实体和指标获取相关的业务经验
    
    Args:
        entity: 查询实体（如"长洲船闸"）
        metrics: 关注指标列表
        
    Returns:
        相关的业务经验
    """
    experience_lib = load_experience_library()
    
    # 如果没有加载到经验库，返回空字典
    if not experience_lib:
        return {}
    
    # 使用关键词匹配相关规则
    relevant_rules = find_experience_rules(experience_lib, metrics)
    
    return {
        "experience_rules": relevant_rules,
        "entity": entity,
        "metrics": metrics
    }

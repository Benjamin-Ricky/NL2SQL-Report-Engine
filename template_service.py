"""
模板保存服务模块
用于保存查询模板、口径说明和分析结果
"""

import json
import os
from typing import Dict, List, Any, Optional
from datetime import datetime
from dataclasses import dataclass, asdict


@dataclass
class QueryTemplate:
    """查询模板数据类"""
    id: str
    name: str
    description: str
    visibility: str  # "public" 或 "private"
    query_params: Dict[str, Any]
    analysis_result: Optional[Dict[str, Any]] = None
    created_at: str = ""
    updated_at: str = ""
    creator: str = "system"
    tags: List[str] = None
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if not self.updated_at:
            self.updated_at = self.created_at
        if self.tags is None:
            self.tags = []


class TemplateService:
    """模板保存服务类"""
    
    def __init__(self, storage_path: str = "./templates"):
        """初始化模板服务
        
        Args:
            storage_path: 模板存储路径
        """
        self.storage_path = storage_path
        self.templates_file = os.path.join(storage_path, "templates.json")
        self._ensure_storage_directory()
        self._load_templates()
    
    def _ensure_storage_directory(self):
        """确保存储目录存在"""
        if not os.path.exists(self.storage_path):
            os.makedirs(self.storage_path)
    
    def _load_templates(self):
        """从文件加载模板"""
        try:
            if os.path.exists(self.templates_file):
                with open(self.templates_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    
                    # 检查文件格式，支持两种格式
                    if isinstance(data, dict) and "templates" in data:
                        # 新格式：{"templates": [...], "metadata": {...}}
                        templates_list = data.get("templates", [])
                        self.templates = {}
                        for template_data in templates_list:
                            # 转换字段名以匹配QueryTemplate
                            converted_data = {
                                "id": template_data.get("id", ""),
                                "name": template_data.get("name", ""),
                                "description": template_data.get("description", ""),
                                "visibility": template_data.get("visibility", "private"),
                                "query_params": template_data.get("frontend_params", {}),
                                "analysis_result": template_data.get("analysis_result"),
                                "created_at": template_data.get("created_at", ""),
                                "updated_at": template_data.get("updated_at", ""),
                                "creator": template_data.get("created_by", "system"),
                                "tags": template_data.get("tags", [])
                            }
                            template_id = converted_data["id"]
                            self.templates[template_id] = QueryTemplate(**converted_data)
                    else:
                        # 旧格式：{template_id: template_data, ...}
                        self.templates = {
                            template_id: QueryTemplate(**template_data) 
                            for template_id, template_data in data.items()
                        }
            else:
                self.templates = {}
        except Exception as e:
            print(f"加载模板失败: {e}")
            self.templates = {}
    
    def _save_templates(self):
        """保存模板到文件"""
        try:
            # 转换为与现有文件格式兼容的结构
            templates_list = []
            for template_id, template in self.templates.items():
                template_data = {
                    "id": template.id,
                    "name": template.name,
                    "description": template.description,
                    "visibility": template.visibility,
                    "question": "",  # 保持兼容性
                    "ast": {},  # 保持兼容性
                    "sql": "",  # 保持兼容性
                    "frontend_params": template.query_params,
                    "created_at": template.created_at,
                    "updated_at": template.updated_at,
                    "created_by": template.creator,
                    "tags": template.tags,
                    "usage_count": 0,  # 保持兼容性
                    "analysis_result": template.analysis_result
                }
                templates_list.append(template_data)
            
            # 构建完整的文件结构
            file_data = {
                "templates": templates_list,
                "metadata": {
                    "created_at": datetime.now().isoformat(),
                    "version": "1.0"
                }
            }
            
            with open(self.templates_file, 'w', encoding='utf-8') as f:
                json.dump(file_data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"保存模板失败: {e}")
            return False
    
    def _generate_template_id(self) -> str:
        """生成模板ID"""
        import uuid
        return str(uuid.uuid4())[:8]
    
    def save_template(self, 
                     name: str, 
                     description: str, 
                     visibility: str,
                     query_params: Dict[str, Any],
                     analysis_result: Optional[Dict[str, Any]] = None,
                     creator: str = "system") -> Dict[str, Any]:
        """保存查询模板
        
        Args:
            name: 模板名称
            description: 模板描述
            visibility: 可见性 ("public" 或 "private")
            query_params: 查询参数
            analysis_result: 分析结果
            creator: 创建者
            
        Returns:
            保存结果
        """
        try:
            # 验证输入参数
            if not name or not name.strip():
                return {
                    "success": False,
                    "error": "模板名称不能为空"
                }
            
            if visibility not in ["public", "private"]:
                return {
                    "success": False,
                    "error": "可见性必须是 'public' 或 'private'"
                }
            
            if not query_params:
                return {
                    "success": False,
                    "error": "查询参数不能为空"
                }
            
            # 生成模板ID
            template_id = self._generate_template_id()
            
            # 确保模板ID唯一
            while template_id in self.templates:
                template_id = self._generate_template_id()
            
            # 创建模板对象
            template = QueryTemplate(
                id=template_id,
                name=name.strip(),
                description=description.strip() if description else "",
                visibility=visibility,
                query_params=query_params,
                analysis_result=analysis_result,
                creator=creator
            )
            
            # 添加标签（基于查询参数自动生成）
            template.tags = self._generate_tags(query_params)
            
            # 保存模板
            self.templates[template_id] = template
            
            # 持久化到文件
            if self._save_templates():
                return {
                    "success": True,
                    "data": {
                        "template_id": template_id,
                        "name": name,
                        "created_at": template.created_at
                    },
                    "message": "模板保存成功"
                }
            else:
                # 如果文件保存失败，从内存中移除
                del self.templates[template_id]
                return {
                    "success": False,
                    "error": "模板保存到文件失败"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"保存模板失败: {str(e)}"
            }
    
    def _generate_tags(self, query_params: Dict[str, Any]) -> List[str]:
        """根据查询参数生成标签
        
        Args:
            query_params: 查询参数
            
        Returns:
            标签列表
        """
        tags = []
        
        # 添加对象标签
        if query_params.get('object'):
            tags.append(f"对象:{query_params['object']}")
        
        # 添加指标标签
        if query_params.get('metric'):
            tags.append(f"指标:{query_params['metric']}")
        
        # 添加时间标签
        if query_params.get('time'):
            tags.append(f"时间:{query_params['time']}")
        
        # 添加分组标签
        if query_params.get('groupBy'):
            tags.append(f"分组:{query_params['groupBy']}")
        
        # 添加对比标签
        if query_params.get('compare'):
            tags.append(f"对比:{query_params['compare']}")
        
        return tags
    
    def get_template(self, template_id: str) -> Dict[str, Any]:
        """获取指定模板
        
        Args:
            template_id: 模板ID
            
        Returns:
            模板数据
        """
        try:
            if template_id not in self.templates:
                return {
                    "success": False,
                    "error": "模板不存在"
                }
            
            template = self.templates[template_id]
            return {
                "success": True,
                "data": asdict(template)
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"获取模板失败: {str(e)}"
            }
    
    def list_templates(self, 
                      visibility: Optional[str] = None,
                      creator: Optional[str] = None,
                      limit: int = 50) -> Dict[str, Any]:
        """获取模板列表
        
        Args:
            visibility: 可见性筛选
            creator: 创建者筛选
            limit: 返回数量限制
            
        Returns:
            模板列表
        """
        try:
            templates_list = []
            
            for template in self.templates.values():
                # 应用筛选条件
                if visibility and template.visibility != visibility:
                    continue
                if creator and template.creator != creator:
                    continue
                
                templates_list.append(asdict(template))
            
            # 按创建时间倒序排列
            templates_list.sort(key=lambda x: x['created_at'], reverse=True)
            
            # 应用数量限制
            if limit > 0:
                templates_list = templates_list[:limit]
            
            return {
                "success": True,
                "data": templates_list,
                "total": len(templates_list)
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"获取模板列表失败: {str(e)}"
            }
    
    def delete_template(self, template_id: str) -> Dict[str, Any]:
        """删除模板
        
        Args:
            template_id: 模板ID
            
        Returns:
            删除结果
        """
        try:
            if template_id not in self.templates:
                return {
                    "success": False,
                    "error": "模板不存在"
                }
            
            # 从内存中删除
            template_name = self.templates[template_id].name
            del self.templates[template_id]
            
            # 持久化到文件
            if self._save_templates():
                return {
                    "success": True,
                    "message": f"模板 '{template_name}' 删除成功"
                }
            else:
                return {
                    "success": False,
                    "error": "删除模板文件失败"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"删除模板失败: {str(e)}"
            }
    
    def update_template(self, 
                       template_id: str,
                       name: Optional[str] = None,
                       description: Optional[str] = None,
                       visibility: Optional[str] = None) -> Dict[str, Any]:
        """更新模板信息
        
        Args:
            template_id: 模板ID
            name: 新名称
            description: 新描述
            visibility: 新可见性
            
        Returns:
            更新结果
        """
        try:
            if template_id not in self.templates:
                return {
                    "success": False,
                    "error": "模板不存在"
                }
            
            template = self.templates[template_id]
            
            # 更新字段
            if name is not None:
                template.name = name.strip()
            if description is not None:
                template.description = description.strip()
            if visibility is not None:
                if visibility not in ["public", "private"]:
                    return {
                        "success": False,
                        "error": "可见性必须是 'public' 或 'private'"
                    }
                template.visibility = visibility
            
            # 更新时间戳
            template.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            # 持久化到文件
            if self._save_templates():
                return {
                    "success": True,
                    "data": asdict(template),
                    "message": "模板更新成功"
                }
            else:
                return {
                    "success": False,
                    "error": "更新模板文件失败"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"更新模板失败: {str(e)}"
            }


# 创建全局实例
template_service = TemplateService()
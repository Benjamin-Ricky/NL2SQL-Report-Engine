"""
字段选项映射模块，用于将数据库字段转换为用户友好的选项
"""
from typing import Dict, List, Tuple, Any, Optional
from langchain_community.chat_models import ChatOllama

class FieldOptionsMapper:
    """字段选项映射器，用于将数据库字段转换为用户友好的选项"""
    
    def __init__(self, model_name: str = "qwen2.5-coder:32b"):
        """
        初始化字段选项映射器
        
        Args:
            model_name: 模型名称
        """
        self.model_name = model_name
        self.llm = ChatOllama(model=model_name, temperature=0)
        
        # 缓存已处理过的字段选项
        self.options_cache = {}
        
        # 预定义的字段映射配置，作为备份和示例
        self.predefined_mappings = {
            # PASS_WAY字段映射
            "PASS_WAY": {
                "options": [
                    {"display": "仅上行", "value": "上行", "sql_condition": "PASS_WAY = '上行'"},
                    {"display": "仅下行", "value": "下行", "sql_condition": "PASS_WAY = '下行'"},
                    {"display": "上下行都要", "value": "all", "sql_condition": "1=1"}  # 不添加筛选条件
                ],
                "default": "上下行都要"
            },
            # 船舶状态字段映射
            "CURRSTATE_NAME": {
                "options": [
                    {"display": "已报闸缴费", "value": "1", "sql_condition": "CURRSTATE_NAME = '1'"},
                    {"display": "调度中（调往靠船墩）", "value": "2", "sql_condition": "CURRSTATE_NAME = '2'"},
                    {"display": "已过闸", "value": "4", "sql_condition": "CURRSTATE_NAME = '4'"},
                    {"display": "所有状态", "value": "all", "sql_condition": "1=1"}
                ],
                "default": "已过闸"
            }
        }
    
    def _call_llm(self, prompt: str, stream: bool = False) -> str:
        """调用大模型"""
        try:
            if stream:
                # 流式输出
                response = ""
                for chunk in self.llm.stream(prompt):
                    content = chunk.content
                    print(content, end='', flush=True)
                    response += content
                print()  # 换行
                return response
            else:
                # 非流式输出
                response = self.llm.invoke(prompt)
                return response.content
        except Exception as e:
            print(f"调用大模型失败: {e}")
            return ""
    
    def _generate_field_options(self, field_name: str, field_comment: str = "", field_values: List[str] = None) -> Dict:
        """
        使用大模型生成字段的用户友好选项
        
        Args:
            field_name: 字段名称
            field_comment: 字段注释
            field_values: 字段可能的值列表
            
        Returns:
            字段选项配置
        """
        # 如果已经在缓存中，直接返回
        if field_name in self.options_cache:
            return self.options_cache[field_name]
        
        # 如果在预定义映射中，直接返回
        if field_name in self.predefined_mappings:
            self.options_cache[field_name] = self.predefined_mappings[field_name]
            return self.predefined_mappings[field_name]
        
        # 构建提示词
        prompt = f"""
        请将数据库字段转换为用户友好的选项，并生成相应的SQL条件。
        
        字段名称: {field_name}
        字段注释: {field_comment}
        """
        
        if field_values:
            prompt += f"\n字段可能的值: {', '.join(field_values)}\n"
        
        prompt += """
        请生成一个JSON格式的选项配置，包含以下内容：
        1. options: 选项列表，每个选项包含display(显示名称)、value(值)和sql_condition(SQL条件)
        2. default: 默认选项的显示名称
        
        示例格式:
        {
            "options": [
                {"display": "仅上行", "value": "上行", "sql_condition": "PASS_WAY = '上行'"},
                {"display": "仅下行", "value": "下行", "sql_condition": "PASS_WAY = '下行'"},
                {"display": "上下行都要", "value": "all", "sql_condition": "1=1"}
            ],
            "default": "上下行都要"
        }
        
        请确保生成的选项对用户友好，易于理解，并且SQL条件正确。
        只返回JSON格式的结果，不要有其他解释。
        """
        
        try:
            # 调用大模型生成选项
            response = self._call_llm(prompt)
            
            # 解析JSON响应
            import json
            options_config = json.loads(response)
            
            # 缓存结果
            self.options_cache[field_name] = options_config
            
            return options_config
        except Exception as e:
            print(f"生成字段选项失败: {e}")
            
            # 返回一个默认配置
            default_config = {
                "options": [
                    {"display": f"所有{field_name}值", "value": "all", "sql_condition": "1=1"}
                ],
                "default": f"所有{field_name}值"
            }
            
            # 如果有字段值，为每个值生成一个选项
            if field_values:
                for value in field_values:
                    option = {
                        "display": f"{value}", 
                        "value": value, 
                        "sql_condition": f"{field_name} = '{value}'"
                    }
                    default_config["options"].append(option)
            
            # 缓存结果
            self.options_cache[field_name] = default_config
            
            return default_config
    
    def get_field_options(self, field_name: str, field_comment: str = "", field_values: List[str] = None) -> List[Dict[str, str]]:
        """
        获取字段的用户友好选项
        
        Args:
            field_name: 字段名称
            field_comment: 字段注释
            field_values: 字段可能的值列表
            
        Returns:
            用户友好选项列表，每个选项包含display和value
        """
        options_config = self._generate_field_options(field_name, field_comment, field_values)
        
        return [
            {"display": option["display"], "value": option["value"]} 
            for option in options_config["options"]
        ]
    
    def get_display_options(self, field_name: str, field_comment: str = "", field_values: List[str] = None) -> List[str]:
        """
        获取字段的显示选项列表
        
        Args:
            field_name: 字段名称
            field_comment: 字段注释
            field_values: 字段可能的值列表
            
        Returns:
            显示选项列表
        """
        options_config = self._generate_field_options(field_name, field_comment, field_values)
        
        return [option["display"] for option in options_config["options"]]
    
    def get_sql_condition(self, field_name: str, selected_option: str) -> str:
        """
        根据选择的选项获取SQL条件
        
        Args:
            field_name: 字段名称
            selected_option: 选择的选项（显示名称）
            
        Returns:
            SQL条件
        """
        if field_name not in self.options_cache:
            return ""
        
        options_config = self.options_cache[field_name]
        
        for option in options_config["options"]:
            if option["display"] == selected_option:
                return option["sql_condition"]
        
        return ""
    
    def is_special_field(self, field_name: str) -> bool:
        """
        判断是否为需要特殊处理的字段
        
        Args:
            field_name: 字段名称
            
        Returns:
            是否为特殊字段
        """
        # 所有字段都可以通过大模型处理，因此都是特殊字段
        return True
    
    def get_default_option(self, field_name: str, field_comment: str = "", field_values: List[str] = None) -> str:
        """
        获取字段的默认选项
        
        Args:
            field_name: 字段名称
            field_comment: 字段注释
            field_values: 字段可能的值列表
            
        Returns:
            默认选项
        """
        options_config = self._generate_field_options(field_name, field_comment, field_values)
        
        return options_config.get("default", "")
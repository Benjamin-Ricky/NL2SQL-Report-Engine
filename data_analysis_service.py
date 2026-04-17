"""
数据分析服务模块
用于处理查询结果、调用大模型分析数据并生成分析文本
"""

import json
from typing import Dict, List, Any, Optional
from langchain_ollama import ChatOllama


class DataAnalysisService:
    """数据分析服务类"""
    
    def __init__(self, model_name: str = "qwen2.5:32b"):
        """初始化数据分析服务
        
        Args:
            model_name: 大模型名称
        """
        self.llm = ChatOllama(
            model=model_name,
            temperature=0.1,
            num_predict=2048
        )
        
        # 模拟数据 - 对应前端的REAL_DATA
        self.mock_data = {
            "2023-07": {"y2023": 534, "y2024": 0},
            "2023-08": {"y2023": 1005, "y2024": 0},
            "2023-09": {"y2023": 828, "y2024": 0},
            "2024-07": {"y2023": 0, "y2024": 914},
            "2024-08": {"y2023": 0, "y2024": 928},
            "2024-09": {"y2023": 0, "y2024": 509}
        }
    
    def _call_ollama(self, prompt: str, stream: bool = False) -> str:
        """调用ChatOllama模型
        
        Args:
            prompt: 输入提示词
            stream: 是否流式输出
            
        Returns:
            模型响应文本
        """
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
            raise Exception(f"调用ChatOllama失败: {e}")
    
    def get_query_data(self, query_params: Dict[str, Any]) -> Dict[str, Any]:
        """根据查询参数获取数据
        
        Args:
            query_params: 查询参数，包含object, metric, time, groupBy, compare, filters等
            
        Returns:
            查询结果数据
        """
        try:
            # 这里使用模拟数据，实际应用中应该连接真实数据库
            object_name = query_params.get('object', '长洲船闸')
            metric = query_params.get('metric', '艘次')
            time_range = query_params.get('time', '2023/2024 Q3')
            group_by = query_params.get('groupBy', '月份')
            compare = query_params.get('compare', '同比')
            filters = query_params.get('filters', [])
            
            # 根据参数处理模拟数据
            processed_data = []
            
            if group_by == "月份":
                # 按月份分组
                for month_key, values in self.mock_data.items():
                    year = month_key.split('-')[0]
                    month = month_key.split('-')[1]
                    month_name = f"{month}月"
                    
                    processed_data.append({
                        "period": month_name,
                        "year": year,
                        "value": values.get('y2023', 0) + values.get('y2024', 0),
                        "y2023": values.get('y2023', 0),
                        "y2024": values.get('y2024', 0)
                    })
            
            return {
                "success": True,
                "data": processed_data,
                "query_params": query_params,
                "total_records": len(processed_data)
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"数据查询失败: {str(e)}",
                "data": []
            }
    
    def analyze_data_with_llm(self, data: List[Dict[str, Any]], query_params: Dict[str, Any]) -> str:
        """使用大模型分析数据并生成分析文本
        
        Args:
            data: 查询结果数据
            query_params: 查询参数
            
        Returns:
            分析文本
        """
        try:
            # 构建分析提示词
            prompt = self._build_analysis_prompt(data, query_params)
            
            # 调用大模型
            analysis_text = self._call_ollama(prompt, stream=False)
            
            return analysis_text.strip()
            
        except Exception as e:
            return f"数据分析失败: {str(e)}"
    
    def _build_analysis_prompt(self, data: List[Dict[str, Any]], query_params: Dict[str, Any]) -> str:
        """构建分析提示词
        
        Args:
            data: 查询结果数据
            query_params: 查询参数
            
        Returns:
            分析提示词
        """
        # 提取查询参数
        object_name = query_params.get('object', '未知对象')
        metric = query_params.get('metric', '未知指标')
        time_period = query_params.get('time', '未知时间')
        group_by = query_params.get('groupBy', '')
        compare_type = query_params.get('compare', '')
        filters = query_params.get('filters', [])
        
        # 格式化数据为可读文本
        data_text = self._format_data_for_analysis(data)
        
        # 构建筛选条件描述
        filter_text = ""
        if filters:
            filter_descriptions = []
            for filter_item in filters:
                if isinstance(filter_item, dict):
                    field = filter_item.get('field', '')
                    value = filter_item.get('value', '')
                    if field and value:
                        filter_descriptions.append(f"{field}={value}")
                elif isinstance(filter_item, str):
                    filter_descriptions.append(filter_item)
            if filter_descriptions:
                filter_text = f"筛选条件：{', '.join(filter_descriptions)}"
        
        prompt = f"""
你是一个专业的数据分析师。请基于以下数据进行深入分析，并生成专业的分析报告。

## 查询背景
- 分析对象：{object_name}
- 分析指标：{metric}
- 时间范围：{time_period}
- 分组维度：{group_by if group_by else '无'}
- 对比类型：{compare_type if compare_type else '无'}
{filter_text}

## 数据内容
{data_text}

## 分析要求
请从以下几个维度进行分析：
1. **数据概览**：总体数据规模和分布情况
2. **趋势分析**：数据变化趋势和规律
3. **对比分析**：如果有对比数据，请进行详细对比
4. **异常识别**：识别数据中的异常点或特殊情况
5. **业务洞察**：基于数据提供业务层面的见解和建议

## 输出格式
请用中文输出，结构清晰，语言专业但易懂。分析应该具体、准确，避免空泛的描述。

分析报告：
"""
        
        return prompt.strip()
    
    def _format_data_for_analysis(self, data: List[Dict[str, Any]]) -> str:
        """格式化数据为分析用的文本
        
        Args:
            data: 查询结果数据
            
        Returns:
            格式化的数据文本
        """
        if not data:
            return "无数据"
        
        # 构建数据表格
        lines = []
        
        # 获取所有字段名
        all_keys = set()
        for item in data:
            all_keys.update(item.keys())
        
        # 排序字段名，时间相关字段优先
        sorted_keys = sorted(all_keys, key=lambda x: (
            0 if any(time_word in x.lower() for time_word in ['time', 'date', 'month', 'year', 'period']) else 1,
            x
        ))
        
        # 添加表头
        header = " | ".join(sorted_keys)
        lines.append(header)
        lines.append("-" * len(header))
        
        # 添加数据行
        for item in data:
            row = " | ".join(str(item.get(key, '')) for key in sorted_keys)
            lines.append(row)
        
        return "\n".join(lines)
    
    def generate_analysis_report(self, query_params: Dict[str, Any]) -> Dict[str, Any]:
        """生成完整的分析报告
        
        Args:
            query_params: 查询参数
            
        Returns:
            包含数据和分析文本的完整报告
        """
        try:
            # 1. 获取数据
            data_result = self.get_query_data(query_params)
            
            if not data_result.get('success', False):
                return {
                    "success": False,
                    "error": data_result.get('error', '数据获取失败')
                }
            
            # 2. 使用大模型分析数据
            analysis_text = self.analyze_data_with_llm(
                data_result['data'], 
                query_params
            )
            
            # 3. 构建完整报告
            report = {
                "success": True,
                "data": {
                    "query_params": query_params,
                    "raw_data": data_result['data'],
                    "analysis_text": analysis_text,
                    "total_records": data_result.get('total_records', 0),
                    "generated_at": self._get_current_timestamp()
                }
            }
            
            return report
            
        except Exception as e:
            return {
                "success": False,
                "error": f"生成分析报告失败: {str(e)}"
            }
    
    def _get_current_timestamp(self) -> str:
        """获取当前时间戳"""
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 创建全局实例
data_analysis_service = DataAnalysisService()
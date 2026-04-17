#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
app.py —— Flask后端API服务

提供意图识别接口，供前端调用
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from intent_parser import IntentParser
from field_options import FieldOptionsMapper
from intelligent_filter_generator import IntelligentFilterGenerator
from frontend_to_ast_integration import FrontendToASTIntegration
from data_analysis_service import data_analysis_service
from template_service import template_service
import logging

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)  # 允许跨域请求

# 初始化组件
intent_parser = IntentParser()

# 初始化字段选项映射器
field_options_mapper = FieldOptionsMapper()

# 初始化智能筛选候选条件生成器
intelligent_filter_generator = IntelligentFilterGenerator()

# 初始化前端到AST集成器
frontend_ast_integration = FrontendToASTIntegration()

@app.route('/api/parse-intent', methods=['POST'])
def parse_intent():
    """
    意图识别接口
    
    请求格式：
    {
        "question": "请对比2023和2024年Q3长洲船闸的过闸艘次"
    }
    
    响应格式：
    {
        "success": true,
        "data": {
            "intent": "查询意图描述",
            "entity": "查询主体",
            "metrics": ["指标列表"],
            "time_conditions": {...},
            "group_by": ["分组字段列表"],
            "comparison": "对比类型",
            "filters": ["其他过滤条件"],
            "query_type": "查询类型"
        }
    }
    """
    try:
        # 获取请求数据
        data = request.get_json()
        if not data or 'question' not in data:
            return jsonify({
                'success': False,
                'error': '请求参数错误，缺少question字段'
            }), 400
        
        question = data['question'].strip()
        if not question:
            return jsonify({
                'success': False,
                'error': '问题不能为空'
            }), 400
        
        logger.info(f"收到意图识别请求：{question}")
        
        # 调用意图解析器
        result = intent_parser.parse_intent(question)
        
        logger.info(f"意图识别结果：{result}")
        
        return jsonify({
            'success': True,
            'data': result
        })
        
    except Exception as e:
        logger.error(f"意图识别失败：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/get-filter-candidates', methods=['POST'])
def get_filter_candidates():
    """
    获取筛选候选条件接口 - 使用大模型智能生成
    
    请求格式：
    {
        "intent_data": {
            "entity": "长洲船闸",
            "metrics": ["过闸艘次"],
            "time_conditions": {...},
            "group_by": ["月份"],
            "comparison": "同比",
            "filters": []
        }
    }
    
    响应格式：
    {
        "success": true,
        "data": {
            "filter_candidates": [
                {
                    "display": "仅上行船舶",
                    "value": "上行",
                    "field": "PASS_WAY",
                    "description": "筛选通行方向为上行的船舶",
                    "confidence": 0.95
                },
                ...
            ]
        }
    }
    """
    try:
        # 获取请求数据
        data = request.get_json()
        if not data or 'intent_data' not in data:
            return jsonify({
                'success': False,
                'error': '请求参数错误，缺少intent_data字段'
            }), 400
        
        intent_data = data['intent_data']
        
        logger.info(f"收到筛选候选条件请求：{intent_data}")
        
        # 使用智能筛选候选条件生成器
        candidates = intelligent_filter_generator.generate_filter_candidates(intent_data)
        
        # 格式化为API响应格式
        filter_candidates = intelligent_filter_generator.format_candidates_for_api(candidates)
        
        # 如果智能生成失败，使用回退逻辑
        if not filter_candidates:
            logger.warning("智能生成失败，使用回退逻辑")
            filter_candidates = []
            
            # 基于实体和指标推荐相关的筛选字段（回退逻辑）
            entity = intent_data.get('entity', '')
            metrics = intent_data.get('metrics', [])
            
            # 如果涉及船闸相关查询，推荐通行方向筛选
            if '船闸' in entity or any('过闸' in metric for metric in metrics):
                pass_way_options = field_options_mapper.get_field_options('PASS_WAY')
                for option in pass_way_options:
                    filter_candidates.append({
                        'display': option['display'],
                        'value': option['value'],
                        'field': 'PASS_WAY',
                        'description': '通行方向筛选',
                        'confidence': 0.6
                    })
                
                # 推荐船舶状态筛选
                state_options = field_options_mapper.get_field_options('CURRSTATE_NAME')
                for option in state_options:
                    filter_candidates.append({
                        'display': option['display'],
                        'value': option['value'],
                        'field': 'CURRSTATE_NAME',
                        'description': '船舶状态筛选',
                        'confidence': 0.6
                    })
        
        logger.info(f"生成筛选候选条件：{len(filter_candidates)}个")
        
        return jsonify({
            'success': True,
            'data': {
                'filter_candidates': filter_candidates
            }
        })
        
    except Exception as e:
        logger.error(f"获取筛选候选条件失败：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/generate-ast', methods=['POST'])
def generate_ast():
    """
    生成AST接口
    
    请求格式：
    {
        "frontend_params": {
            "object": "长洲船闸",
            "metric": "艘次",
            "time": "2023/2024 Q3",
            "group_by": "月份",
            "comparison": "同比",
            "candidate_selection": "已过闸船舶",
            "additional_filters": ["仅下行船舶"]
        }
    }
    
    响应格式：
    {
        "success": true,
        "data": {
            "ast": {...},
            "sql": "SELECT ...",
            "frontend_params": {...}
        }
    }
    """
    try:
        # 获取请求数据
        data = request.get_json()
        if not data or 'frontend_params' not in data:
            return jsonify({
                'success': False,
                'error': '请求参数错误，缺少frontend_params字段'
            }), 400
        
        frontend_params = data['frontend_params']
        
        logger.info(f"收到AST生成请求：{frontend_params}")
        
        # 调用AST集成器处理请求
        result = frontend_ast_integration.process_frontend_request(frontend_params)
        
        if result["success"]:
            logger.info(f"AST生成成功，SQL: {result['sql'][:100]}...")
            
            return jsonify({
                'success': True,
                'data': {
                    'ast': result['ast'],
                    'sql': result['sql'],
                    'frontend_params': result['frontend_params']
                }
            })
        else:
            logger.error(f"AST生成失败：{result['error']}")
            return jsonify({
                'success': False,
                'error': f'AST生成失败：{result["error"]}'
            }), 500
        
    except Exception as e:
        logger.error(f"AST生成接口异常：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/generate-analysis', methods=['POST'])
def generate_analysis():
    """
    生成数据分析接口
    
    请求格式：
    {
        "query_params": {
            "object": "长洲船闸",
            "metric": "艘次",
            "time": "2023/2024 Q3",
            "groupBy": "月份",
            "compare": "同比",
            "filters": []
        }
    }
    
    响应格式：
    {
        "success": true,
        "data": {
            "query_params": {...},
            "raw_data": [...],
            "analysis_text": "分析文本",
            "total_records": 6,
            "generated_at": "2024-01-01 12:00:00"
        }
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': '请求数据不能为空'
            }), 400
        
        query_params = data.get('query_params')
        if not query_params:
            return jsonify({
                'success': False,
                'error': '查询参数不能为空'
            }), 400
        
        # 调用数据分析服务
        result = data_analysis_service.generate_analysis_report(query_params)
        
        if result.get('success'):
            return jsonify(result)
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"数据分析接口异常：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/save-template', methods=['POST'])
def save_template():
    """
    保存模板接口
    
    请求格式：
    {
        "name": "模板名称",
        "description": "模板描述",
        "visibility": "public",
        "query_params": {...},
        "analysis_result": {...}
    }
    
    响应格式：
    {
        "success": true,
        "data": {
            "template_id": "abc123",
            "name": "模板名称",
            "created_at": "2024-01-01 12:00:00"
        },
        "message": "模板保存成功"
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': '请求数据不能为空'
            }), 400
        
        name = data.get('name')
        description = data.get('description', '')
        visibility = data.get('visibility', 'private')
        query_params = data.get('query_params')
        analysis_result = data.get('analysis_result')
        
        if not name:
            return jsonify({
                'success': False,
                'error': '模板名称不能为空'
            }), 400
        
        if not query_params:
            return jsonify({
                'success': False,
                'error': '查询参数不能为空'
            }), 400
        
        # 调用模板保存服务
        result = template_service.save_template(
            name=name,
            description=description,
            visibility=visibility,
            query_params=query_params,
            analysis_result=analysis_result
        )
        
        if result.get('success'):
            return jsonify(result)
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"保存模板接口异常：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/get-templates', methods=['GET'])
def get_templates():
    """
    获取模板列表接口
    
    查询参数：
    - visibility: public/private (可选)
    - creator: 创建者 (可选)
    - limit: 数量限制 (可选，默认50)
    
    响应格式：
    {
        "success": true,
        "data": [...],
        "total": 10
    }
    """
    try:
        visibility = request.args.get('visibility')
        creator = request.args.get('creator')
        limit = int(request.args.get('limit', 50))
        
        # 调用模板服务
        result = template_service.list_templates(
            visibility=visibility,
            creator=creator,
            limit=limit
        )
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"获取模板列表接口异常：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/get-template/<template_id>', methods=['GET'])
def get_template(template_id):
    """
    获取指定模板接口
    
    响应格式：
    {
        "success": true,
        "data": {
            "id": "abc123",
            "name": "模板名称",
            ...
        }
    }
    """
    try:
        if not template_id:
            return jsonify({
                'success': False,
                'error': '模板ID不能为空'
            }), 400
        
        # 调用模板服务
        result = template_service.get_template(template_id)
        
        if result.get('success'):
            return jsonify(result)
        else:
            return jsonify(result), 404
            
    except Exception as e:
        logger.error(f"获取模板接口异常：{str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器内部错误：{str(e)}'
        }), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查接口"""
    return jsonify({
        'success': True,
        'message': '服务正常运行',
        'model': intent_parser.model_name
    })

@app.route('/', methods=['GET'])
def index():
    """根路径"""
    return jsonify({
        'message': '意图识别API服务',
        'endpoints': {
            'parse_intent': '/api/parse-intent (POST)',
            'get_filter_candidates': '/api/get-filter-candidates (POST)',
            'generate_ast': '/api/generate-ast (POST)',
            'generate_analysis': '/api/generate-analysis (POST)',
            'save_template': '/api/save-template (POST)',
            'get_templates': '/api/get-templates (GET)',
            'get_template': '/api/get-template/<template_id> (GET)',
            'health': '/api/health (GET)'
        }
    })

if __name__ == '__main__':
    logger.info("启动意图识别API服务...")
    app.run(host='0.0.0.0', port=5000, debug=True)
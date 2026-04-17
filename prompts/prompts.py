INTENT_EXTRACTOR = """你是一个专业的SQL查询意图分析专家。请分析以下自然语言问题，识别其核心意图。

问题："{question}"

请从以下几个方面分析：
1. 核心任务类型：识别是统计查询（COUNT/SUM/AVG/MAX/MIN）还是列表查询（LIST）
2. 统计对象：识别要统计的实体（如：船舶、货物、船闸、过闸记录等）
3. 约束条件：识别时间、地点、状态等限制条件

要求：只输出JSON，不要解释，不要包含示例内容。

##返回JSON结构：
{{
    "task_type": "任务类型",
    "target_entity": "统计对象", 
    "constraints": {{
        "time": "时间约束",
        "location": "地点约束", 
        "status": "状态约束"
    }},
    "abstract_intent": "抽象意图描述"
}}

Few-shot 示例（不要混入你的输出，仅用于参考格式与粒度）：
输入："请对比2023和2024Q3长洲船闸的过闸艘次"
期望意图：
{{
  "task_type": "COUNT",
  "target_entity": "船舶/过闸记录",
  "constraints": {{
    "time": "2023Q3 与 2024Q3",
    "location": "长洲船闸",
    "status": "过闸"
  }},
  "abstract_intent": "这是一个计数型查询，目标是过闸记录（或船舶）表的数据，对比 2023 与 2024Q3 的长洲船闸艘次，可按月份或船型分组"
}}

注意：
- 时间约束要识别具体范围（如：昨天/2023/2024Q3等）
- 地点约束要识别具体地点（如：长洲船闸）
- 抽象意图要简洁明了（如：“这是一个计数型查询，目标是『船舶』表的数据，限定在昨天长洲船闸”）"""

AST_TEMPLATE="""你是一个专业的SQL AST构建专家。请根据以下信息构建符合统一SQL AST规范的JSON结构。

查询意图：
- 任务类型：{intent.get('task_type', '')}
- 统计对象：{intent.get('target_entity', '')}
- 约束条件：{intent.get('constraints', {})}
- 抽象意图：{intent.get('abstract_intent', '')}

表选择结果：
- 选中表：{selected_table}

字段选择结果：
- SELECT字段：{select_fields}
- WHERE条件：{where_conditions}
- GROUP BY字段：{group_by_fields}

请构建一个完整的Select语句AST，要求：
1. 严格按照统一SQL AST Schema规范
2. 只输出JSON，不要输出SQL
3. 确保所有节点类型和结构正确
4. 处理聚合函数、条件表达式、表引用等

请以JSON格式返回AST结构：
{{
  "type": "Select",
  "distinct": false,
  "projections": [
    {{
      "type": "Func",
      "name": "COUNT",
      "args": [{{"type": "Column", "name": "SHIP_ID"}}],
      "alias": "ship_count"
    }}
  ],
  "from": {{
    "relations": [
      {{
        "type": "Table",
        "name": "DWS_SHIPLOCK_DATA"
      }}
    ]
  }},
  "where": {{
    "type": "Binary",
    "op": "AND",
    "left": {{
      "type": "Binary",
      "op": "EQ",
      "left": {{"type": "Column", "name": "STATION_ID"}},
      "right": {{"type": "Literal", "kind": "string", "value": "CZ"}}
    }},
    "right": {{
      "type": "Binary",
      "op": "GTE",
      "left": {{"type": "Column", "name": "PASS_TIME"}},
      "right": {{
        "type": "Func",
        "name": "TRUNC",
        "args": [
          {{
            "type": "Binary",
            "op": "SUB",
            "left": {{"type": "Func", "name": "CURRENT_DATE", "args": []}},
            "right": {{"type": "Literal", "kind": "int", "value": 1}}
          }}
        ]
      }}
    }}
  }},
  "group_by": null,
  "having": null,
  "order_by": null,
  "limit": null
}}

注意：
- 确保所有节点类型正确（Column, Literal, Func, Binary等）
- 操作符使用标准格式（EQ, NE, GT, LT, GTE, LTE, AND, OR等）
- 函数参数要正确嵌套
- 时间处理要符合数据库语法"""



# 集成工作流 (IntegrationWorkflow)

## 功能说明

IntegrationWorkflow是完整的渐进式SQL生成系统，集成了所有组件，通过大模型与用户真实交互确认字段，支持流式输出。

## 核心特性

### 1. 完整工作流
- **意图解析**：使用大模型解析用户问题
- **字段匹配**：智能匹配业务指标与数据库字段
- **交互确认**：通过大模型进行字段确认
- **AST生成**：实时生成和更新SQL AST
- **流式输出**：支持大模型流式响应

### 2. 渐进式确认
- 每次确认后立即更新AST
- 实时显示生成的SQL
- 支持多轮确认和优化
- 智能默认选择

### 3. 大模型集成
- 使用ChatOllama进行模型调用
- 支持流式和非流式输出
- 智能错误处理和回退机制

## 使用方法

### 1. 基本使用

```python
from integration_workflow import IntegrationWorkflow

# 创建集成工作流
workflow = IntegrationWorkflow(model_name="qwen2.5:32b", max_rounds=5)

# 启动工作流
session_id = workflow.start_workflow("请对比2023和2024年Q3长洲船闸的过闸艘次")

# 运行交互式确认
success = workflow.run_interactive_confirmation(session_id)

# 获取结果
if success:
    status = workflow.get_workflow_status(session_id)
    print(f"生成的SQL：{status['generated_sql']}")
```

### 2. 运行测试

```bash
# 运行基本测试
python test_integration_workflow.py

# 运行多问题测试
python test_integration_workflow.py multiple
```

## 工作流程

### 1. 启动阶段
1. **解析意图**：大模型分析用户问题
2. **字段匹配**：智能匹配数据库字段
3. **创建会话**：初始化确认会话
4. **初始化AST**：创建SQL模板

### 2. 确认阶段
1. **显示选项**：展示字段匹配结果
2. **大模型分析**：智能选择最佳选项
3. **更新AST**：实时更新SQL结构
4. **显示SQL**：展示当前生成的SQL

### 3. 完成阶段
1. **添加表关系**：完善SQL结构
2. **生成最终SQL**：输出完整SQL语句
3. **导出AST**：保存AST结构
4. **完成会话**：标记工作流完成

## 组件集成

### IntentParser
- 解析用户问题
- 提取查询意图和条件
- 支持流式输出

### FieldMatcher
- 字段语义匹配
- 生成候选字段列表
- 智能相关性评分

### ConfirmationManager
- 管理确认流程
- 处理用户响应
- 跟踪确认状态

### ASTTemplateEngine
- 管理SQL AST
- 支持增量更新
- 生成可执行SQL

## 配置选项

### 模型配置
```python
workflow = IntegrationWorkflow(
    model_name="qwen2.5:32b",  # 模型名称
    max_rounds=5               # 最大确认轮次
)
```

### 流式输出
```python
# 启用流式输出（默认）
response = workflow._call_ollama(prompt, stream=True)

# 禁用流式输出
response = workflow._call_ollama(prompt, stream=False)
```

## 错误处理

### 1. 模型调用失败
- 自动回退到默认选择
- 记录错误信息
- 继续工作流执行

### 2. 解析失败
- 使用备用匹配策略
- 提供错误反馈
- 支持重试机制

### 3. 会话管理
- 会话状态跟踪
- 异常会话清理
- 超时处理

## 输出示例

### 工作流启动
```
🔍 步骤1：解析用户意图...
🤖 大模型正在分析问题...
✅ 意图解析完成

🎯 步骤2：进行字段语义匹配...
🤖 大模型正在匹配字段...
✅ 字段匹配完成

📋 步骤3：创建确认会话...
✅ 确认会话创建完成

🔧 步骤4：初始化AST模板...
✅ AST初始化完成
```

### 交互式确认
```
📋 确认项 1/3：字段匹配确认：过闸艘次
📝 描述：请为指标 '过闸艘次' 选择最合适的数据库字段

📊 可用选项：
   👉 0. ZH_DWS.DWS_SHIPLOCK_DATA.SHIP_ID (COUNT)
     1. ZH_DWS.DWS_SHIPLOCK_DATA.SHIP_NAME (COUNT)
     2. ZH_DWS.DWS_SHIPLOCK_DATA.MMSI (COUNT)

🤖 大模型正在分析选项...
💭 大模型思考中...
🤖 大模型建议：选择选项 0
💭 反馈：SHIP_ID字段最适合统计过闸艘次

✅ 确认项 字段匹配确认：过闸艘次 处理成功

🔧 当前生成的SQL：
────────────────────────────────────────────────────────────
SELECT COUNT(dws.SHIP_ID) AS ship_id_count FROM ZH_DWS.DWS_SHIPLOCK_DATA dws
────────────────────────────────────────────────────────────
```

### 工作流完成
```
🎉 工作流完成！
📊 会话ID：workflow_1_20250928_094643
📝 原始问题：请对比2023和2024年Q3长洲船闸的过闸艘次
🔧 生成的SQL：
SELECT COUNT(dws.SHIP_ID) AS ship_id_count, 
       EXTRACT(YEAR FROM dws.PASS_TIME) AS year,
       EXTRACT(QUARTER FROM dws.PASS_TIME) AS quarter
FROM ZH_DWS.DWS_SHIPLOCK_DATA dws
WHERE EXTRACT(YEAR FROM dws.PASS_TIME) IN (2023, 2024)
  AND EXTRACT(QUARTER FROM dws.PASS_TIME) = 3
GROUP BY EXTRACT(YEAR FROM dws.PASS_TIME), EXTRACT(QUARTER FROM dws.PASS_TIME)
ORDER BY year, quarter
📈 确认轮次：3
```

## 注意事项

1. **依赖安装**：需要安装`langchain-ollama`包
2. **模型服务**：确保ollama服务正在运行
3. **模型安装**：确保已安装指定的模型
4. **网络连接**：确保能访问ollama服务
5. **内存使用**：大模型调用会消耗较多内存

## 扩展功能

### 1. 自定义模型
```python
workflow = IntegrationWorkflow(model_name="custom-model")
```

### 2. 自定义确认轮次
```python
workflow = IntegrationWorkflow(max_rounds=10)
```

### 3. 批量处理
```python
questions = ["问题1", "问题2", "问题3"]
for question in questions:
    session_id = workflow.start_workflow(question)
    workflow.run_interactive_confirmation(session_id)
```

### 4. 结果导出
```python
status = workflow.get_workflow_status(session_id)
sql = status['generated_sql']
ast = status['final_ast']
```

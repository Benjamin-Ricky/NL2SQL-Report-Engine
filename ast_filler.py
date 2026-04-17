import json
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from schema_data import get_schema_info, format_schema_for_llm
from langchain_ollama import ChatOllama
from field_matcher import MetricMatch


class ASTFiller:
    
    def __init__(self, model_name: str = "qwen2.5-coder:32b"):
        self.llm = ChatOllama(model=model_name, temperature=0)
        self.schema_info = get_schema_info()
        self.schema_text = format_schema_for_llm()

    def _call_ollama(self, prompt: str, stream: bool = True) -> str:
        """调用ChatOllama模型"""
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

    def get_ast_template(self) -> str:
        """获取AST模板"""
        with open('unified.ast.json', 'r') as f:
            self.ast_template = f.read()
            print(self.ast_template)
        return self.ast_template
    
    def _build_matching_prompt(self, question: str, field_matches_json: List[MetricMatch]) -> str:
        """构建AST提示词"""
        return f"""
系统身份：
你是资深SQL工程师与AST生成器。你的任务是：基于用户问题、字段匹配结果（含字段及其可能的筛选/分组/条件线索）、以及统一AST模板，产出严格符合模板的统一AST JSON（sql92，dialect: dm）。禁止杜撰数据库对象或字段，禁止输出除JSON外的任何文本。

约束与总则：
- 仅使用“字段匹配结果”提供的表名、字段名，字段注释（这个很重要）及其语义线索（可能包含：筛选条件、分组维度、聚合指标、连接关系提示、时间范围提示等）。
- 若信息不足，使用字段匹配中的“associative_fields”进行合理补全，但仍不得越权创造不存在的表/字段。
- 产出的AST必须满足 unified_sql_ast.schema.json（sql92方言，dm）的结构要求（Select/From/Where/GroupBy/Having/OrderBy/Limit/Join/Func/Column/Literal 等）。
- 输出必须是“仅JSON”，且可直接序列化，无注释、无多余文本。
- 字符串字面量请用单引号，Literal.kind 请区分 string/int/float/bool/null。
- 深度分析字段的语义对筛选条件的影响，如过闸状态"field_comment": "船舶状态 1-已报闸缴费；2-调度中（调往靠船墩）；4-已过闸"，则可以生成一个筛选条件：STATUS_COL = 4。


输入：
1) 用户问题（Question）
{question}

2) 字段匹配结果（ 注意：这就是你可用的字段全集，必须都要考虑到。)
{field_matches_json}

3) 统一AST模板（请按此结构填充；但Select的关键字段不可缺）
{self.get_ast_template()}

输出（仅JSON）：
- 生成完整的 Program 节点，必须包含 statements 数组。通常至少包含一个 Select；如有必要可包含 CTE/Insert/CreateTable/CommentOn 等，但不要无根据添加。
- Select 必填：
  - projections：基于“核心字段 + 建议聚合”，组合 Column/Func/Case/Subquery 等输出。聚合列优先采用 suggested_aggregation；无则根据语义选择 COUNT/SUM/AVG。
  - from.relations：放 Table / Join / SubqueryRef。Join 条件优先使用字段匹配中“related_tables”与能推断出的主外键字段（如同名ID、*_ID）。不确定时，先保守用单表。
  - where：基于字段匹配文本中的“筛选条件/时间/状态/站点”等线索构造 Expr（Binary/Between/In/Like...）。不能确认的条件不要猜测。
  - group_by：仅在 projections 出现聚合或字段被标注为“分组维度”时生成。不要把纯聚合查询误加 group_by。
  - having：仅在确有聚合后对聚合结果做过滤时生成。
  - order_by/limit：当字段匹配给出明确“排序/限制”线索时生成，否则省略。
- Expr 约束：
  - Column: "type":"Column","name":"别名或表名.列名","star":false
  - Func: "type":"Func","name":"UPPER/COUNT/SUM/EXTRACT...","args":[Expr,...],"alias":"可选别名"
  - Literal: "type":"Literal","kind":"string|int|float|bool|null","value":...
  - Binary: "type":"Binary","op":"AND|OR|EQ|GT|...","left":Expr,"right":Expr
  - Between/In/Like/Exists/Case/Cast/Subquery 等按模板规范输出
  - Raw 仅在不得不时兜底（尽量避免）
- Join 约束：
  - type：仅限 InnerJoin/LeftJoin/RightJoin/FullJoin/CrossJoin/SemiJoin/AntiJoin/NaturalJoin
  - on：用 Binary/AND 链出多个条件；避免无条件join。
- 时间条件：
  - 若问题/字段匹配中存在“年份/季度/月/日期范围”，优先使用 EXTRACT 或 Between 构造。
  - 例：EXTRACT(YEAR FROM t.PASS_TIME) = 2024；Between('2024-07-01','2024-09-30')

质量检查清单（你在构造时要自查）：
- 仅使用输入字段匹配中出现过的表/字段；无新造对象。
- 聚合-分组一致性：有聚合时要么只聚合列，要么对非聚合列加入 group_by。
- Join 条件存在且可解释；避免笛卡尔积。
- Literal.kind、Expr 结构正确；Select 结构齐全。
- dialect: dm；遵循sql92。不要生成数据库方言专属语法。

现在请基于以上约束，输出“仅JSON”的统一AST Program。禁止输出任何解释或多余文本。
"""
    def fill_ast(self, question: str, field_matches_json: str) -> Dict[str, Any]:
        return self._call_ollama(self._build_matching_prompt(question, field_matches_json))
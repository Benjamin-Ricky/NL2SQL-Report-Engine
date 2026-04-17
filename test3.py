import json
from copy import deepcopy
from pathlib import Path
from ast_to_sql import program_to_sql  # 直接复用你已有的渲染器


class InteractiveASTBuilder:
    def __init__(self, ast_template_path: str):
        self.template = json.loads(Path(ast_template_path).read_text(encoding="utf-8"))
        self.current_ast = deepcopy(self.template)

    def apply_confirmed_fields(self, confirmed_fields: list[dict]) -> dict:
        """
        根据已确认字段更新 AST 模板
        confirmed_fields: [
            {"name": "SHIP_NAME", "usage": "projection", "alias": "s"},
            {"name": "PASS_WAY", "usage": "filter", "value": "上行"}
        ]
        """
        for field in confirmed_fields:
            name = field["name"]
            usage = field.get("usage")
            alias = field.get("alias", "")
            value = field.get("value")

            if usage == "projection":
                # 替换 SELECT 投影里的占位符
                for stmt in self.current_ast["statements"]:
                    if stmt["type"] == "Select":
                        for proj in stmt.get("projections", []):
                            if proj.get("type") == "Column" and proj["name"].startswith("${A}."):
                                proj["name"] = f"{alias}.{name}" if alias else name

            elif usage == "aggregation":
                # 替换聚合函数里的字段
                for stmt in self.current_ast["statements"]:
                    if stmt["type"] == "Select":
                        for proj in stmt.get("projections", []):
                            if proj.get("type") == "Func":
                                for arg in proj["args"]:
                                    if arg["type"] == "Column" and arg["name"].startswith("${A}."):
                                        arg["name"] = f"{alias}.{name}" if alias else name

            elif usage == "filter":
                # 替换 WHERE 条件里的字段和值
                for stmt in self.current_ast["statements"]:
                    if stmt["type"] == "Select" and stmt.get("where"):
                        where = stmt["where"]
                        if where["type"] == "Binary":
                            if where["left"]["type"] == "Column" and where["left"]["name"].startswith("${A}."):
                                where["left"]["name"] = f"{alias}.{name}" if alias else name
                            if value:
                                where["right"]["value"] = value

        return self.current_ast

    def render_sql(self) -> str:
        return program_to_sql(self.current_ast)


# ----------------------------
# 示例使用
# ----------------------------
if __name__ == "__main__":
    builder = InteractiveASTBuilder("unified.ast.json")

    # 第一步：用户确认核心指标字段
    confirmed_step1 = [{"name": "SHIP_NAME", "usage": "projection", "alias": "a"}]
    builder.apply_confirmed_fields(confirmed_step1)
    print("Step 1 SQL:")
    print(builder.render_sql())
    print("=" * 60)

    # 第二步：用户确认关联维度
    confirmed_step2 = [{"name": "PASS_WAY", "usage": "filter", "value": "上行", "alias": "a"}]
    builder.apply_confirmed_fields(confirmed_step2)
    print("Step 2 SQL:")
    print(builder.render_sql())
    print("=" * 60)

    # 第三步：用户确认聚合
    confirmed_step3 = [{"name": "TONNAGE", "usage": "aggregation", "alias": "a"}]
    builder.apply_confirmed_fields(confirmed_step3)
    print("Step 3 SQL:")
    print(builder.render_sql())

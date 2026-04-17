from field_matcher import FieldMatcher
from intent_parser import IntentParser
from ast_to_sql import program_to_sql
from user_interaction import handle_field_confirmation_loop
import time

# 创建对象
field_matcher = FieldMatcher()
intent_parser = IntentParser()

# 测试问题
question = "请对比2023和2024年Q3长洲船闸的过闸艘次"

# 步骤1：意图解析
print("🔍 步骤1：意图解析")
start_time = time.time()
intent_result = intent_parser.parse_intent(question)
intent_time = time.time() - start_time
print(f"⏱️  意图解析耗时：{intent_time:.2f}秒")
print("="*60)

# 步骤2：字段匹配与用户确认循环
print("🎯 步骤2：字段匹配与用户确认")
start_time = time.time()
match_result = field_matcher.match_metrics_to_fields(intent_result)
# 进入用户确认循环
ast_result = handle_field_confirmation_loop(match_result)
field_time = time.time() - start_time
print(f"⏱️  字段匹配与用户确认耗时：{field_time:.2f}秒")
print("="*60)

# 步骤3：生成SQL
print("🔧 步骤3：生成SQL")
start_time = time.time()
sql_result = program_to_sql(ast_result)
sql_time = time.time() - start_time
print(f"⏱️  SQL生成耗时：{sql_time:.2f}秒")
print("="*60)

# 显示最终结果
print("📋 最终生成的SQL：")
print(sql_result)
print("="*60)

# 总耗时统计
total_time = intent_time + field_time + sql_time
print(f"📊 总耗时：{total_time:.2f}秒")
print(f"   - 意图解析：{intent_time:.2f}秒 ({intent_time/total_time*100:.1f}%)")
print(f"   - 字段匹配与用户确认：{field_time:.2f}秒 ({field_time/total_time*100:.1f}%)")
print(f"   - SQL生成：{sql_time:.2f}秒 ({sql_time/total_time*100:.1f}%)")
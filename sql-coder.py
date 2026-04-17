from sqlcoder import SQLCoder
 
# 4位量化加载（适合显存有限的环境）
model = SQLCoder(
    model_name_or_path="defog/sqlcoder-7b-2",
    load_in_4bit=True,
    bnb_4bit_use_double_quant=True,
    bnb_4bit_quant_type="nf4",
    device_map="auto"
)
 
# 批量处理多轮对话
from transformers import pipeline
 
generator = pipeline(
    "text-generation",
    model=model,
    tokenizer=model.tokenizer,
    batch_size=4,  # 批量处理4个对话
    max_new_tokens=500,
    num_beams=3,  # 减少beam数量提升速度
    do_sample=False
)
 
# 数据库元数据加载
with open("metadata.sql", "r") as f:
    schema = f.read()

class DialogueManager:
    def __init__(self, model, schema):
        self.model = model
        self.schema = schema
        self.history = []
        self.state = {}
        
    def add_turn(self, role, content):
        """添加对话轮次"""
        self.history.append({"role": role, "content": content})
        self.update_dialogue_state()
        
    def update_dialogue_state(self):
        """更新对话状态表示"""
        # 提取关键信息更新对话状态
        self.state = self.model.extract_dialogue_state(
            history=self.history,
            schema=self.schema
        )
        
    def generate_sql(self, max_new_tokens=500, temperature=0.1):
        """生成SQL查询"""
        prompt = self.model.build_multiturn_prompt(
            history=self.history,
            schema=self.schema,
            dialogue_state=self.state
        )
        
        response = self.model.generate(
            prompt=prompt,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            num_beams=5,
            eos_token_id=self.model.tokenizer.eos_token_id
        )
        
        sql_query = self.extract_sql(response)
        return sql_query
        
    def extract_sql(self, response):
        """从模型输出中提取SQL"""
        # 提取```sql和```之间的内容
        sql_start = response.find("```sql") + 6
        sql_end = response.find("```", sql_start)
        return response[sql_start:sql_end].strip()
# class DialogueCache:
#     def __init__(self, max_size=100):
#         self.cache = {}
#         self.max_size = max_size
        
#     def get_key(self, history, schema_hash):
#         """生成缓存键"""
#         history_hash = hash(str(history[-3:]))  # 只考虑最近3轮对话
#         return f"{schema_hash}_{history_hash}"
        
#     def cache_response(self, history, schema, response):
#         """缓存生成结果"""
#         schema_hash = hash(schema)
#         key = self.get_key(history, schema_hash)
        
#         # 缓存满时移除最旧条目
#         if len(self.cache) >= self.max_size:
#             oldest_key = next(iter(self.cache.keys()))
#             del self.cache[oldest_key]
            
#         self.cache[key] = response
        
#     def get_cached_response(self, history, schema):
#         """获取缓存结果"""
#         schema_hash = hash(schema)
#         key = self.get_key(history, schema_hash)
#         return self.cache.get(key, None)

# def validate_and_fix_sql(sql, schema):
#     """验证并修复SQL"""
#     try:
#         # 1. 语法验证
#         parsed = sqlglot.parse_one(sql)
        
#         # 2. 表和列存在性检查
#         validator = SQLValidator(schema)
#         errors = validator.validate(parsed)
        
#         if errors:
#             # 3. 自动修复简单错误
#             fixed_sql = auto_fix_sql(sql, errors)
#             return fixed_sql, True
            
#         return sql, False
        
#     except Exception as e:
#         # 语法错误，尝试修复
#         error_msg = str(e)
#         fixed_sql = attempt_recovery(sql, error_msg)
#         return fixed_sql, True

# def is_sql_safe(sql):
#     """检查SQL安全性"""
#     dangerous_patterns = [
#         r"DROP\s+(TABLE|DATABASE)",
#         r"TRUNCATE\s+TABLE",
#         r"ALTER\s+TABLE",
#         r"INSERT\s+INTO",
#         r"UPDATE\s+.*SET",
#         r"DELETE\s+FROM",
#         r"EXEC\s*\(",
#         r"UNION\s+ALL",
#         r"OR\s+1=1"
#     ]
    
#     for pattern in dangerous_patterns:
#         if re.search(pattern, sql, re.IGNORECASE):
#             return False
            
#     return True

# 初始化对话管理器
manager = DialogueManager(model, schema)
 
# 第一轮对话
manager.add_turn("user", "2023年各地区的销售额是多少？")
sql1 = manager.generate_sql()
print(f"生成SQL 1:\n{sql1}")
 
# 执行SQL并获取结果（实际应用中需连接数据库）
result1 = "华北: 1200万, 华东: 1800万, 华南: 950万, 西部: 780万"
manager.add_turn("assistant", f"{sql1}\n\n查询结果:\n{result1}")
 
# 第二轮对话 - 追问细节
manager.add_turn("user", "华东地区中，哪个季度销售额最高？环比增长多少？")
sql2 = manager.generate_sql()
print(f"生成SQL 2:\n{sql2}")
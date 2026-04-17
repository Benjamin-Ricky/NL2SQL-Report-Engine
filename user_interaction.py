from field_options import FieldOptionsMapper

def get_user_confirmation(options, category_name, field_names=None):
    """
    获取用户对选项的确认
    
    Args:
        options: 选项列表
        category_name: 类别名称
        field_names: 对应的字段名列表，用于特殊字段处理
    
    Returns:
        选择的选项列表
    """
    field_mapper = FieldOptionsMapper(model_name="qwen2.5-coder:32b")
    
    # 检查是否有需要特殊处理的字段
    special_fields = []
    if field_names:
        special_fields = [field for field in field_names if field_mapper.is_special_field(field)]
    
    # 如果有特殊字段，使用友好选项
    if special_fields:
        for field in special_fields:
            # 获取字段可能的值列表（如果有的话）
            field_values = None
            if options and isinstance(options, list):
                # 尝试从选项中提取字段值
                field_values = [opt for opt in options if opt.startswith(field + "=")]
                if field_values:
                    # 提取等号后面的值
                    field_values = [val.split("=")[1] for val in field_values]
            
            # 获取友好选项，传入字段值列表
            friendly_options = field_mapper.get_display_options(field, field_comment="", field_values=field_values)
            if friendly_options:
                print(f"\n请为{field}选择一个选项:")
                for i, option in enumerate(friendly_options, 1):
                    print(f"{i}. {option}")
                
                print("请输入您选择的选项编号:")
                user_input = input()
                
                try:
                    selected_index = int(user_input.strip()) - 1
                    if 0 <= selected_index < len(friendly_options):
                        selected_option = friendly_options[selected_index]
                        print(f"已选择: {selected_option}")
                        # 返回选择的友好选项和对应的字段
                        return [{"field": field, "option": selected_option}]
                except ValueError:
                    print("输入无效，使用默认选项")
                    default_option = field_mapper.get_default_option(field, field_comment="", field_values=field_values)
                    print(f"已选择默认选项: {default_option}")
                    return [{"field": field, "option": default_option}]
    
    # 常规字段处理
    print(f"\n请确认{category_name}选项:")
    for i, option in enumerate(options, 1):
        print(f"{i}. {option}")
    
    print("请输入您选择的选项编号(多个选项用逗号分隔，输入0表示全选，输入-1表示不选):")
    user_input = input()
    
    if user_input.strip() == "0":
        return options
    elif user_input.strip() == "-1":
        return []
    
    selected_indices = [int(idx.strip()) - 1 for idx in user_input.split(",") if idx.strip().isdigit()]
    return [options[i] for i in selected_indices if 0 <= i < len(options)]

def handle_field_confirmation_loop(match_result):
    """处理字段确认循环"""
    # 直接返回match_result，因为它已经是完整的AST程序结构
    if isinstance(match_result, dict) and "type" in match_result and match_result["type"] == "Program":
        print("✅ 字段确认完成")
        return match_result
    
    # 如果不是程序结构，则创建一个空的程序结构
    ast = match_result.get("ast", {})
    field_categories = match_result.get("field_categories", {})
    field_mapper = FieldOptionsMapper(model_name="qwen2.5-coder:32b")
    sql_conditions = []
    
    # 循环确认过程
    print("\n===== 第二轮：口径确认流程 =====")
    
    # 处理时间类字段
    if "time" in field_categories and field_categories["time"]:
        time_options = field_categories["time"]
        time_fields = field_categories.get("time_fields", [])
        
        if time_fields:
            for field in time_fields:
                # 获取字段可能的值
                field_values = []
                for option in time_options:
                    if option.startswith(field + "="):
                        value = option.split("=")[1]
                        if value not in field_values:
                            field_values.append(value)
                
                # 获取用户友好选项
                field_comment = next((opt.split("=")[1] for opt in time_options if opt.startswith(field + "=")), "")
                friendly_options = field_mapper.get_display_options(field, field_comment=field_comment, field_values=field_values)
                
                if friendly_options:
                    print(f"\n请为时间字段 {field} 选择一个选项:")
                    for i, option in enumerate(friendly_options, 1):
                        print(f"{i}. {option}")
                    
                    print("请输入您选择的选项编号:")
                    option_input = input()
                    
                    try:
                        selected_index = int(option_input.strip()) - 1
                        if 0 <= selected_index < len(friendly_options):
                            selected_option = friendly_options[selected_index]
                            print(f"已选择: {selected_option}")
                            
                            # 获取SQL条件
                            sql_condition = field_mapper.get_sql_condition(field, selected_option)
                            if sql_condition:
                                sql_conditions.append(sql_condition)
                                print(f"添加SQL条件: {sql_condition}")
                    except ValueError:
                        print("输入无效，使用默认选项")
                        default_option = field_mapper.get_default_option(field, field_comment=field_comment, field_values=field_values)
                        print(f"已选择默认选项: {default_option}")
                        
                        # 获取SQL条件
                        sql_condition = field_mapper.get_sql_condition(field, default_option)
                        if sql_condition:
                            sql_conditions.append(sql_condition)
                            print(f"添加SQL条件: {sql_condition}")
    
    # 处理其他类字段
    other_categories = ["metrics", "grouping", "comparison", "others"]
    for category in other_categories:
        if category in field_categories and field_categories[category]:
            category_options = field_categories[category]
            fields_key = f"{category}_fields"
            category_fields = field_categories.get(fields_key, [])
            
            if category_fields:
                for field in category_fields:
                    # 获取字段可能的值
                    field_values = []
                    for option in category_options:
                        if option.startswith(field + "="):
                            value = option.split("=")[1]
                            if value not in field_values:
                                field_values.append(value)
                    
                    # 获取字段描述
                    field_comment = next((opt.split("=")[1] for opt in category_options if opt.startswith(field + "=")), "")
                    
                    # 获取用户友好选项
                    friendly_options = field_mapper.get_display_options(field, field_comment=field_comment, field_values=field_values)
                    
                    if friendly_options:
                        print(f"\n请为{category}字段 {field} 选择一个选项:")
                        for i, option in enumerate(friendly_options, 1):
                            print(f"{i}. {option}")
                        
                        print("请输入您选择的选项编号:")
                        option_input = input()
                        
                        try:
                            selected_index = int(option_input.strip()) - 1
                            if 0 <= selected_index < len(friendly_options):
                                selected_option = friendly_options[selected_index]
                                print(f"已选择: {selected_option}")
                                
                                # 获取SQL条件
                                sql_condition = field_mapper.get_sql_condition(field, selected_option)
                                if sql_condition:
                                    sql_conditions.append(sql_condition)
                                    print(f"添加SQL条件: {sql_condition}")
                        except ValueError:
                            print("输入无效，使用默认选项")
                            default_option = field_mapper.get_default_option(field, field_comment=field_comment, field_values=field_values)
                            print(f"已选择默认选项: {default_option}")
                            
                            # 获取SQL条件
                            sql_condition = field_mapper.get_sql_condition(field, default_option)
                            if sql_condition:
                                sql_conditions.append(sql_condition)
                                print(f"添加SQL条件: {sql_condition}")
    
    # 将SQL条件添加到AST中
    if sql_conditions:
        print("\n添加的SQL条件:")
        for condition in sql_conditions:
            print(f"- {condition}")
        # 这里可以将条件添加到AST中
        if "where_conditions" not in ast:
            ast["where_conditions"] = []
        ast["where_conditions"].extend(sql_conditions)
    
    print("✅ 字段确认完成")
    return ast
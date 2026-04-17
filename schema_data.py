#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
schema_data.py —— 数据库Schema模拟数据

模拟长洲船闸相关的数据库表结构，包含表名、字段名和注释信息。
"""

# 模拟数据库Schema数据
DATABASE_SCHEMA = {
    "tables": [
        {
            "name": "ZH_ADS.ADS_HYDROLOGICAL_REAL_TIME_DATA",
            "comment": "过闸状态检测-水文信息-水文即时信息",
            "fields": [
                {"name": "ID", "type": "VARCHAR(100)", "comment": "ID"},
                {"name": "SHIPLOCK_NAME", "type": "VARCHAR(100)", "comment": "船闸名称"},
                {"name": "SHIPLOCK_ID", "type": "VARCHAR(100)", "comment": "船闸ID"},
                {"name": "CREATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "创建时间"},
                {"name": "UPDATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "修改时间"},
                {"name": "AFFILIATION_DATE", "type": "VARCHAR(100)", "comment": "所属日期（YYYY-MM-DD）"},
                {"name": "UPPER_WATER_LEVEL", "type": "VARCHAR(100)", "comment": "坝上水位(单位：M)"},
                {"name": "LOWER_WATER_LEVEL", "type": "VARCHAR(100)", "comment": "坝下水位(单位：M)"},
                {"name": "INFLOW_FLOW", "type": "VARCHAR(100)", "comment": "入库流量(单位：M³/S)"},
                {"name": "OUTFLOW_FLOW", "type": "VARCHAR(100)", "comment": "出库流量(单位：M³/S)"},
                {"name": "LOWER_MIN_CHANNEL_DEPTH", "type": "VARCHAR(100)", "comment": "坝下最小航道水深"},
                {"name": "STATISTICS_PERIOD", "type": "VARCHAR(100)", "comment": "所属时点，代表几时"},
                {"name": "UPPER_PRE_SHIPS", "type": "VARCHAR(100)", "comment": "上行预报到船舶数量"},
                {"name": "LOWER_PRE_SHIPS", "type": "VARCHAR(100)", "comment": "下行预报到船舶数量"}
            ]
        },
        {
            "name": "ZH_DWS.DWS_SHIPLOCK_DATA",
            "comment": "船舶过闸数据",
            "fields": [
                {"name": "ID", "type": "VARCHAR2(32)", "comment": "过闸信息id"},
                {"name": "STATION_ID", "type": "VARCHAR2(32)", "comment": "船闸站点id"},
                {"name": "PASS_WAY", "type": "VARCHAR2(255)", "comment": "方向：上行/下行"},
                {"name": "SHIP_NAME", "type": "VARCHAR2(255)", "comment": "船舶名称"},
                {"name": "SHIP_TYPE_NAME", "type": "VARCHAR2(255)", "comment": "船舶类型"},
                {"name": "SHIP_MMSI", "type": "VARCHAR2(255)", "comment": "船舶mmsi"},
                {"name": "CARGO_TYPE_NAME", "type": "VARCHAR2(255)", "comment": "货物类型"},
                {"name": "CURRSTATE_NAME", "type": "VARCHAR2(255)", "comment": "船舶状态 1-已报闸缴费；2-调度中（调往靠船墩）；4-已过闸"},
                {"name": "GATE_LINE_NAME", "type": "VARCHAR2(255)", "comment": "闸道名称"},
                {"name": "PASS_WATER_LINE", "type": "VARCHAR2(255)", "comment": "过闸实际池水深度"},
                {"name": "BASE_TONNAGE", "type": "VARCHAR2(255)", "comment": "船舶总吨"},
                {"name": "TONNAGE", "type": "VARCHAR2(255)", "comment": "船舶实际载重吨"},
                {"name": "MAX_WIDTH", "type": "VARCHAR2(32)", "comment": "宽度（米）"},
                {"name": "MOULD_DEPTH", "type": "VARCHAR2(255)", "comment": "型深（米）"},
                {"name": "BG_TIME", "type": "TIMESTAMP(39,6)", "comment": "报港时间"},
                {"name": "TURE_TIME", "type": "TIMESTAMP(39,6)", "comment": "原调时间"},
                {"name": "PASS_TIME", "type": "TIMESTAMP(39,6)", "comment": "过闸时间"},
                {"name": "WAIT_TIME", "type": "TIMESTAMP(39,6)", "comment": "待闸时间"},
                {"name": "GATE_NO", "type": "VARCHAR2(32)", "comment": "闸次"},
                {"name": "VESSEL_LENGTH", "type": "VARCHAR2(32)", "comment": "船舶长度"},
                {"name": "VESSEL_HEIGHT", "type": "VARCHAR2(32)", "comment": "船舶高度"},
                {"name": "PORT_OF_REGISTRY", "type": "VARCHAR2(255)", "comment": "船籍港"},
                {"name": "START_PORT", "type": "VARCHAR2(255)", "comment": "起始点"},
                {"name": "POINT_OF_ARR", "type": "VARCHAR2(255)", "comment": "抵达点"},
                {"name": "VOYAGE_ID", "type": "VARCHAR2(32)", "comment": "航班ID"},
                {"name": "UPDATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "更新时间"},
                {"name": "IMPORT_TIME", "type": "TIMESTAMP(39,6)", "comment": "导入时间"},
                {"name": "DATA_UPDATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "数据更新时间"},
                {"name": "CONNECTPHONE", "type": "VARCHAR2(32)", "comment": "联系方式"},
                {"name": "CARGO_CLASS_CODE", "type": "VARCHAR2(50)", "comment": "货物大类代码"},
                {"name": "CARGO_CLASS_NAME", "type": "VARCHAR2(100)", "comment": "货物大类名称"},
                {"name": "NCLS_CRRY_TNS", "type": "VARCHAR2(50)", "comment": "参考载重吨"},
                {"name": "SHIP_ID", "type": "VARCHAR2(50)", "comment": "船舶识别号"}
            ]
        },
        {
            "name": "ZH_DWS.DWS_SHIPLOCK_MIN_WATER_DEEPTH_CZ",
            "comment": "长洲坝下航道最小水深测报（爬取https://www.gxghj.cn/news-106830361115230208）",
            "fields": [
                {"name": "ID", "type": "NUMBER(19)", "comment": "主键"},
                {"name": "RELEASE_DATE", "type": "DATE(13)", "comment": "发布日期"},
                {"name": "HOUR_TIME", "type": "VARCHAR(10)", "comment": "时间"},
                {"name": "WATER_MIN_DEEPTH_YHDK", "type": "VARCHAR(255)", "comment": "航段最小水深（m）——长洲船闸下引航道口~桂江河口"},
                {"name": "WATER_MIN_DEEPTH_GJHK", "type": "VARCHAR(255)", "comment": "航段最小水深（m）——桂江河口~界首"},
                {"name": "WATER_LEVEL", "type": "VARCHAR(255)", "comment": "梧州水文站水位（m）"},
                {"name": "CREATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "创建时间"},
                {"name": "UPDATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "更新时间"}
            ]
        },
        {
            "name": "ZH_DWS.DWS_SHIPLOCK_WAIT_INFO_STAT",
            "comment": "待闸信息统计查询",
            "fields": [
                {"name": "ID", "type": "VARCHAR2(50)", "comment": "主键"},
                {"name": "NUM_DISPATCH_D", "type": "NUMERIC(6)", "comment": "下行预报到数"},
                {"name": "NUM_DISPATCH_U", "type": "NUMERIC(6)", "comment": "上行预报到数"},
                {"name": "NUM_QUEUE_D", "type": "NUMERIC(6)", "comment": "下行待闸数"},
                {"name": "NUM_QUEUE_U", "type": "NUMERIC(6)", "comment": "上行待闸数"},
                {"name": "SNID", "type": "VARCHAR2(50)", "comment": "船闸ID"},
                {"name": "SNNAME", "type": "VARCHAR2(50)", "comment": "船闸名称"},
                {"name": "STAT_DATE", "type": "TIMESTAMP(39,6)", "comment": "统计时刻"},
                {"name": "CREATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "创建时间"},
                {"name": "UPDATE_TIME", "type": "TIMESTAMP(39,6)", "comment": "更新时间"}
            ]
        }
    ]
}

# 站点编码映射
STATION_MAPPING = {
    "长洲": "CZ",
    "长洲船闸": "CZ",
    "长洲站": "CZ"
}

def get_schema_info():
    """获取完整的数据库Schema信息"""
    return DATABASE_SCHEMA

def set_schema_info(new_schema: dict):
    """运行时更新数据库Schema信息（来自达梦实时拉取）。"""
    global DATABASE_SCHEMA
    if isinstance(new_schema, dict) and "tables" in new_schema:
        DATABASE_SCHEMA = new_schema
    return DATABASE_SCHEMA

def get_station_mapping():
    """获取站点编码映射"""
    return STATION_MAPPING

def format_schema_for_llm():
    """格式化Schema信息供LLM使用"""
    schema_text = "数据库表结构信息：\n\n"
    
    for table in DATABASE_SCHEMA["tables"]:
        schema_text += f"表名：{table['name']}\n"
        schema_text += f"说明：{table['comment']}\n"
        schema_text += "字段：\n"
        
        for field in table['fields']:
            schema_text += f"  - {field['name']} ({field['type']}): {field['comment']}\n"
        
        schema_text += "\n"
    
    return schema_text

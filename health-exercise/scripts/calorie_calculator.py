
#!/usr/bin/env python3
"""
卡路里计算引擎 - 基于用户历史数据校准
用户：女，23岁，60kg，164cm
校准日期：2026-05-09
"""

import json
import math
import re
from pathlib import Path
from datetime import datetime

REF_DIR = Path(__file__).parent.parent / "reference"

def load_json(filename):
    try:
        with open(REF_DIR / filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

# 加载参考数据
MET_TABLE = load_json("met_table.json")
FOOD_DB = load_json("food_database.json")

# ============================================
# 用户校准系数表（核心！基于历史数据反推）
# ============================================
CALIBRATION_FACTORS = {
    # 有历史数据的运动（已校准）
    "游泳": 1.220,           # 4条记录，稳定
    "骑自行车": 0.460,        # 3条记录，Keep算法偏低
    "骑行": 0.460,           # 同骑自行车
    "户外跑步": 0.740,        # 1条记录
    "跑步": 0.740,           # 同户外跑步
    "慢跑": 0.700,
    "快跑": 0.800,
    "功能性训练": 0.690,      # 1条记录
    "力量训练": 0.690,        # 同功能性训练
    "健身": 0.800,           # 估算
    "普拉提": 1.670,         # 1条记录
    "瑜伽": 1.200,           # 参考普拉提，略低
    
    # 无历史数据的运动（基于MET标准+经验调整）
    "跳绳": 1.000,
    "HIIT": 0.900,
    "快走": 0.850,
    "散步": 0.900,
    "椭圆机": 0.900,
    "划船机": 0.900,
    "爬楼梯": 0.950,
    "动感单车": 0.850,
}

# 性别系数（基础代谢差异）
GENDER_FACTOR = {
    "female": 0.95,  # 女性基础代谢略低
    "male": 1.0
}

def calculate(params):
    """
    OpenClaw 调用入口
    params: dict 包含 type, data, user_config
    """
    calc_type = params.get("type")
    
    if calc_type == "exercise":
        return calc_exercise(params)
    elif calc_type == "food":
        return calc_food(params)
    elif calc_type == "weight":
        return calc_weight(params)
    else:
        return {"error": "未知计算类型"}

def calc_exercise(params):
    """
    运动卡路里计算（使用校准系数）
    """
    exercise_type = params.get("exercise_type", "跑步")
    duration = float(params.get("duration", 30))  # 分钟
    weight = float(params.get("user_weight", 60))  # kg
    gender = params.get("user_gender", "female")
    
    # 标准化运动名称
    exercise_type = normalize_exercise_name(exercise_type)
    
    # 获取 MET 值
    met = MET_TABLE.get(exercise_type, 5.0)
    
    # 获取校准系数（默认1.0，未校准的运动）
    calibration_factor = CALIBRATION_FACTORS.get(exercise_type, 1.0)
    
    # 性别系数
    gender_factor = GENDER_FACTOR.get(gender, 0.95)
    
    # 计算
    hours = duration / 60
    base_calories = met * weight * hours
    calibrated_calories = base_calories * calibration_factor * gender_factor
    
    # 生成公式说明
    formula = f"{exercise_type} MET{met} × {weight}kg × {hours}h × {calibration_factor:.3f} = {round(calibrated_calories)}kcal"
    
    return {
        "calories": round(calibrated_calories),
        "base_calories": round(base_calories),  # 未校准的标准值
        "met": met,
        "calibration_factor": calibration_factor,
        "gender_factor": gender_factor,
        "formula": formula,
        "exercise_type": exercise_type,
        "duration": duration,
        "is_calibrated": exercise_type in CALIBRATION_FACTORS and CALIBRATION_FACTORS[exercise_type] != 1.0
    }

def normalize_exercise_name(name):
    """标准化运动名称"""
    name_map = {
        "骑自行车": "骑自行车",
        "骑行": "骑自行车",
        "单车": "骑自行车",
        "户外跑步": "户外跑步",
        "跑步": "跑步",
        "慢跑": "慢跑",
        "快跑": "快跑",
        "游泳": "游泳",
        "功能性训练": "功能性训练",
        "力量训练": "力量训练",
        "健身": "健身",
        "普拉提": "普拉提",
        "瑜伽": "瑜伽",
        "跳绳": "跳绳",
        "HIIT": "HIIT",
        "快走": "快走",
        "散步": "散步",
        "椭圆机": "椭圆机",
        "划船机": "划船机",
        "爬楼梯": "爬楼梯",
        "动感单车": "动感单车",
    }
    return name_map.get(name, name)

def calc_food(params):
    """
    饮食卡路里计算
    """
    food_input = params.get("food_input", "")
    parsed = parse_food_input(food_input)
    
    total_calories = 0
    details = []
    unknown_items = []
    
    for item in parsed:
        name = item["name"]
        amount = item["amount"]
        unit = item["unit"]
        
        # 查数据库
        food_info = FOOD_DB.get(name)
        
        if food_info:
            base_cal = food_info["calories"]
            base_unit = food_info["unit"]
            alias_units = food_info.get("alias_units", [])
            
            # 判断单位是否匹配
            if unit == base_unit or unit in alias_units:
                cal = base_cal * amount
            elif unit in ["克", "g"] and base_unit in ["100g", "100克"]:
                # 用户输入克数，数据库是每100g
                cal = base_cal * (amount / 100)
            elif unit in ["斤"] and base_unit in ["100g", "100克"]:
                # 用户输入斤，1斤=500g
                cal = base_cal * (amount * 500 / 100)
            else:
                # 默认按倍数算（如"碗"对"碗"）
                cal = base_cal * amount
            
            total_calories += cal
            details.append({
                "name": name,
                "amount": amount,
                "unit": unit,
                "calories": round(cal),
                "source": "database",
                "category": food_info.get("category", "其他")
            })
        else:
            # 未知食物
            unknown_items.append(name)
            details.append({
                "name": name,
                "amount": amount,
                "unit": unit,
                "calories": None,
                "source": "unknown"
            })
    
    return {
        "total_calories": round(total_calories) if total_calories > 0 else None,
        "details": details,
        "unknown_items": unknown_items,
        "can_calculate": len(unknown_items) == 0
    }

def parse_food_input(text):
    """
    解析食物输入
    支持："红烧牛肉面半包 鸡蛋两个 米饭一碗 鸡胸肉100克"
    """
    items = []
    
    # 清理输入
    text = text.strip().replace("，", " ").replace(",", " ")
    
    # 按空格分割
    parts = text.split()
    
    for part in parts:
        # 匹配模式：食物名 + 数量 + 单位
        # 支持数字、中文数字、半
        match = re.match(
            r"(.+?)(\d+\.?\d*|半|一|两|三|四|五|六|七|八|九|十)([包个碗杯份片克g斤两毫升ml])",
            part
        )
        
        if match:
            name = match.group(1).strip()
            amount_str = match.group(2)
            unit = match.group(3)
            
            # 转换数量为数字
            amount_map = {
                "半": 0.5, "一": 1, "两": 2, "三": 3, "四": 4,
                "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10
            }
            
            if amount_str in amount_map:
                amount = amount_map[amount_str]
            else:
                try:
                    amount = float(amount_str)
                except ValueError:
                    amount = 1
            
            items.append({"name": name, "amount": amount, "unit": unit})
        else:
            # 无法解析，整体作为食物名，默认1份
            items.append({"name": part, "amount": 1, "unit": "份"})
    
    return items

def calc_weight(params):
    """
    体重记录处理
    """
    weight_input = params.get("weight_input", "0")
    unit = params.get("unit", "kg")
    
    # 统一转换为 kg
    if "斤" in unit:
        weight_kg = float(weight_input) * 0.5
        weight_jin = float(weight_input)
    else:
        weight_kg = float(weight_input)
        weight_jin = weight_kg * 2
    
    # 判断时段
    hour = datetime.now().hour
    if 6 <= hour < 12:
        period = "早"
    elif 18 <= hour < 24:
        period = "晚"
    else:
        period = "其他"
    
    return {
        "weight_kg": round(weight_kg, 1),
        "weight_jin": round(weight_jin, 1),
        "period": period,
        "hour": hour,
        "bmi": round(weight_kg / ((164/100) ** 2), 1) if weight_kg > 0 else None  # 基于身高164cm
    }

# ============================================
# 测试验证（用用户历史数据）
# ============================================
if __name__ == "__main__":
    print("=" * 60)
    print("【校准验证 - 用户历史记录】")
    print("=" * 60)
    
    test_cases = [
        {"type": "exercise", "exercise_type": "游泳", "duration": 30, "user_weight": 60, "user_gender": "female", "expected": 209},
        {"type": "exercise", "exercise_type": "骑自行车", "duration": 30, "user_weight": 60, "user_gender": "female", "expected": 113},
        {"type": "exercise", "exercise_type": "游泳", "duration": 40, "user_weight": 60, "user_gender": "female", "expected": 233},
        {"type": "exercise", "exercise_type": "户外跑步", "duration": 40, "user_weight": 60, "user_gender": "female", "expected": 246},
        {"type": "exercise", "exercise_type": "功能性训练", "duration": 37, "user_weight": 60, "user_gender": "female", "expected": 89},
        {"type": "exercise", "exercise_type": "骑自行车", "duration": 120, "user_weight": 60, "user_gender": "female", "expected": 354},
        {"type": "exercise", "exercise_type": "游泳", "duration": 60, "user_weight": 60, "user_gender": "female", "expected": 438},
        {"type": "exercise", "exercise_type": "普拉提", "duration": 60, "user_weight": 60, "user_gender": "female", "expected": 250},
        {"type": "exercise", "exercise_type": "游泳", "duration": 45, "user_weight": 60, "user_gender": "female", "expected": 413},
    ]
    
    total_error = 0
    for test in test_cases:
        result = calculate(test)
        error = abs(result["calories"] - test["expected"])
        total_error += error
        status = "✅" if error < 50 else "⚠️"
        calibrated = "【已校准】" if result["is_calibrated"] else ""
        print(f"{test['exercise_type']:8s} {test['duration']:3.0f}min | "
              f"预测:{result['calories']:4d} | 实际:{test['expected']:3d} | "
              f"误差:{error:4.1f} {status} {calibrated}")
    
    print(f"\n平均误差: {total_error/len(test_cases):.1f} kcal")
    
    print("\n" + "=" * 60)
    print("【饮食解析测试】")
    print("=" * 60)
    
    food_tests = [
        {"type": "food", "food_input": "红烧牛肉面半包 鸡蛋两个"},
        {"type": "food", "food_input": "米饭一碗 鸡胸肉100克 牛奶一杯"},
        {"type": "food", "food_input": "苹果一个 香蕉一根"},
    ]
    
    for test in food_tests:
        result = calculate(test)
        print(f"\n输入: {test['food_input']}")
        print(f"总卡路里: {result['total_calories']} kcal")
        for detail in result["details"]:
            cal = detail["calories"] if detail["calories"] else "未知"
            print(f"  - {detail['name']}: {detail['amount']}{detail['unit']} = {cal} kcal")
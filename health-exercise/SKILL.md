name: health-exercise
description: 在 Notion 中记录体重、运动和饮食数据，支持自动分类、卡路里估算和当日累计。基于用户历史数据校准的个人系数。
version: 1.0.0
author: your-name

triggers:
  # 体重：数字 + kg/公斤/斤
  - type: regex
    pattern: "(?<weight>\\d+\\.?\\d*)\\s*(kg|公斤|斤)"
    capture: weight, unit
    
  # 运动：类型 + 时长（支持多种表达）
  - type: regex
    pattern: "(?<exercise>游泳|骑自行车|骑行|户外跑步|跑步|慢跑|快跑|快走|功能性训练|力量训练|健身|普拉提|瑜伽|跳绳|HIIT|椭圆机|划船机|爬楼梯|动感单车)\\s*(?<duration>\\d+)\\s*(分钟|min|小时|h|km|公里|米|m)?"
    capture: exercise, duration, distance_unit
    
  # 饮食：吃了/早餐/午餐/晚餐 + 食物内容
  - type: regex
    pattern: "(吃了|早餐|午餐|晚餐|零食|加餐)\\s*(?<food>.+)"
    capture: food

skills:
  - notion-api

tools:
  - notion_create_page
  - notion_query_database

scripts:
  - path: scripts/calorie_calculator.py
    entry: calculate
    description: "基于校准系数的卡路里计算"

references:
  - path: reference/met_table.json
    description: "运动MET值表"
  - path: reference/food_database.json
    description: "常见中餐食物热量数据库"

# 用户配置（首次运行时设置）
config:
  - name: user_weight
    type: number
    description: "当前体重(kg)"
    default: 60
  - name: user_height
    type: number
    description: "身高(cm)"
    default: 164
  - name: user_age
    type: number
    description: "年龄"
    default: 23
  - name: user_gender
    type: string
    description: "性别"
    enum: [female, male]
    default: female
    
  # Notion 数据库 ID（必须配置）
  - name: notion_db_id
    type: string
    description: "Notion Health Log 数据库 ID"
    required: true

# 执行流程
---
# 执行流程

## 1. 分类判断
- **体重**：匹配数字 + 单位 → 进入体重流程
- **运动**：匹配运动关键词 → 进入运动流程  
- **饮食**：匹配食物关键词 → 进入饮食流程
- **无法分类**：回复"请补充说明是体重、运动还是饮食记录。体重格式：60kg；运动格式：跑步30分钟；饮食格式：吃了鸡蛋两个"

## 2. 体重记录
- 单位统一换算为 kg（1斤 = 0.5kg）
- 判断时段：06:00-11:00 为早，18:00-23:59 为晚
- 调用脚本 `calorie_calculator.py` (type=weight)
- 写入 Notion：
  - Name: "体重记录 - {日期} {时段}"
  - Date: 今日日期
  - Type: 体重
  - Weight(kg): 数值
  - Period: 早/晚

## 3. 运动记录
- 解析运动类型、时长（分钟）
- 调用脚本 `calorie_calculator.py` (type=exercise)
  - 传入：exercise_type, duration, user_weight, user_gender
  - 使用校准系数表计算卡路里
- 写入 Notion：
  - Name: "{运动类型} {时长}分钟"
  - Date: 今日日期
  - Type: 运动
  - Item: 运动类型
  - Amount: 时长
  - Unit: 分钟
  - Calories: 计算结果
  - Calories Formula: 显示公式（如 "游泳 MET6.0 × 60kg × 0.5h × 1.220 = 219kcal"）

## 4. 饮食记录
- 解析食物种类和数量
- 调用脚本 `calorie_calculator.py` (type=food)
  - 查询本地 food_database.json
  - 模糊匹配 + 数量计算
  - 返回：总卡路里 + 明细
- 写入 Notion：
  - Name: "饮食记录 - {日期}"
  - Date: 今日日期
  - Type: 饮食
  - Item: 食物清单
  - Amount: 总卡路里
  - Unit: kcal
  - Calories: 总卡路里
  - Details: 每种食物明细（JSON格式）

## 5. 当日累计查询
- 每次记录后，查询今日已有记录
- 汇总：运动总消耗、饮食总摄入、净卡路里
- 回复用户时附带当日汇总：
  "已记录跑步30分钟（246kcal）。今日累计：运动 246kcal，饮食 520kcal，净摄入 274kcal。"

## 6. 错误处理
- API 失败：保存到本地待同步队列，通知用户"Notion同步失败，已暂存，稍后手动同步"
- 食物未识别：回复"未找到'XXX'的热量数据，请补充或手动记录"
- 缺少用户配置：引导用户首次设置体重等参数
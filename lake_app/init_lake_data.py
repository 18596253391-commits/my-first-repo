"""
init_lake_data.py —— 武汉市水网水环境监测空间数据库（小组 MiniDB 引擎）

研究范围：武汉市域及紧邻的梁子湖、涨渡湖等水域（约 113.8–115.0°E、30.1–31.3°N）。
空间实体包括：
- 面：Lake 湖泊、Wetland 湿地、Reservoir 水库、Watershed 汇水片区；
- 线：RiverSegment 河流/渠道、MonitoringRoute 监测巡查路线；
- 点：Station 监测站、WaterFacility 取水口/排污口。

业务表保留原结构并包含前期追加字段：
Lake(平均/最大水深、蓄水量、水质类别)、Station(海拔、断面类型、监测频次)、
Task(采样方式、指标数)、WaterRecord(采样时间、数据来源、采样深度)、
Report(结论、综合水质类别、达标率)、Staff(职称)、Equipment(最近校准日期)、
三张 M:N 关联表的工作内容/使用时长/样品数量。

坐标、面积、水深、蓄水量等均为公开资料约数或示意值，不代表真实岸线与精确边界。

运行：
    python lake_app/init_lake_data.py        # 重建 lake_data（reset=True）
"""

from datetime import date, timedelta
import math
import os
import random
import shutil
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lake_data")


# =========================================================
# 几何工具
# =========================================================
def _make_point_wkt(lon: float, lat: float) -> str:
    return f"POINT({lon:.6f} {lat:.6f})"


def _make_line_wkt(points) -> str:
    coord_str = ", ".join(f"{x:.6f} {y:.6f}" for x, y in points)
    return f"LINESTRING({coord_str})"


def _make_polygon_from_points(points) -> str:
    if points[0] != points[-1]:
        points = list(points) + [points[0]]
    coord_str = ", ".join(f"{x:.6f} {y:.6f}" for x, y in points)
    return f"POLYGON(({coord_str}))"


def _irregular_polygon(lon: float, lat: float, rx: float, ry: float,
                       seed: int = 0, n: int = 10, jitter: float = 0.16) -> str:
    """生成确定性的不规则示意面（不是真实岸线）。"""
    rng = random.Random(9000 + seed)
    pts = []
    for k in range(n):
        ang = 2 * math.pi * k / n
        f = 1.0 + rng.uniform(-jitter, jitter)
        pts.append((lon + math.cos(ang) * rx * f,
                    lat + math.sin(ang) * ry * f))
    return _make_polygon_from_points(pts)


def _lake_half_side(area_km2: float) -> tuple[float, float]:
    """由面积估算示意椭圆的经向/纬向半径（度），并设置最小显示尺度。"""
    radius_km = math.sqrt(max(area_km2, 0.1) / math.pi)
    base = max(radius_km / 111.0 * 0.9, 0.006)
    return base * 1.25, base * 0.82


def _approx_length_km(points) -> float:
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += math.hypot(
            (x2 - x1) * 111.0 * math.cos(math.radians((y1 + y2) / 2)),
            (y2 - y1) * 111.0,
        )
    return round(total, 1)


# =========================================================
# 湖泊种子数据
# (ID, 名称, 省份, 经度, 纬度, 面积km2, 类型, 平均水深, 最大水深,
#  蓄水量亿m3, 水质类别, 海拔m)
# =========================================================
LAKE_SEED = [
    ("L001", "东湖", "湖北省武汉市", 114.385, 30.555, 33.90, "城市淡水湖", 2.5, 4.7, 0.85, "Ⅳ类", 21.0),
    ("L002", "汤逊湖", "湖北省武汉市", 114.375, 30.425, 47.60, "城市淡水湖", 2.1, 4.2, 1.00, "Ⅴ类", 20.0),
    ("L003", "后官湖", "湖北省武汉市", 114.085, 30.475, 37.50, "城市淡水湖", 2.8, 5.5, 1.05, "Ⅲ类", 22.0),
    ("L004", "鲁湖", "湖北省武汉市", 114.175, 30.225, 28.70, "淡水湖", 2.4, 4.8, 0.69, "Ⅳ类", 21.0),
    ("L005", "梁子湖", "湖北省武汉市/鄂州市", 114.555, 30.255, 271.00, "淡水湖", 3.1, 6.2, 8.40, "Ⅲ类", 20.0),
    ("L006", "南湖", "湖北省武汉市", 114.355, 30.485, 7.67, "城市淡水湖", 1.8, 3.6, 0.14, "Ⅳ类", 20.0),
    ("L007", "黄家湖", "湖北省武汉市", 114.285, 30.405, 8.50, "城市淡水湖", 2.0, 4.0, 0.17, "Ⅳ类", 20.0),
    ("L008", "青菱湖", "湖北省武汉市", 114.275, 30.435, 4.20, "城市淡水湖", 1.7, 3.2, 0.07, "Ⅳ类", 20.0),
    ("L009", "南太子湖", "湖北省武汉市", 114.275, 30.495, 6.80, "城市淡水湖", 1.9, 3.8, 0.13, "Ⅳ类", 20.0),
    ("L010", "严西湖", "湖北省武汉市", 114.525, 30.555, 11.80, "城市淡水湖", 2.2, 4.5, 0.26, "Ⅲ类", 21.0),
    ("L011", "野芷湖", "湖北省武汉市", 114.345, 30.475, 2.10, "城市淡水湖", 1.5, 3.0, 0.03, "Ⅴ类", 20.0),
    ("L012", "三角湖", "湖北省武汉市", 114.235, 30.505, 2.50, "城市淡水湖", 1.6, 3.2, 0.04, "Ⅳ类", 20.0),
    ("L013", "墨水湖", "湖北省武汉市", 114.255, 30.555, 3.40, "城市淡水湖", 1.8, 3.5, 0.06, "Ⅳ类", 20.0),
    ("L014", "沙湖", "湖北省武汉市", 114.335, 30.585, 3.20, "城市淡水湖", 1.7, 3.4, 0.05, "Ⅳ类", 20.0),
    ("L015", "严东湖", "湖北省武汉市", 114.585, 30.525, 10.20, "淡水湖", 2.6, 5.0, 0.27, "Ⅲ类", 21.0),
    ("L016", "武湖", "湖北省武汉市", 114.455, 30.725, 21.20, "淡水湖", 2.3, 4.6, 0.49, "Ⅳ类", 22.0),
    ("L017", "涨渡湖", "湖北省武汉市", 114.725, 30.625, 6.80, "淡水湖", 1.8, 3.6, 0.12, "Ⅳ类", 22.0),
    ("L018", "小奓湖", "湖北省武汉市", 113.985, 30.475, 8.20, "淡水湖", 2.5, 5.2, 0.21, "Ⅲ类", 23.0),
    ("L019", "官莲湖", "湖北省武汉市", 114.085, 30.385, 4.00, "淡水湖", 2.2, 4.4, 0.09, "Ⅲ类", 22.0),
    ("L020", "沉湖", "湖北省武汉市/孝感市", 113.935, 30.435, 12.50, "淡水湖", 2.0, 4.0, 0.25, "Ⅳ类", 23.0),
    ("L021", "西湖", "湖北省武汉市", 113.975, 30.585, 3.10, "淡水湖", 1.8, 3.5, 0.06, "Ⅳ类", 24.0),
    ("L022", "柴泊湖", "湖北省武汉市", 114.565, 30.835, 3.00, "城市淡水湖", 1.9, 3.8, 0.06, "Ⅳ类", 25.0),
    ("L023", "北太子湖", "湖北省武汉市", 114.265, 30.515, 1.50, "城市淡水湖", 1.5, 3.0, 0.02, "Ⅴ类", 20.0),
    ("L024", "龙阳湖", "湖北省武汉市", 114.225, 30.555, 1.50, "城市淡水湖", 1.4, 2.8, 0.02, "Ⅴ类", 20.0),
    ("L025", "金银湖", "湖北省武汉市", 114.185, 30.625, 1.40, "城市淡水湖", 1.6, 3.2, 0.02, "Ⅳ类", 21.0),
    ("L026", "北湖", "湖北省武汉市", 114.485, 30.655, 1.60, "城市淡水湖", 1.7, 3.3, 0.03, "Ⅳ类", 22.0),
    ("L027", "塔子湖", "湖北省武汉市", 114.285, 30.645, 0.30, "城市淡水湖", 1.2, 2.4, 0.004, "Ⅴ类", 21.0),
    ("L028", "菱角湖", "湖北省武汉市", 114.285, 30.605, 0.12, "城市淡水湖", 1.1, 2.0, 0.001, "Ⅳ类", 21.0),
    ("L029", "紫阳湖", "湖北省武汉市", 114.315, 30.545, 0.15, "城市淡水湖", 1.2, 2.2, 0.002, "Ⅳ类", 21.0),
    ("L030", "月湖", "湖北省武汉市", 114.285, 30.575, 0.70, "城市淡水湖", 1.4, 2.8, 0.01, "Ⅳ类", 20.0),
]

# 每湖监测站数量：10 个重点湖 6 站，12 个中型湖 4 站，8 个小型湖 3 站，共 132 站
STATION_NUM = {
    "L001": 6, "L002": 6, "L003": 6, "L004": 6, "L005": 6,
    "L006": 6, "L007": 6, "L008": 6, "L009": 6, "L010": 6,
    "L011": 4, "L012": 4, "L013": 4, "L014": 4, "L015": 4,
    "L016": 4, "L017": 4, "L018": 4, "L019": 4, "L020": 4,
    "L021": 4, "L022": 4,
    "L023": 3, "L024": 3, "L025": 3, "L026": 3,
    "L027": 3, "L028": 3, "L029": 3, "L030": 3,
}

STATION_TYPES = ["常规监测站", "自动监测站", "人工采样站", "综合监测站"]
SECTION_TYPES = ["对照断面", "控制断面", "削减断面", "入湖口断面", "出湖口断面"]
MONITOR_FREQUENCY = {
    "常规监测站": "每月1次",
    "自动监测站": "实时连续监测",
    "人工采样站": "每季度1次",
    "综合监测站": "每月1次",
}

# 湿地：(名称, 关联湖ID或None, 类型, 面积km2, 保护级别, 经度, 纬度, 说明)
WETLAND_SEED = [
    ("沉湖湿地", "L020", "湖泊湿地", 11.5, "国家级湿地自然保护区", 113.940, 30.430, "江汉平原典型淡水湖泊湿地"),
    ("涨渡湖湿地", "L017", "湖泊湿地", 23.8, "省级湿地自然保护区", 114.720, 30.620, "长江中游重要候鸟栖息湿地"),
    ("东湖湿地", "L001", "城市湖泊湿地", 10.2, "国家湿地公园", 114.395, 30.540, "东湖国家湿地公园核心区"),
    ("后官湖湿地", "L003", "城市湖泊湿地", 30.5, "国家湿地公园", 114.080, 30.470, "蔡甸区滨水湿地与生态缓冲带"),
    ("金银湖湿地", "L025", "城市湖泊湿地", 11.5, "国家城市湿地公园", 114.180, 30.620, "城市内河与湖泊复合湿地"),
    ("藏龙岛湿地", "L002", "湖泊湿地", 3.2, "国家湿地公园", 114.405, 30.415, "汤逊湖沿岸湿地与水生植物区"),
    ("杜公湖湿地", "L021", "湖泊湿地", 2.8, "国家湿地公园", 113.990, 30.620, "东西湖区小型湖泊湿地"),
    ("安山湿地", "L004", "沼泽湿地", 12.0, "国家湿地公园", 114.105, 30.255, "鲁湖周边沼泽与浅滩湿地"),
    ("梁子湖湿地", "L005", "湖泊湿地", 180.0, "省级湿地自然保护区", 114.555, 30.255, "梁子湖沿岸湿地与生物多样性保护区"),
    ("武湖湿地", "L016", "湖泊湿地", 15.6, "省级湿地保护区", 114.450, 30.720, "长江北岸通江湖泊湿地"),
    ("天兴洲湿地", None, "江心洲湿地", 26.0, "市级湿地保护小区", 114.360, 30.660, "长江江心洲滩涂与季节性淹没湿地"),
    ("墨水湖湿地", "L013", "城市湖泊湿地", 2.1, "城市湿地", 114.250, 30.550, "城市湖泊滨岸带湿地"),
    ("青菱湖湿地", "L008", "湖泊湿地", 3.6, "城市湿地", 114.280, 30.430, "青菱湖湖滨带与河口湿地"),
    ("黄家湖湿地", "L007", "城市湖泊湿地", 5.4, "城市湿地", 114.285, 30.405, "黄家湖沿岸生态修复湿地"),
]

# 水库：(名称, 所在区, 面积km2, 库容亿m3, 经度, 纬度, 说明)
RESERVOIR_SEED = [
    ("夏家寺水库（木兰湖）", "黄陂区", 16.0, 1.20, 114.550, 31.130, "黄陂北部大型水库，兼具供水与生态功能"),
    ("院基寺水库", "黄陂区", 3.2, 0.22, 114.430, 31.180, "黄陂北部山丘区中型水库"),
    ("梅店水库", "黄陂区", 4.6, 0.31, 114.330, 31.220, "滠水支流上的中型水库"),
    ("泥河水库", "黄陂区", 2.0, 0.14, 114.430, 31.080, "灌溉与防洪综合利用水库"),
    ("道观河水库", "新洲区", 4.5, 0.30, 114.860, 30.880, "新洲区东部重要水源地"),
    ("少潭河水库", "新洲区", 1.5, 0.10, 114.780, 30.820, "小型灌溉水库"),
    ("杨桥水库", "江夏区", 1.8, 0.12, 114.250, 30.205, "江夏南部山丘区水库"),
    ("官山水库", "蔡甸区", 2.2, 0.15, 113.950, 30.480, "蔡甸西部灌溉水库"),
]

# 取水口/排口：(名称, 类型, 关联湖ID或None, 经度, 纬度, 说明)
FACILITY_SEED = [
    ("汉口长江饮用水取水口", "饮用水取水口", None, 114.290, 30.590, "长江汉口段城市集中式饮用水源地"),
    ("武昌长江饮用水取水口", "饮用水取水口", None, 114.365, 30.575, "长江武昌段饮用水取水设施"),
    ("汉阳汉江饮用水取水口", "饮用水取水口", None, 114.245, 30.575, "汉江汉阳段取水口"),
    ("东湖饮用水取水口", "饮用水取水口", "L001", 114.395, 30.555, "东湖周边供水取水设施"),
    ("汤逊湖取水口", "饮用水取水口", "L002", 114.385, 30.425, "汤逊湖周边取水口"),
    ("后官湖取水口", "饮用水取水口", "L003", 114.090, 30.475, "后官湖水源取水设施"),
    ("梁子湖取水口", "饮用水取水口", "L005", 114.555, 30.255, "梁子湖沿岸取水口"),
    ("龙王嘴污水处理厂排口", "污水处理厂排口", "L001", 114.365, 30.520, "东湖流域污水处理厂尾水排放口"),
    ("三金潭污水处理厂排口", "污水处理厂排口", None, 114.225, 30.620, "府河沿岸城市污水处理厂排口"),
    ("黄家湖污水处理厂排口", "污水处理厂排口", "L007", 114.295, 30.400, "黄家湖流域尾水排放口"),
    ("青菱湖入河排污口", "入河排污口", "L008", 114.280, 30.445, "青菱湖周边雨水与达标尾水排口"),
    ("南湖入湖排污口", "入河排污口", "L006", 114.350, 30.475, "南湖流域截污后的溢流与尾水排口"),
    ("墨水湖排口", "入河排污口", "L013", 114.260, 30.550, "墨水湖周边合流制溢流排口"),
    ("汤逊湖排口", "入河排污口", "L002", 114.390, 30.415, "汤逊湖沿岸雨水排口"),
    ("涨渡湖入湖排口", "入河排污口", "L017", 114.720, 30.610, "涨渡湖周边农田退水与雨水排口"),
    ("沉湖入湖排口", "入河排污口", "L020", 113.950, 30.430, "沉湖周边农业面源汇入口"),
]

# 河流/渠道：(名称, 等级, 关联湖ID或None, 长度km, 折线点, 说明)
RIVER_SEED = [
    ("长江武汉城区段", "干流河段", None, 120.0,
     [(114.18, 30.55), (114.27, 30.58), (114.36, 30.60), (114.45, 30.64), (114.55, 30.68)],
     "长江穿武汉城区，是城市水网干流"),
    ("汉江武汉段", "干流河段", None, 62.0,
     [(113.92, 30.58), (114.05, 30.57), (114.17, 30.57), (114.28, 30.58)],
     "汉江在汉口南岸汇入长江"),
    ("府河武汉段", "一级支流", None, 58.0,
     [(113.86, 30.68), (114.00, 30.64), (114.12, 30.61), (114.22, 30.59)],
     "由东西湖方向汇入汉江/长江水系"),
    ("滠水下游段", "一级支流", None, 64.0,
     [(114.36, 31.10), (114.38, 30.92), (114.37, 30.78), (114.35, 30.68)],
     "黄陂区主要入江支流"),
    ("倒水河下游段", "一级支流", None, 72.0,
     [(114.76, 31.08), (114.74, 30.90), (114.70, 30.75), (114.65, 30.66)],
     "新洲区东部入江河流"),
    ("举水下游段", "一级支流", None, 82.0,
     [(114.98, 31.08), (114.90, 30.90), (114.82, 30.74), (114.72, 30.64)],
     "新洲区主要河流，经涨渡湖附近入江"),
    ("沙河", "一级支流", None, 42.0,
     [(114.68, 30.98), (114.62, 30.84), (114.57, 30.73), (114.52, 30.68)],
     "汇入举水/长江水系的小型支流"),
    ("通顺河", "一级支流", None, 48.0,
     [(113.90, 30.43), (114.02, 30.47), (114.12, 30.51), (114.20, 30.55)],
     "蔡甸区主要排水河道"),
    ("巡司河", "城市渠道", "L006", 16.0,
     [(114.32, 30.47), (114.31, 30.50), (114.30, 30.53), (114.30, 30.56)],
     "南湖片区连通长江的城市河道"),
    ("黄孝河", "城市渠道", None, 13.0,
     [(114.28, 30.63), (114.29, 30.60), (114.31, 30.57), (114.32, 30.55)],
     "汉口北部主要排水渠"),
    ("青菱河", "城市渠道", "L008", 18.0,
     [(114.27, 30.42), (114.28, 30.45), (114.30, 30.49), (114.31, 30.52)],
     "青菱湖连通南湖/长江的排水河道"),
    ("汤逊湖出水渠", "城市渠道", "L002", 22.0,
     [(114.38, 30.40), (114.40, 30.45), (114.41, 30.50), (114.42, 30.55)],
     "汤逊湖排涝与生态补水通道"),
    ("东湖港", "城市渠道", "L001", 9.0,
     [(114.40, 30.55), (114.39, 30.57), (114.38, 30.59)],
     "东湖与长江之间的连通港渠"),
    ("沙湖港", "城市渠道", "L014", 6.0,
     [(114.34, 30.58), (114.34, 30.60), (114.33, 30.62)],
     "沙湖排水通道"),
    ("墨水湖连通渠", "城市渠道", "L013", 7.0,
     [(114.25, 30.55), (114.26, 30.57), (114.27, 30.58)],
     "墨水湖与汉江/长江水系连通渠"),
    ("后官湖出水河", "一级支流", "L003", 24.0,
     [(114.08, 30.47), (114.12, 30.50), (114.16, 30.53), (114.20, 30.56)],
     "后官湖向汉江方向的出水河道"),
    ("鲁湖出水港", "一级支流", "L004", 26.0,
     [(114.18, 30.23), (114.20, 30.30), (114.23, 30.37), (114.25, 30.42)],
     "鲁湖经青菱湖方向排入长江"),
    ("梁子湖长港", "一级支流", "L005", 46.0,
     [(114.55, 30.25), (114.53, 30.32), (114.50, 30.39), (114.46, 30.47), (114.43, 30.53)],
     "梁子湖经长港排入长江"),
    ("涨渡湖进水渠", "人工河道", "L017", 18.0,
     [(114.72, 30.62), (114.70, 30.66), (114.67, 30.70), (114.64, 30.73)],
     "涨渡湖与举水/长江连通的引水渠道"),
    ("武湖引水渠", "人工河道", "L016", 14.0,
     [(114.45, 30.72), (114.43, 30.70), (114.41, 30.68), (114.39, 30.66)],
     "武湖灌溉与生态补水渠道"),
    ("柴泊湖港", "城市渠道", "L022", 11.0,
     [(114.56, 30.83), (114.57, 30.80), (114.58, 30.76), (114.58, 30.72)],
     "柴泊湖排水港渠"),
    ("小奓湖连通河", "城市渠道", "L018", 16.0,
     [(113.98, 30.48), (114.02, 30.49), (114.06, 30.50), (114.10, 30.52)],
     "小奓湖与通顺河水系连通河道"),
    ("官莲湖出水渠", "城市渠道", "L019", 13.0,
     [(114.08, 30.38), (114.11, 30.41), (114.14, 30.44), (114.17, 30.47)],
     "官莲湖排水渠道"),
    ("沉湖排水河", "一级支流", "L020", 20.0,
     [(113.93, 30.43), (113.97, 30.45), (114.01, 30.47), (114.05, 30.49)],
     "沉湖周边排涝河道"),
    ("严西湖出水港", "城市渠道", "L010", 12.0,
     [(114.52, 30.55), (114.50, 30.58), (114.47, 30.60)],
     "严西湖与长江连通港渠"),
    ("严东湖排水渠", "城市渠道", "L015", 10.0,
     [(114.58, 30.52), (114.56, 30.55), (114.53, 30.58)],
     "严东湖周边排涝渠"),
    ("北湖港", "城市渠道", "L026", 9.0,
     [(114.48, 30.65), (114.45, 30.64), (114.42, 30.62), (114.40, 30.60)],
     "北湖排水通道"),
    ("塔子湖渠", "城市渠道", "L027", 5.0,
     [(114.28, 30.64), (114.29, 30.62), (114.29, 30.60)],
     "塔子湖与黄孝河水系连通渠"),
]

# 汇水片区/流域：(名称, 代表湖ID, 面积km2, 中心经纬度, 经向半径, 纬向半径, 说明)
WATERSHED_SEED = [
    ("长江武汉干流汇水片区", "L001", 18500.0, 114.38, 30.62, 0.24, 0.10, "长江武汉段两侧汇水范围（示意）"),
    ("汉江武汉汇水片区", "L013", 9800.0, 114.12, 30.58, 0.18, 0.08, "汉江下游武汉段汇水范围（示意）"),
    ("府河流域武汉片区", "L025", 2600.0, 114.02, 30.64, 0.13, 0.10, "府河武汉段汇水范围"),
    ("滠水流域", "L016", 2300.0, 114.38, 30.90, 0.10, 0.20, "滠水黄陂段流域范围"),
    ("倒水河流域", "L017", 1700.0, 114.72, 30.88, 0.09, 0.19, "倒水新洲段流域范围"),
    ("举水流域", "L022", 3200.0, 114.86, 30.84, 0.11, 0.21, "举水新洲段流域范围"),
    ("东湖汇水片区", "L001", 187.0, 114.385, 30.555, 0.085, 0.065, "东湖流域汇水范围（示意）"),
    ("汤逊湖汇水片区", "L002", 240.0, 114.38, 30.43, 0.105, 0.085, "汤逊湖流域汇水范围（示意）"),
    ("后官湖汇水片区", "L003", 210.0, 114.085, 30.475, 0.10, 0.08, "后官湖流域汇水范围"),
    ("梁子湖流域武汉片区", "L005", 1200.0, 114.55, 30.28, 0.15, 0.13, "梁子湖跨区域流域的武汉部分"),
    ("鲁湖汇水片区", "L004", 160.0, 114.18, 30.25, 0.09, 0.08, "鲁湖流域汇水范围"),
    ("涨渡湖汇水片区", "L017", 320.0, 114.72, 30.63, 0.085, 0.075, "涨渡湖及周边农田汇水范围"),
]


def init_lake_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    random.seed(20261220)
    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # =========================================================
    # 1. Lake
    # =========================================================
    lakes = []
    for idx, row in enumerate(LAKE_SEED):
        (lid, name, prov, lon, lat, area, ltype,
         mean_depth, max_depth, volume, quality, elevation) = row
        rx, ry = _lake_half_side(area)
        lakes.append({
            "Lake_ID": lid,
            "Lake_Name": name,
            "Province": prov,
            "Longitude": lon,
            "Latitude": lat,
            "Area_km2": area,
            "Lake_Type": ltype,
            "geom": _irregular_polygon(lon, lat, rx, ry, seed=idx),
            "Description": f"{name}水环境监测管理对象，湖界为示意边界",
            "Mean_Depth_m": mean_depth,
            "Max_Depth_m": max_depth,
            "Storage_Volume_100M_m3": volume,
            "Water_Quality_Category": quality,
            "_rx": rx,
            "_ry": ry,
            "_elevation": elevation,
        })

    db.create_table(
        "Lake",
        primary_key="Lake_ID",
        columns=[
            "Lake_ID", "Lake_Name", "Province", "Longitude", "Latitude",
            "Area_km2", "Lake_Type", "geom", "Description",
            "Mean_Depth_m", "Max_Depth_m", "Storage_Volume_100M_m3",
            "Water_Quality_Category",
        ],
        geom_col="geom",
    )
    db.insert_many("Lake", [{k: v for k, v in l.items() if not k.startswith("_")} for l in lakes])
    lake_by_id = {l["Lake_ID"]: l for l in lakes}

    # =========================================================
    # 1.1 Watershed 汇水片区
    # =========================================================
    watersheds = []
    for wi, (name, lake_id, area, lon, lat, rx, ry, desc) in enumerate(WATERSHED_SEED, start=1):
        watersheds.append({
            "Watershed_ID": f"W{wi:03d}",
            "Watershed_Name": name,
            "Lake_ID": lake_id,
            "Basin_Area_km2": area,
            "geom": _irregular_polygon(lon, lat, rx, ry, seed=100 + wi, n=9, jitter=0.12),
            "Description": desc,
        })

    db.create_table(
        "Watershed",
        primary_key="Watershed_ID",
        columns=["Watershed_ID", "Watershed_Name", "Lake_ID", "Basin_Area_km2",
                 "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("Watershed", watersheds)

    # =========================================================
    # 1.2 Wetland 湿地
    # =========================================================
    wetlands = []
    for wi, (name, lake_id, wtype, area, level, lon, lat, desc) in enumerate(WETLAND_SEED, start=1):
        rx, ry = _lake_half_side(area)
        wetlands.append({
            "Wetland_ID": f"WTL{wi:03d}",
            "Wetland_Name": name,
            "Lake_ID": lake_id,
            "Wetland_Type": wtype,
            "Area_km2": area,
            "Protection_Level": level,
            "geom": _irregular_polygon(lon, lat, rx * 1.1, ry * 1.1, seed=200 + wi),
            "Description": desc,
        })

    db.create_table(
        "Wetland",
        primary_key="Wetland_ID",
        columns=["Wetland_ID", "Wetland_Name", "Lake_ID", "Wetland_Type",
                 "Area_km2", "Protection_Level", "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("Wetland", wetlands)

    # =========================================================
    # 1.3 Reservoir 水库
    # =========================================================
    reservoirs = []
    for ri, (name, district, area, volume, lon, lat, desc) in enumerate(RESERVOIR_SEED, start=1):
        rx, ry = _lake_half_side(area)
        reservoirs.append({
            "Reservoir_ID": f"RES{ri:03d}",
            "Reservoir_Name": name,
            "Location_District": district,
            "Area_km2": area,
            "Storage_Volume_100M_m3": volume,
            "geom": _irregular_polygon(lon, lat, rx, ry, seed=300 + ri),
            "Description": desc,
        })

    db.create_table(
        "Reservoir",
        primary_key="Reservoir_ID",
        columns=["Reservoir_ID", "Reservoir_Name", "Location_District",
                 "Area_km2", "Storage_Volume_100M_m3", "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("Reservoir", reservoirs)

    # =========================================================
    # 2. Station（共 132 个）
    # =========================================================
    stations = []
    for lake_idx, lake in enumerate(lakes):
        n = STATION_NUM[lake["Lake_ID"]]
        for j in range(n):
            angle = 2 * math.pi * j / n + (lake_idx % 4) * 0.22
            radius = 0.56 + 0.16 * ((j * 37 + lake_idx) % 10) / 10.0
            dx = math.cos(angle) * lake["_rx"] * radius
            dy = math.sin(angle) * lake["_ry"] * radius
            lon = lake["Longitude"] + dx
            lat = lake["Latitude"] + dy
            stype = STATION_TYPES[j % len(STATION_TYPES)]
            stations.append({
                "Station_ID": f"S{lake_idx + 1:02d}{j + 1:02d}",
                "Station_Name": f"{lake['Lake_Name']}{SECTION_TYPES[j % len(SECTION_TYPES)]}",
                "Lake_ID": lake["Lake_ID"],
                "Longitude": round(lon, 6),
                "Latitude": round(lat, 6),
                "geom": _make_point_wkt(lon, lat),
                "Station_Type": stype,
                "Establish_Date": "2021-09-01",
                "Status": "正常运行",
                "Elevation_m": round(lake["_elevation"] + [0.2, -0.1, 0.15, -0.2, 0.05][j % 5], 1),
                "Section_Type": SECTION_TYPES[j % len(SECTION_TYPES)],
                "Monitor_Frequency": MONITOR_FREQUENCY[stype],
            })

    db.create_table(
        "Station",
        primary_key="Station_ID",
        columns=[
            "Station_ID", "Station_Name", "Lake_ID", "Longitude", "Latitude",
            "geom", "Station_Type", "Establish_Date", "Status",
            "Elevation_m", "Section_Type", "Monitor_Frequency",
        ],
        geom_col="geom",
    )
    db.insert_many("Station", stations)
    stations_by_lake = {}
    for st in stations:
        stations_by_lake.setdefault(st["Lake_ID"], []).append(st)

    # =========================================================
    # 2.1 MonitoringRoute（每湖一条闭环巡查路线）
    # =========================================================
    patrol_freq = ["每月1次", "每季度1次", "每半月1次"]
    routes = []
    for li, lake in enumerate(lakes):
        lake_stations = stations_by_lake[lake["Lake_ID"]]
        pts = [(s["Longitude"], s["Latitude"]) for s in lake_stations]
        seq = "→".join(s["Station_ID"] for s in lake_stations)
        routes.append({
            "Route_ID": f"MR{li + 1:03d}",
            "Route_Name": f"{lake['Lake_Name']}监测巡查路线",
            "Lake_ID": lake["Lake_ID"],
            "Station_Sequence": seq,
            "Route_Length_km": _approx_length_km(pts + [pts[0]]),
            "Patrol_Frequency": patrol_freq[li % len(patrol_freq)],
            "geom": _make_line_wkt(pts + [pts[0]]),
            "Description": f"沿{lake['Lake_Name']}各监测断面形成的闭环巡查路线",
        })

    db.create_table(
        "MonitoringRoute",
        primary_key="Route_ID",
        columns=["Route_ID", "Route_Name", "Lake_ID", "Station_Sequence",
                 "Route_Length_km", "Patrol_Frequency", "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("MonitoringRoute", routes)

    # =========================================================
    # 2.2 RiverSegment
    # =========================================================
    rivers = []
    for ri, (rname, rlevel, lake_id, length, pts, desc) in enumerate(RIVER_SEED, start=1):
        rivers.append({
            "River_ID": f"RIV{ri:03d}",
            "River_Name": rname,
            "River_Level": rlevel,
            "Lake_ID": lake_id,
            "Length_km": length,
            "geom": _make_line_wkt(pts),
            "Description": desc,
        })

    db.create_table(
        "RiverSegment",
        primary_key="River_ID",
        columns=["River_ID", "River_Name", "River_Level", "Lake_ID",
                 "Length_km", "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("RiverSegment", rivers)

    # =========================================================
    # 2.3 WaterFacility 取水口/排污口（点）
    # =========================================================
    facilities = []
    for fi, (fname, ftype, lake_id, lon, lat, desc) in enumerate(FACILITY_SEED, start=1):
        facilities.append({
            "Facility_ID": f"WF{fi:03d}",
            "Facility_Name": fname,
            "Facility_Type": ftype,
            "Lake_ID": lake_id,
            "Longitude": lon,
            "Latitude": lat,
            "geom": _make_point_wkt(lon, lat),
            "Description": desc,
        })

    db.create_table(
        "WaterFacility",
        primary_key="Facility_ID",
        columns=["Facility_ID", "Facility_Name", "Facility_Type", "Lake_ID",
                 "Longitude", "Latitude", "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("WaterFacility", facilities)

    # =========================================================
    # 3. Staff
    # =========================================================
    departments = ["水质监测部", "环境管理部", "数据分析部", "设备维护部", "综合管理部"]
    positions = ["监测工程师", "采样员", "数据分析员", "设备管理员", "项目负责人"]
    titles = ["助理工程师", "工程师", "高级工程师", "技术员", "技师"]

    staff_rows = []
    for i in range(30):
        staff_rows.append({
            "Staff_ID": f"STF{i + 1:03d}",
            "Staff_Name": f"工作人员{i + 1:02d}",
            "Gender": "男" if i % 2 == 0 else "女",
            "Department": departments[i % len(departments)],
            "Position": positions[i % len(positions)],
            "Phone": f"1380000{i + 1:04d}",
            "Hire_Date": str(date(2020, 1, 1) + timedelta(days=i * 80)),
            "Status": "在职",
            "Professional_Title": titles[i % len(titles)],
        })

    db.create_table(
        "Staff",
        primary_key="Staff_ID",
        columns=["Staff_ID", "Staff_Name", "Gender", "Department", "Position",
                 "Phone", "Hire_Date", "Status", "Professional_Title"],
    )
    db.insert_many("Staff", staff_rows)

    # =========================================================
    # 4. Equipment
    # =========================================================
    eq_types = [
        ("水质多参数分析仪", "WQ"),
        ("溶解氧测定仪", "DO"),
        ("pH测定仪", "PH"),
        ("浊度仪", "TB"),
        ("氨氮分析仪", "NH"),
    ]
    equipment_rows = []
    for i in range(35):
        eq_name, eq_code = eq_types[i % len(eq_types)]
        equipment_rows.append({
            "Equipment_ID": f"EQ{i + 1:03d}",
            "Equipment_Name": eq_name,
            "Equipment_Type": eq_code,
            "Model": f"MODEL-{2020 + i % 5}-{i + 1:02d}",
            "Manufacturer": ["国产设备A", "国产设备B", "环境仪器公司"][i % 3],
            "Purchase_Date": str(date(2021, 1, 1) + timedelta(days=i * 30)),
            "Status": "正常",
            "Unit": "台",
            "Last_Calibration_Date": str(date(2025, 1, 1) + timedelta(days=(i * 23) % 280)),
        })

    db.create_table(
        "Equipment",
        primary_key="Equipment_ID",
        columns=["Equipment_ID", "Equipment_Name", "Equipment_Type", "Model",
                 "Manufacturer", "Purchase_Date", "Status", "Unit",
                 "Last_Calibration_Date"],
    )
    db.insert_many("Equipment", equipment_rows)

    # =========================================================
    # 5. Task：每湖 3 期，共 90 期
    # =========================================================
    sampling_methods = [
        "现场采样与实验室分析",
        "自动监测与人工比对",
        "人工采样与现场测定",
    ]
    round_dates = [date(2025, 5, 15), date(2025, 8, 15), date(2025, 11, 15)]

    tasks = []
    tasks_by_lake = {lake["Lake_ID"]: [] for lake in lakes}
    task_no = 1
    for lake_idx, lake in enumerate(lakes):
        for r_idx, task_date in enumerate(round_dates):
            task = {
                "Task_ID": f"T{task_no:03d}",
                "Task_Name": f"{lake['Lake_Name']}第{r_idx + 1}期水质监测任务",
                "Lake_ID": lake["Lake_ID"],
                "Task_Type": "例行水质监测",
                "Start_Date": str(task_date),
                "End_Date": str(task_date + timedelta(days=35)),
                "Task_Leader": f"STF{(task_no - 1) % len(staff_rows) + 1:03d}",
                "Task_Status": "已完成",
                "Description": "湖泊常规水质采样、检测与数据整理",
                "Sampling_Method": sampling_methods[(task_no - 1) % len(sampling_methods)],
                "Indicator_Count": 12,
                "_lake_idx": lake_idx,
                "_round": r_idx,
            }
            tasks.append(task)
            tasks_by_lake[lake["Lake_ID"]].append(task)
            task_no += 1

    db.create_table(
        "Task",
        primary_key="Task_ID",
        columns=["Task_ID", "Task_Name", "Lake_ID", "Task_Type", "Start_Date",
                 "End_Date", "Task_Leader", "Task_Status", "Description",
                 "Sampling_Method", "Indicator_Count"],
    )
    db.insert_many("Task", [{k: v for k, v in t.items() if not k.startswith("_")} for t in tasks])

    # =========================================================
    # 6-8. 三张 M:N 关联表
    # =========================================================
    staff_tasks, eq_tasks, station_tasks = [], [], []
    st_id, eq_id, sn_id = 1, 1, 1
    role_work = {
        "任务负责人": "统筹现场采样、质量控制与监测报告编制",
        "采样人员": "负责水样采集、保存、运输及现场记录",
        "数据记录人员": "负责监测数据录入、校验与整理归档",
    }

    for task_idx, task in enumerate(tasks):
        for j in range(3):
            role = ["任务负责人", "采样人员", "数据记录人员"][j]
            staff_tasks.append({
                "ID": st_id,
                "Staff_ID": staff_rows[(task_idx * 3 + j) % len(staff_rows)]["Staff_ID"],
                "Task_ID": task["Task_ID"],
                "Assigned_Role": role,
                "Work_Hours": 8 + j * 2,
                "Work_Content": role_work[role],
            })
            st_id += 1

        for j in range(2):
            eq_tasks.append({
                "ID": eq_id,
                "Equipment_ID": equipment_rows[(task_idx * 2 + j) % len(equipment_rows)]["Equipment_ID"],
                "Task_ID": task["Task_ID"],
                "Usage_Purpose": ["现场采样", "水质检测"][j],
                "Usage_Status": "已使用",
                "Usage_Hours": 6.0 if j == 0 else 8.0,
            })
            eq_id += 1

        for st in stations_by_lake[task["Lake_ID"]]:
            station_tasks.append({
                "ID": sn_id,
                "Station_ID": st["Station_ID"],
                "Task_ID": task["Task_ID"],
                "Sampling_Status": "已完成",
                "Sample_Count": 8,
            })
            sn_id += 1

    db.create_table("Staff_Task", primary_key="ID",
                    columns=["ID", "Staff_ID", "Task_ID", "Assigned_Role",
                             "Work_Hours", "Work_Content"])
    db.insert_many("Staff_Task", staff_tasks)

    db.create_table("Equipment_Task", primary_key="ID",
                    columns=["ID", "Equipment_ID", "Task_ID", "Usage_Purpose",
                             "Usage_Status", "Usage_Hours"])
    db.insert_many("Equipment_Task", eq_tasks)

    db.create_table("Station_Task", primary_key="ID",
                    columns=["ID", "Station_ID", "Task_ID", "Sampling_Status", "Sample_Count"])
    db.insert_many("Station_Task", station_tasks)

    # =========================================================
    # 9. WaterRecord：每站每期 8 个采样日，共 132*3*8=3168 条
    # =========================================================
    def _quality(cod, ammonia, tp):
        if cod <= 3 and ammonia <= 0.15 and tp <= 0.05:
            return "较好"
        if cod <= 5 and ammonia <= 0.5 and tp <= 0.1:
            return "一般"
        return "需关注"

    def _indicator_ranges(category):
        if category == "Ⅰ类":
            return dict(ph=(7.0, 8.0), do=(7.5, 10.5), cod=(0.5, 2.0),
                        nh=(0.01, 0.08), tp=(0.005, 0.020), tn=(0.10, 0.45),
                        turb=(0.5, 4.0))
        if category == "Ⅱ类":
            return dict(ph=(7.0, 8.3), do=(6.5, 10.0), cod=(1.0, 3.0),
                        nh=(0.02, 0.15), tp=(0.010, 0.035), tn=(0.20, 0.70),
                        turb=(1.0, 7.0))
        if category == "Ⅲ类":
            return dict(ph=(7.1, 8.5), do=(5.5, 9.5), cod=(1.5, 4.0),
                        nh=(0.03, 0.25), tp=(0.015, 0.060), tn=(0.30, 1.00),
                        turb=(2.0, 11.0))
        if category == "Ⅴ类":
            return dict(ph=(7.2, 8.8), do=(3.8, 7.5), cod=(4.0, 8.5),
                        nh=(0.30, 1.05), tp=(0.080, 0.250), tn=(0.80, 2.20),
                        turb=(5.0, 22.0))
        return dict(ph=(7.2, 8.7), do=(4.5, 8.5), cod=(2.0, 5.5),
                    nh=(0.08, 0.50), tp=(0.025, 0.120), tn=(0.50, 1.50),
                    turb=(3.0, 16.0))

    seasonal_base = {5: 20.0, 8: 26.0, 11: 12.0}
    water_records = []
    rec_num = 1
    for task in tasks:
        lake = lake_by_id[task["Lake_ID"]]
        ind = _indicator_ranges(lake["Water_Quality_Category"])
        base_date = date.fromisoformat(task["Start_Date"])
        for st in stations_by_lake[task["Lake_ID"]]:
            for j in range(8):
                rdate = base_date + timedelta(days=j * 4)
                ph = round(random.uniform(*ind["ph"]), 2)
                do = round(random.uniform(*ind["do"]), 2)
                cod = round(random.uniform(*ind["cod"]), 2)
                ammonia = round(random.uniform(*ind["nh"]), 3)
                tp = round(random.uniform(*ind["tp"]), 3)
                tn = round(random.uniform(*ind["tn"]), 3)
                temp_base = seasonal_base.get(rdate.month, 18.0)
                temp = round(random.uniform(temp_base - 3.0, temp_base + 4.0), 1)
                turb = round(random.uniform(*ind["turb"]), 2)
                water_records.append({
                    "Record_ID": f"WR{rec_num:04d}",
                    "Station_ID": st["Station_ID"],
                    "Task_ID": task["Task_ID"],
                    "Record_Date": str(rdate),
                    "Record_Time": "09:00:00",
                    "Water_Temperature_C": temp,
                    "pH": ph,
                    "Dissolved_Oxygen_mg_L": do,
                    "CODMn_mg_L": cod,
                    "Ammonia_Nitrogen_mg_L": ammonia,
                    "Total_Phosphorus_mg_L": tp,
                    "Total_Nitrogen_mg_L": tn,
                    "Turbidity_NTU": turb,
                    "Water_Quality_Status": _quality(cod, ammonia, tp),
                    "Data_Source": "模拟监测数据",
                    "Sampling_Depth_m": round(0.3 + 0.1 * (j % 5), 1),
                })
                rec_num += 1

    db.create_table(
        "WaterRecord",
        primary_key="Record_ID",
        columns=[
            "Record_ID", "Station_ID", "Task_ID", "Record_Date", "Record_Time",
            "Water_Temperature_C", "pH", "Dissolved_Oxygen_mg_L", "CODMn_mg_L",
            "Ammonia_Nitrogen_mg_L", "Total_Phosphorus_mg_L", "Total_Nitrogen_mg_L",
            "Turbidity_NTU", "Water_Quality_Status", "Data_Source", "Sampling_Depth_m",
        ],
    )
    db.insert_many("WaterRecord", water_records)

    # =========================================================
    # 10. Report（与 Task 1:1，共 90 份）
    # =========================================================
    records_by_task = {}
    for wr in water_records:
        records_by_task.setdefault(wr["Task_ID"], []).append(wr)

    def _compliance_rate(category, task_no):
        base = {"Ⅰ类": 97.0, "Ⅱ类": 94.0, "Ⅲ类": 89.0,
                "Ⅳ类": 83.0, "Ⅴ类": 76.0}.get(category, 82.0)
        delta = ((task_no * 7) % 5 - 2) * 0.8
        return round(min(99.5, max(58.0, base + delta)), 1)

    reports = []
    for i, task in enumerate(tasks):
        rows = records_by_task.get(task["Task_ID"], [])
        category = lake_by_id[task["Lake_ID"]]["Water_Quality_Category"]
        rate = _compliance_rate(category, i + 1)
        if rate >= 90:
            conclusion = (
                f"本期共开展{len(rows)}项次水质监测，综合达标率{rate}%，"
                f"综合水质类别为{category}，湖区水质总体良好。"
            )
        elif rate >= 75:
            conclusion = (
                f"本期共开展{len(rows)}项次水质监测，综合达标率{rate}%，"
                f"综合水质类别为{category}，部分指标存在波动，"
                f"建议加强重点断面跟踪监测与污染溯源。"
            )
        else:
            conclusion = (
                f"本期共开展{len(rows)}项次水质监测，综合达标率{rate}%，"
                f"综合水质类别为{category}，部分指标超标，"
                f"建议加强污染源排查治理与加密监测。"
            )

        reports.append({
            "Report_ID": f"R{i + 1:03d}",
            "Task_ID": task["Task_ID"],
            "Report_Title": f"{lake_by_id[task['Lake_ID']]['Lake_Name']}水质监测报告",
            "Report_Date": task["End_Date"],
            "Lake_ID": task["Lake_ID"],
            "Record_Count": len(rows),
            "Report_Author": task["Task_Leader"],
            "Report_Status": "已完成",
            "Conclusion": conclusion,
            "Overall_Quality_Category": category,
            "Compliance_Rate_pct": rate,
        })

    db.create_table(
        "Report",
        primary_key="Report_ID",
        columns=["Report_ID", "Task_ID", "Report_Title", "Report_Date", "Lake_ID",
                 "Record_Count", "Report_Author", "Report_Status", "Conclusion",
                 "Overall_Quality_Category", "Compliance_Rate_pct"],
    )
    db.insert_many("Report", reports)

    # =========================================================
    # 视图
    # =========================================================
    db.create_view(
        view_name="v_alert_water_records",
        base_table="WaterRecord",
        columns=["Record_ID", "Station_ID", "Record_Date", "pH", "CODMn_mg_L",
                 "Total_Phosphorus_mg_L", "Water_Quality_Status"],
        filter_rule={"col": "Water_Quality_Status", "op": "==", "value": "需关注"},
    )
    db.create_view(
        view_name="v_large_lakes",
        base_table="Lake",
        columns=["Lake_ID", "Lake_Name", "Province", "Area_km2", "geom"],
        filter_rule={"col": "Area_km2", "op": ">=", "value": 8.0},
    )

    return db


def render_lake_map(db: Database, save_path: str) -> bool:
    """绘制武汉市水网多实体空间分布图。"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D

    fig, ax = plt.subplots(figsize=(9.5, 10.5))

    def draw_polygons(table, face, edge, alpha, lw, zorder):
        for row in db.select_all(table):
            g = Geometry.from_wkt(row["geom"])
            xs = [p[0] for p in g.coords]
            ys = [p[1] for p in g.coords]
            ax.fill(xs, ys, facecolor=face, edgecolor=edge, alpha=alpha,
                    linewidth=lw, zorder=zorder)

    # 1. 汇水片区
    draw_polygons("Watershed", "#8b5cf6", "#7c3aed", 0.08, 0.7, 1)
    # 2. 湿地
    draw_polygons("Wetland", "#22c55e", "#15803d", 0.24, 0.8, 2)
    # 3. 水库
    draw_polygons("Reservoir", "#14b8a6", "#0f766e", 0.28, 0.9, 3)
    # 4. 湖泊
    draw_polygons("Lake", "#38bdf8", "#0284c7", 0.34, 1.1, 4)

    # 主要湖泊标注
    for lake in db.select_all("Lake"):
        if lake["Area_km2"] >= 8.0:
            g = Geometry.from_wkt(lake["geom"])
            cx, cy = g.centroid()
            ax.annotate(lake["Lake_Name"], (cx, cy),
                        textcoords="offset points", xytext=(3, 3), fontsize=6.2,
                        color="#075985", zorder=8)

    # 5. 河流
    for rv in db.select_all("RiverSegment"):
        g = Geometry.from_wkt(rv["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        lw = 2.2 if rv["River_Level"] == "干流河段" else 1.25
        ax.plot(xs, ys, color="#0891b2", linewidth=lw, alpha=0.85, zorder=5)

    # 6. 巡查路线
    for rt in db.select_all("MonitoringRoute"):
        g = Geometry.from_wkt(rt["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#f97316", linewidth=1.0, linestyle="--",
                alpha=0.65, zorder=6)

    # 7. 取水/排口
    for fac in db.select_all("WaterFacility"):
        x, y = Geometry.from_wkt(fac["geom"]).coords[0]
        if "取水" in fac["Facility_Type"]:
            ax.scatter([x], [y], marker="s", c="#2563eb", s=20, zorder=8)
        else:
            ax.scatter([x], [y], marker="X", c="#dc2626", s=22, zorder=8)

    # 8. 监测站
    for st in db.select_all("Station"):
        x, y = Geometry.from_wkt(st["geom"]).coords[0]
        ax.scatter([x], [y], c="#ef4444", s=10, zorder=9)

    legend_handles = [
        Patch(facecolor="#8b5cf6", edgecolor="#7c3aed", alpha=0.20, label="汇水片区 Watershed"),
        Patch(facecolor="#22c55e", edgecolor="#15803d", alpha=0.35, label="湿地 Wetland"),
        Patch(facecolor="#14b8a6", edgecolor="#0f766e", alpha=0.40, label="水库 Reservoir"),
        Patch(facecolor="#38bdf8", edgecolor="#0284c7", alpha=0.45, label="湖泊 Lake"),
        Line2D([0], [0], color="#0891b2", lw=2, label="河流渠道 RiverSegment"),
        Line2D([0], [0], color="#f97316", lw=1.3, ls="--", label="巡查路线 MonitoringRoute"),
        Line2D([0], [0], marker="s", color="w", markerfacecolor="#2563eb",
               markersize=7, label="取水口"),
        Line2D([0], [0], marker="X", color="w", markerfacecolor="#dc2626",
               markersize=8, label="排污/排口"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#ef4444",
               markersize=6, label="监测站 Station"),
    ]

    ax.set_xlim(113.80, 115.02)
    ax.set_ylim(30.12, 31.30)
    ax.set_title("武汉市水网水环境监测空间实体分布图")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(handles=legend_handles, loc="lower right", fontsize=7.5, framealpha=0.92)

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 武汉水网监测地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_lake_db(reset=True)
    print(f"✅ 武汉市水网水环境数据库初始化完成！共 {len(db.tables)} 张表：")
    total = 0
    for tname in db.tables:
        cnt = len(db.select_all(tname))
        total += cnt
        print(f"  - {tname:<18} 记录数: {cnt}")
    print(f"  合计：{total} 条")
    render_lake_map(db, os.path.join(DATA_DIR, "lake_map.png"))

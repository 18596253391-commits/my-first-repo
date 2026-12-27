"""
init_lake_data.py —— 湖泊水环境监测信息管理系统（小组共用 MiniDB 引擎 · 数据扩充版）

在原 10 张表、原随机种子(20261220)生成数据的基础上扩充：
- 湖泊由 5 个增加到 20 个（新增 15 个真实湖泊，面积/坐标/水深/蓄水量为公开资料约数）；
- 监测站由 20 个增加到 80 个（每湖 4 个）；
- 工作人员 15→30，监测设备 20→35，监测任务 10→70，报告 10→70；
- 三张 M:N 关联表与水质记录同步扩充，水质记录 240→2640 条；
- 仅新增记录与字段，不新增数据表。

字段扩充（在原表结构上追加，均为可空/有默认值的纯新增列，不影响旧代码读取）：
- Lake：平均水深、最大水深、蓄水量(亿m³)、水质类别
- Station：海拔、断面类型、监测频次
- Task：采样方式、监测指标数
- WaterRecord：采样时间、数据来源、采样深度（补回原 LakeWaterDB 已有字段）
- Report：监测结论、综合水质类别、达标率(%)（补回原 LakeWaterDB 的 Conclusion）
- Staff：职称；Equipment：最近校准日期
- Staff_Task：工作内容；Equipment_Task：使用时长(小时)；Station_Task：样品数量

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


def _make_point_wkt(lon: float, lat: float) -> str:
    return f"POINT({lon:.6f} {lat:.6f})"


def _make_polygon_wkt(lon: float, lat: float, d: float = 0.12) -> str:
    pts = [
        (lon - d, lat - d),
        (lon + d, lat - d),
        (lon + d, lat + d),
        (lon - d, lat + d),
        (lon - d, lat - d),
    ]
    return _make_polygon_from_points(pts)


def _make_line_wkt(points) -> str:
    coord_str = ", ".join(f"{x:.6f} {y:.6f}" for x, y in points)
    return f"LINESTRING({coord_str})"


def _make_polygon_from_points(points) -> str:
    if points[0] != points[-1]:
        points = list(points) + [points[0]]
    coord_str = ", ".join(f"{x:.6f} {y:.6f}" for x, y in points)
    return f"POLYGON(({coord_str}))"


def _approx_length_km(points) -> float:
    """由经纬度折线估算长度（公里，仅用于演示）。"""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += math.hypot((x2 - x1) * 111.0 * math.cos(math.radians((y1 + y2) / 2)),
                            (y2 - y1) * 111.0)
    return round(total, 1)


# =========================================================
# 湖泊基础数据
# 前 5 个为原有湖泊（坐标、面积保持不变）；
# 后 15 个为新增真实湖泊，水深/蓄水量/水质类别为公开资料约数，仅用于教学演示。
# =========================================================
LAKE_SEED = [
    # id, 名称, 省份, 经度, 纬度, 面积km2, 类型, 平均水深m, 最大水深m, 蓄水量亿m3, 水质类别, 湖面海拔m
    ("L001", "呼伦湖", "内蒙古自治区", 117.400, 48.900, 2339.0, "淡水湖", 5.7, 8.0, 138.5, "Ⅳ类", 545.0),
    ("L002", "太湖", "江苏省", 120.200, 31.200, 2427.0, "淡水湖", 1.9, 3.0, 44.2, "Ⅳ类", 3.0),
    ("L003", "巢湖", "安徽省", 117.500, 31.600, 760.0, "淡水湖", 2.7, 5.0, 20.7, "Ⅳ类", 12.0),
    ("L004", "洞庭湖", "湖南省", 112.800, 29.300, 2625.0, "淡水湖", 6.4, 12.0, 167.0, "Ⅳ类", 33.0),
    ("L005", "鄱阳湖", "江西省", 116.200, 29.100, 3283.0, "淡水湖", 8.4, 25.1, 276.0, "Ⅳ类", 14.0),

    ("L006", "洪泽湖", "江苏省", 118.700, 33.300, 2069.0, "淡水湖", 1.5, 5.0, 31.27, "Ⅳ类", 12.5),
    ("L007", "南四湖", "山东省", 116.600, 34.600, 1266.0, "淡水湖", 2.0, 3.0, 14.58, "Ⅲ类", 33.0),
    ("L008", "洱海", "云南省", 100.180, 25.780, 252.0, "淡水湖", 10.5, 20.7, 28.8, "Ⅲ类", 1972.0),
    ("L009", "博斯腾湖", "新疆维吾尔自治区", 87.050, 42.020, 1064.0, "淡水湖", 7.0, 16.0, 73.03, "Ⅳ类", 1047.0),
    ("L010", "兴凯湖", "黑龙江省", 132.400, 45.300, 4380.0, "淡水湖", 4.5, 10.6, 175.0, "Ⅲ类", 68.0),
    ("L011", "千岛湖", "浙江省", 118.950, 29.600, 580.0, "淡水湖", 30.4, 108.0, 178.4, "Ⅰ类", 108.0),
    ("L012", "青海湖", "青海省", 100.150, 36.900, 4543.0, "咸水湖", 21.0, 32.8, 1050.0, "Ⅲ类", 3196.0),
    ("L013", "抚仙湖", "云南省", 102.900, 24.500, 212.0, "淡水湖", 95.0, 158.9, 189.0, "Ⅰ类", 1720.0),
    ("L014", "滇池", "云南省", 102.700, 24.800, 309.0, "淡水湖", 2.9, 8.0, 15.6, "Ⅳ类", 1887.0),
    ("L015", "洪湖", "湖北省", 113.450, 29.900, 348.0, "淡水湖", 1.35, 2.3, 7.5, "Ⅳ类", 25.0),
    ("L016", "梁子湖", "湖北省", 114.600, 30.250, 271.0, "淡水湖", 2.5, 5.0, 6.5, "Ⅲ类", 20.0),
    ("L017", "鄂陵湖", "青海省", 97.720, 34.920, 628.0, "淡水湖", 17.6, 30.7, 107.6, "Ⅰ类", 4268.0),
    ("L018", "扎陵湖", "青海省", 97.220, 34.920, 526.0, "淡水湖", 8.9, 13.1, 46.7, "Ⅰ类", 4294.0),
    ("L019", "泸沽湖", "云南省/四川省", 100.780, 27.700, 50.1, "淡水湖", 40.3, 93.5, 22.5, "Ⅰ类", 2690.0),
    ("L020", "阳澄湖", "江苏省", 120.720, 31.420, 120.0, "淡水湖", 1.7, 4.5, 3.4, "Ⅳ类", 3.0),
]

STATION_TYPES = ["常规监测站", "自动监测站", "人工采样站", "综合监测站"]
SECTION_TYPES = ["对照断面", "控制断面", "削减断面", "控制断面"]
MONITOR_FREQUENCY = {
    "常规监测站": "每月1次",
    "自动监测站": "实时连续监测",
    "人工采样站": "每季度1次",
    "综合监测站": "每月1次",
}
# 原有 5 个湖泊的站点相对偏移（保持原数据不变）
OLD_STATION_OFFSETS = [(-0.07, 0.05), (0.06, 0.04), (-0.04, -0.06), (0.08, -0.03)]
# 新增湖泊按湖体大小缩放的站点偏移（比例 × 多边形半边长）
NEW_STATION_FRACTIONS = [(-0.55, -0.30), (0.45, 0.28), (-0.28, 0.42), (0.50, -0.38)]


def _lake_polygon_half_side(area_km2: float) -> float:
    """由湖泊面积估算近似半径（度），作为简化面边界半边长。"""
    radius_km = math.sqrt(area_km2 / math.pi)
    return max(0.02, radius_km / 111.0 * 0.85)


# 各湖对应的流域面积（km²，公开资料约数；流域边界为示意多边形，非真实分水岭）
WATERSHED_AREA_KM2 = {
    "L001": 71400.0, "L002": 36900.0, "L003": 13486.0, "L004": 262800.0,
    "L005": 162225.0, "L006": 158000.0, "L007": 31700.0, "L008": 2565.0,
    "L009": 44000.0, "L010": 36400.0, "L011": 10442.0, "L012": 29661.0,
    "L013": 1084.0, "L014": 2920.0, "L015": 11547.0, "L016": 20826.0,
    "L017": 15000.0, "L018": 9000.0, "L019": 1714.0, "L020": 1600.0,
}

# 流域示意多边形的 8 个顶点径向抖动系数（确定性，避免随机改变原有数据序列）
_WS_JITTER = [1.00, 0.82, 1.14, 0.90, 1.08, 0.84, 1.16, 0.95]

# 主要入湖/出湖河流及河段（坐标为沿河道的近似折线，长度为估算值）
# (名称, 河流等级, 关联湖泊, 估算长度km, 折线点[(lon,lat),...], 说明)
RIVER_SEED = [
    ("赣江下游河段", "一级支流", "L005", 152.0,
     [(115.89, 28.68), (116.02, 28.95), (116.14, 29.22), (116.23, 29.68)],
     "经南昌至湖口注入鄱阳湖"),
    ("修水尾闾河段", "一级支流", "L005", 86.0,
     [(115.42, 29.12), (115.72, 29.20), (116.02, 29.22)],
     "在吴城附近汇入鄱阳湖"),
    ("湘江下游河段", "一级支流", "L004", 398.0,
     [(112.61, 26.90), (112.90, 27.55), (112.98, 28.20), (113.05, 28.80), (113.13, 29.37)],
     "经长沙至城陵矶注入洞庭湖"),
    ("沅江尾闾河段", "一级支流", "L004", 120.0,
     [(111.69, 29.05), (112.15, 29.12), (112.55, 29.08), (112.85, 29.02)],
     "在常德以下汇入洞庭湖"),
    ("裕溪河", "一级支流", "L003", 60.0,
     [(117.87, 31.45), (118.12, 31.38), (118.30, 31.32), (118.38, 31.30)],
     "巢湖经裕溪河汇入长江"),
    ("南淝河", "二级支流", "L003", 45.0,
     [(117.27, 31.86), (117.38, 31.72), (117.50, 31.60), (117.55, 31.52)],
     "合肥城区主要入巢湖河道"),
    ("淮河入湖水道", "干流河段", "L006", 70.0,
     [(118.45, 33.05), (118.62, 33.18), (118.78, 33.28), (118.95, 33.34)],
     "淮河中游经盱眙入洪泽湖"),
    ("苏北灌溉总渠", "人工河道", "L006", 168.0,
     [(118.92, 33.46), (119.45, 33.58), (119.95, 33.72), (120.30, 33.82)],
     "洪泽湖向东的灌溉与排洪通道"),
    ("西洱河", "一级支流", "L008", 23.0,
     [(100.22, 25.62), (100.27, 25.53), (100.33, 25.46), (100.36, 25.41)],
     "洱海出口河流，最终汇入澜沧江"),
    ("盘龙江", "一级支流", "L014", 28.0,
     [(102.72, 25.08), (102.71, 24.98), (102.70, 24.88), (102.70, 24.80)],
     "昆明主城区入滇池河道"),
    ("新安江下游河段", "一级支流", "L011", 96.0,
     [(118.33, 29.71), (118.55, 29.66), (118.78, 29.61), (118.95, 29.58)],
     "新安江汇入千岛湖（新安江水库）"),
    ("布哈河", "一级支流", "L012", 92.0,
     [(99.18, 37.32), (99.42, 37.18), (99.62, 37.05), (99.74, 36.97)],
     "青海湖西岸主要入湖河流"),
    ("乌尔逊河", "一级支流", "L001", 110.0,
     [(117.62, 48.58), (117.70, 48.30), (117.80, 48.05), (117.88, 47.88)],
     "连接呼伦湖与贝尔湖的通道河流"),
    ("开都河尾闾", "一级支流", "L009", 62.0,
     [(86.57, 42.08), (86.72, 42.04), (86.90, 42.02), (87.05, 42.00)],
     "焉耆盆地汇入博斯腾湖的主要河流"),
    ("穆棱河下游河段", "一级支流", "L010", 52.0,
     [(131.95, 45.34), (132.15, 45.28), (132.32, 45.27), (132.44, 45.31)],
     "穆棱河注入兴凯湖"),
    ("京杭运河（南四湖段）", "人工河道", "L007", 58.0,
     [(116.42, 34.98), (116.50, 34.80), (116.58, 34.62), (116.64, 34.48)],
     "京杭大运河穿越南四湖湖区"),
    ("内荆河（洪湖段）", "一级支流", "L015", 42.0,
     [(113.18, 29.86), (113.38, 29.91), (113.58, 29.90), (113.72, 29.84)],
     "洪湖周边主要排水河道"),
    ("梁子湖出水港", "一级支流", "L016", 32.0,
     [(114.55, 30.22), (114.62, 30.32), (114.68, 30.40), (114.72, 30.48)],
     "梁子湖经长港汇入长江"),
    ("娄江（阳澄湖段）", "人工河道", "L020", 40.0,
     [(120.74, 31.42), (120.88, 31.41), (121.02, 31.39), (121.14, 31.37)],
     "阳澄湖向东连通长江的排水河道"),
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
        half = 0.12 if idx < 5 else _lake_polygon_half_side(area)
        lakes.append({
            "Lake_ID": lid,
            "Lake_Name": name,
            "Province": prov,
            "Longitude": lon,
            "Latitude": lat,
            "Area_km2": area,
            "Lake_Type": ltype,
            "geom": _make_polygon_wkt(lon, lat, half),
            "Description": f"{name}水环境监测管理对象",
            "Mean_Depth_m": mean_depth,
            "Max_Depth_m": max_depth,
            "Storage_Volume_100M_m3": volume,
            "Water_Quality_Category": quality,
            "_half": half,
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

    # =========================================================
    # 1.1 Watershed 流域（Polygon，每湖对应一个示意流域）
    # =========================================================
    watersheds = []
    for li, lake in enumerate(lakes):
        half = lake["_half"]
        rx, ry = half * 2.9, half * 2.3
        ring = []
        for k in range(8):
            ang = 2 * math.pi * k / 8
            f = _WS_JITTER[(k + li) % len(_WS_JITTER)]
            ring.append((
                lake["Longitude"] + math.cos(ang) * rx * f,
                lake["Latitude"] + math.sin(ang) * ry * f,
            ))
        watersheds.append({
            "Watershed_ID": f"W{li + 1:03d}",
            "Watershed_Name": f"{lake['Lake_Name']}流域",
            "Lake_ID": lake["Lake_ID"],
            "Basin_Area_km2": WATERSHED_AREA_KM2.get(lake["Lake_ID"]),
            "geom": _make_polygon_from_points(ring),
            "Description": f"{lake['Lake_Name']}汇水流域范围（示意边界，面积为公开资料约数）",
        })

    db.create_table(
        "Watershed",
        primary_key="Watershed_ID",
        columns=[
            "Watershed_ID", "Watershed_Name", "Lake_ID", "Basin_Area_km2",
            "geom", "Description",
        ],
        geom_col="geom",
    )
    db.insert_many("Watershed", watersheds)

    # =========================================================
    # 2. Station（每湖 4 个，共 80 个）
    # =========================================================
    stations = []
    for lake_idx, lake in enumerate(lakes):
        for i in range(4):
            if lake_idx < 5:
                dx, dy = OLD_STATION_OFFSETS[i]
            else:
                fx, fy = NEW_STATION_FRACTIONS[i]
                dx, dy = fx * lake["_half"], fy * lake["_half"]

            lon = lake["Longitude"] + dx
            lat = lake["Latitude"] + dy
            stype = STATION_TYPES[i]
            stations.append({
                "Station_ID": f"S{lake_idx + 1:02d}{i + 1:02d}",
                "Station_Name": f"{lake['Lake_Name']}监测站{i + 1}",
                "Lake_ID": lake["Lake_ID"],
                "Longitude": round(lon, 6),
                "Latitude": round(lat, 6),
                "geom": _make_point_wkt(lon, lat),
                "Station_Type": stype,
                "Establish_Date": "2020-06-01" if lake_idx < 5 else "2021-09-01",
                "Status": "正常运行",
                "Elevation_m": round(lake["_elevation"] + [0.2, -0.1, 0.15, -0.2][i], 1),
                "Section_Type": SECTION_TYPES[i],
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

    # =========================================================
    # 2.1 MonitoringRoute 监测巡查路线（LineString，连接各湖站点）
    # =========================================================
    patrol_freq = ["每月1次", "每季度1次", "每半月1次"]
    routes = []
    for li, lake in enumerate(lakes):
        lake_stations = [s for s in stations if s["Lake_ID"] == lake["Lake_ID"]]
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
        columns=[
            "Route_ID", "Route_Name", "Lake_ID", "Station_Sequence",
            "Route_Length_km", "Patrol_Frequency", "geom", "Description",
        ],
        geom_col="geom",
    )
    db.insert_many("MonitoringRoute", routes)

    # =========================================================
    # 2.2 RiverSegment 河流及河段（LineString）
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
        columns=[
            "River_ID", "River_Name", "River_Level", "Lake_ID",
            "Length_km", "geom", "Description",
        ],
        geom_col="geom",
    )
    db.insert_many("RiverSegment", rivers)

    # =========================================================
    # 3. Staff（15 → 30）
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
        columns=[
            "Staff_ID", "Staff_Name", "Gender", "Department", "Position",
            "Phone", "Hire_Date", "Status", "Professional_Title",
        ],
    )
    db.insert_many("Staff", staff_rows)

    # =========================================================
    # 4. Equipment（20 → 35）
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
        columns=[
            "Equipment_ID", "Equipment_Name", "Equipment_Type", "Model",
            "Manufacturer", "Purchase_Date", "Status", "Unit",
            "Last_Calibration_Date",
        ],
    )
    db.insert_many("Equipment", equipment_rows)

    # =========================================================
    # 5. Task
    # 原有 5 湖各 2 期（T001-T010）；新增 15 湖各 4 期（T011-T070）
    # =========================================================
    sampling_methods = [
        "现场采样与实验室分析",
        "自动监测与人工比对",
        "人工采样与现场测定",
    ]
    # 新增湖泊的四期监测日期
    new_round_dates = [
        date(2025, 5, 15),
        date(2025, 8, 15),
        date(2025, 11, 15),
        date(2026, 4, 15),
    ]

    tasks = []
    tasks_by_lake = {lake["Lake_ID"]: [] for lake in lakes}
    task_no = 1
    for lake_idx, lake in enumerate(lakes):
        round_count = 2 if lake_idx < 5 else 4
        for r_idx in range(round_count):
            if lake_idx < 5:
                task_date = date(2025, 5, 15) if r_idx == 0 else date(2025, 8, 15)
            else:
                task_date = new_round_dates[r_idx]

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
        columns=[
            "Task_ID", "Task_Name", "Lake_ID", "Task_Type", "Start_Date",
            "End_Date", "Task_Leader", "Task_Status", "Description",
            "Sampling_Method", "Indicator_Count",
        ],
    )
    db.insert_many("Task", [{k: v for k, v in t.items() if not k.startswith("_")} for t in tasks])

    # =========================================================
    # 6-8. 三张 M:N 关联表
    # 原有任务（前10个）保持原编号与取值；新增任务追加。
    # =========================================================
    staff_tasks, eq_tasks, station_tasks = [], [], []
    st_id, eq_id, sn_id = 1, 1, 1
    role_work = {
        "任务负责人": "统筹现场采样、质量控制与监测报告编制",
        "采样人员": "负责水样采集、保存、运输及现场记录",
        "数据记录人员": "负责监测数据录入、校验与整理归档",
    }

    # 原有 10 个任务
    for t_idx, task in enumerate(tasks[:10]):
        lake_idx = t_idx // 2
        for j in range(3):
            staff_tasks.append({
                "ID": st_id,
                "Staff_ID": staff_rows[(t_idx * 2 + j) % 15]["Staff_ID"],
                "Task_ID": task["Task_ID"],
                "Assigned_Role": ["任务负责人", "采样人员", "数据记录人员"][j],
                "Work_Hours": 8 + j * 2,
                "Work_Content": role_work[["任务负责人", "采样人员", "数据记录人员"][j]],
            })
            st_id += 1
        for j in range(2):
            eq_tasks.append({
                "ID": eq_id,
                "Equipment_ID": equipment_rows[(t_idx * 2 + j) % 20]["Equipment_ID"],
                "Task_ID": task["Task_ID"],
                "Usage_Purpose": ["现场采样", "水质检测"][j],
                "Usage_Status": "已使用",
                "Usage_Hours": 6.0 if j == 0 else 8.0,
            })
            eq_id += 1
        for st in stations:
            if st["Lake_ID"] == lakes[lake_idx]["Lake_ID"]:
                station_tasks.append({
                    "ID": sn_id,
                    "Station_ID": st["Station_ID"],
                    "Task_ID": task["Task_ID"],
                    "Sampling_Status": "已完成",
                    "Sample_Count": 6,
                })
                sn_id += 1

    # 新增 60 个任务
    for new_idx, task in enumerate(tasks[10:]):
        lake_idx = task["_lake_idx"]
        for j in range(3):
            role = ["任务负责人", "采样人员", "数据记录人员"][j]
            staff_tasks.append({
                "ID": st_id,
                "Staff_ID": staff_rows[(new_idx * 3 + j) % len(staff_rows)]["Staff_ID"],
                "Task_ID": task["Task_ID"],
                "Assigned_Role": role,
                "Work_Hours": 8 + j * 2,
                "Work_Content": role_work[role],
            })
            st_id += 1
        for j in range(2):
            eq_tasks.append({
                "ID": eq_id,
                "Equipment_ID": equipment_rows[(new_idx * 2 + j) % len(equipment_rows)]["Equipment_ID"],
                "Task_ID": task["Task_ID"],
                "Usage_Purpose": ["现场采样", "水质检测"][j],
                "Usage_Status": "已使用",
                "Usage_Hours": 6.0 if j == 0 else 8.0,
            })
            eq_id += 1
        for st in stations:
            if st["Lake_ID"] == lakes[lake_idx]["Lake_ID"]:
                station_tasks.append({
                    "ID": sn_id,
                    "Station_ID": st["Station_ID"],
                    "Task_ID": task["Task_ID"],
                    "Sampling_Status": "已完成",
                    "Sample_Count": 10,
                })
                sn_id += 1

    db.create_table("Staff_Task", primary_key="ID",
                    columns=["ID", "Staff_ID", "Task_ID", "Assigned_Role", "Work_Hours", "Work_Content"])
    db.insert_many("Staff_Task", staff_tasks)

    db.create_table("Equipment_Task", primary_key="ID",
                    columns=["ID", "Equipment_ID", "Task_ID", "Usage_Purpose", "Usage_Status", "Usage_Hours"])
    db.insert_many("Equipment_Task", eq_tasks)

    db.create_table("Station_Task", primary_key="ID",
                    columns=["ID", "Station_ID", "Task_ID", "Sampling_Status", "Sample_Count"])
    db.insert_many("Station_Task", station_tasks)

    # =========================================================
    # 9. WaterRecord
    # 原有 240 条（每站每期 6 个采样日），追加采样时间/来源/深度；
    # 新增湖泊 60 站 × 4 期 × 10 个采样日 = 2400 条。
    # =========================================================
    water_records = []
    rec_num = 1

    def _quality(cod, ammonia, tp):
        if cod <= 3 and ammonia <= 0.15 and tp <= 0.05:
            return "较好"
        if cod <= 5 and ammonia <= 0.5 and tp <= 0.1:
            return "一般"
        return "需关注"

    # 新增湖泊按其水质类别给出合理的指标量级（仅用于模拟数据）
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
        # Ⅳ类及以下
        return dict(ph=(7.2, 8.7), do=(4.5, 8.5), cod=(2.0, 5.5),
                    nh=(0.08, 0.50), tp=(0.025, 0.120), tn=(0.50, 1.50),
                    turb=(3.0, 16.0))

    def _compliance_rate(category, task_no):
        base = {"Ⅰ类": 97.0, "Ⅱ类": 94.0, "Ⅲ类": 89.0, "Ⅳ类": 83.0}.get(category, 85.0)
        delta = ((task_no * 7) % 5 - 2) * 0.8
        return round(min(99.5, max(60.0, base + delta)), 1)

    # 原有湖泊、原有任务：保持原随机序列与日期
    for lake_idx in range(5):
        lake_stations = [s for s in stations if s["Lake_ID"] == lakes[lake_idx]["Lake_ID"]]
        rel_tasks = tasks_by_lake[lakes[lake_idx]["Lake_ID"]]
        for st in lake_stations:
            for r_idx, task in enumerate(rel_tasks):
                base_date = date(2025, 5, 15) if r_idx == 0 else date(2025, 8, 15)
                for j in range(6):
                    rdate = base_date + timedelta(days=j * 6)
                    ph = round(random.uniform(7.0, 8.8), 2)
                    do = round(random.uniform(5.0, 10.5), 2)
                    cod = round(random.uniform(1.0, 6.0), 2)
                    ammonia = round(random.uniform(0.02, 0.65), 3)
                    tp = round(random.uniform(0.01, 0.18), 3)
                    tn = round(random.uniform(0.2, 1.8), 3)
                    temp = round(random.uniform(12.0, 29.0), 1)
                    turb = round(random.uniform(1.0, 15.0), 2)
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

    # 新增湖泊：每期 10 个采样日（每 3 天一次），水温随月份季节变化
    seasonal_base = {5: 20.0, 8: 26.0, 11: 11.0, 4: 15.0}
    for lake_idx in range(5, 20):
        lake_stations = [s for s in stations if s["Lake_ID"] == lakes[lake_idx]["Lake_ID"]]
        ind = _indicator_ranges(lakes[lake_idx]["Water_Quality_Category"])
        for task in tasks_by_lake[lakes[lake_idx]["Lake_ID"]]:
            base_date = date.fromisoformat(task["Start_Date"])
            for st in lake_stations:
                for j in range(10):
                    rdate = base_date + timedelta(days=j * 3)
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
                        "Record_Time": "09:30:00",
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
    # 10. Report（与 Task 1:1，共 70 份）
    # =========================================================
    records_by_task = {}
    for wr in water_records:
        records_by_task.setdefault(wr["Task_ID"], []).append(wr)

    lake_name_by_id = {l["Lake_ID"]: l["Lake_Name"] for l in lakes}
    reports = []
    for i, task in enumerate(tasks):
        rows = records_by_task.get(task["Task_ID"], [])
        category = lakes[task["_lake_idx"]]["Water_Quality_Category"]
        rate = _compliance_rate(category, i + 1)
        if task["_lake_idx"] < 5 and task["_round"] < 2:
            conclusion = "本期监测数据已整理，具体水质状况以各项指标记录为准。"
        elif rate >= 90:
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
            "Report_Title": f"{lake_name_by_id[task['Lake_ID']]}水质监测报告",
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
        columns=[
            "Report_ID", "Task_ID", "Report_Title", "Report_Date", "Lake_ID",
            "Record_Count", "Report_Author", "Report_Status", "Conclusion",
            "Overall_Quality_Category", "Compliance_Rate_pct",
        ],
    )
    db.insert_many("Report", reports)

    # 业务视图（与原版本一致）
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
        filter_rule={"col": "Area_km2", "op": ">=", "value": 2400.0},
    )

    return db


def render_lake_map(db: Database, save_path: str) -> bool:
    """绘制湖泊边界（面）与监测站（点）空间分布图"""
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

    fig, ax = plt.subplots(figsize=(10.5, 7.5))

    # 1. 流域面（最底层）
    for ws in db.select_all("Watershed"):
        g = Geometry.from_wkt(ws["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.10, color="#8b5cf6", edgecolor="#7c3aed",
                linewidth=0.8, zorder=1)

    # 2. 湖泊面
    for lake in db.select_all("Lake"):
        g = Geometry.from_wkt(lake["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.32, color="#38bdf8", edgecolor="#0284c7",
                linewidth=1.2, zorder=2)
        cx, cy = g.centroid()
        ax.annotate(f"{lake['Lake_Name']}", (cx, cy),
                    textcoords="offset points", xytext=(3, 3), fontsize=6.5,
                    color="#0369a1", zorder=6)

    # 3. 河流线段
    for rv in db.select_all("RiverSegment"):
        g = Geometry.from_wkt(rv["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#0891b2", linewidth=1.8, alpha=0.85, zorder=3)

    # 4. 监测巡查路线（虚线）
    for rt in db.select_all("MonitoringRoute"):
        g = Geometry.from_wkt(rt["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#f97316", linewidth=1.3, linestyle="--",
                alpha=0.8, zorder=4)

    # 5. 监测站点
    for st in db.select_all("Station"):
        g = Geometry.from_wkt(st["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#ef4444", s=13, zorder=5)

    legend_handles = [
        Patch(facecolor="#8b5cf6", edgecolor="#7c3aed", alpha=0.25, label="流域范围 Watershed"),
        Patch(facecolor="#38bdf8", edgecolor="#0284c7", alpha=0.45, label="湖泊 Lake"),
        Line2D([0], [0], color="#0891b2", lw=2, label="河流河段 RiverSegment"),
        Line2D([0], [0], color="#f97316", lw=1.6, ls="--", label="巡查路线 MonitoringRoute"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#ef4444",
               markersize=7, label="监测站 Station"),
    ]
    ax.set_title("湖泊水环境监测空间实体分布图（流域/湖泊/河流/巡查路线/站点）")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(handles=legend_handles, loc="lower right", fontsize=8, framealpha=0.9)

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 湖泊监测地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_lake_db(reset=True)
    print(f"✅ 湖泊水环境 MiniDB 扩充版初始化完成！共 {len(db.tables)} 张表：")
    total = 0
    for tname in db.tables:
        cnt = len(db.select_all(tname))
        total += cnt
        print(f"  - {tname:<18} 记录数: {cnt}")
    print(f"  合计：{total} 条")
    render_lake_map(db, os.path.join(DATA_DIR, "lake_map.png"))

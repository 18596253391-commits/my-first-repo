"""
init_scenic_data.py —— 景区智慧导览信息系统（接入小组共用 MiniDB 引擎）

数据范围：武汉市真实景区/景点/步道/文化场馆。坐标采用 WGS-84（来源：OpenStreetMap Photon 地理编码），
景区面为根据公开地图范围整理的近似多边形（POLYGON），用于演示空间数据模型。

共 8 张表（已按课堂演示要求精简：移除 Visitor 表与 Review.content，Review 每位景点一条平均星级）：
1. ScenicArea  （景区片区，面 POLYGON）
2. Spot        （景点，点 POINT）
3. Trail       （游步道 / 道路，线 LINESTRING）
4. Facility    （服务设施 / 场馆，点 POINT）
5. Manager     （片区管理员，与 ScenicArea 1:1）
6. GuideRoute  （导览路线）
7. RouteSpot   （路线-景点联系表，M:N）
8. Review      （景点平均星级表，每个景点一条记录）
"""

import os
import shutil
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenic_data")


def init_scenic_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # 1. ScenicArea（面 POLYGON，武汉市主要景区/片区近似边界）
    db.create_table(
        "ScenicArea",
        primary_key="area_id",
        columns=["area_id", "area_name", "level_code", "open_time", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "ScenicArea",
        [
            {"area_id": "A01", "area_name": "东湖风景区", "level_code": "5A", "open_time": "08:30-17:30",
             "geom": "POLYGON((114.3400 30.5300, 114.4450 30.5300, 114.4450 30.6000, 114.3400 30.6000, 114.3400 30.5300))"},
            {"area_id": "A02", "area_name": "黄鹤楼公园及首义片区", "level_code": "5A", "open_time": "08:30-17:00",
             "geom": "POLYGON((114.2850 30.5250, 114.3080 30.5250, 114.3080 30.5530, 114.2850 30.5530, 114.2850 30.5250))"},
            {"area_id": "A03", "area_name": "武汉大学", "level_code": "高校开放", "open_time": "08:00-18:00",
             "geom": "POLYGON((114.3420 30.5290, 114.3700 30.5290, 114.3700 30.5470, 114.3420 30.5470, 114.3420 30.5290))"},
            {"area_id": "A04", "area_name": "汉口江滩", "level_code": "城市公园", "open_time": "全天开放",
             "geom": "POLYGON((114.2820 30.5750, 114.3350 30.5750, 114.3350 30.6320, 114.2820 30.6320, 114.2820 30.5750))"},
            {"area_id": "A05", "area_name": "解放公园", "level_code": "城市公园", "open_time": "06:00-22:00",
             "geom": "POLYGON((114.2860 30.6040, 114.3010 30.6040, 114.3010 30.6170, 114.2860 30.6170, 114.2860 30.6040))"},
            {"area_id": "A06", "area_name": "沙湖公园—楚河汉街片区", "level_code": "城市公园", "open_time": "全天开放",
             "geom": "POLYGON((114.3190 30.5480, 114.3450 30.5480, 114.3450 30.5780, 114.3190 30.5780, 114.3190 30.5480))"},
            {"area_id": "A07", "area_name": "武汉园博园", "level_code": "4A", "open_time": "09:00-17:00",
             "geom": "POLYGON((114.2080 30.6160, 114.2260 30.6160, 114.2260 30.6340, 114.2080 30.6340, 114.2080 30.6160))"},
            {"area_id": "A08", "area_name": "汉阳月湖—龟山片区", "level_code": "城市公园", "open_time": "全天开放",
             "geom": "POLYGON((114.2500 30.5420, 114.2860 30.5420, 114.2860 30.5660, 114.2500 30.5660, 114.2500 30.5420))"},
            {"area_id": "A09", "area_name": "中山公园", "level_code": "城市公园", "open_time": "06:30-21:30",
             "geom": "POLYGON((114.2580 30.5780, 114.2770 30.5780, 114.2770 30.5920, 114.2580 30.5920, 114.2580 30.5780))"},
            {"area_id": "A10", "area_name": "武汉动物园", "level_code": "城市公园", "open_time": "08:30-17:30",
             "geom": "POLYGON((114.2280 30.5380, 114.2440 30.5380, 114.2440 30.5520, 114.2280 30.5520, 114.2280 30.5380))"},
        ],
    )

    # 2. Spot（点 POINT，WGS-84 真实武汉地点）
    db.create_table(
        "Spot",
        primary_key="spot_id",
        columns=["spot_id", "spot_name", "spot_type", "visit_min", "area_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "Spot",
        [
            # A01 东湖风景区
            {"spot_id": "S001", "spot_name": "东湖听涛景区", "spot_type": "自然", "visit_min": 90, "area_id": "A01", "geom": "POINT(114.368910 30.565130)"},
            {"spot_id": "S002", "spot_name": "行吟阁", "spot_type": "人文", "visit_min": 30, "area_id": "A01", "geom": "POINT(114.371120 30.567330)"},
            {"spot_id": "S003", "spot_name": "先月亭", "spot_type": "自然", "visit_min": 20, "area_id": "A01", "geom": "POINT(114.366920 30.554770)"},
            {"spot_id": "S004", "spot_name": "东湖磨山景区", "spot_type": "自然", "visit_min": 120, "area_id": "A01", "geom": "POINT(114.419340 30.550910)"},
            {"spot_id": "S005", "spot_name": "楚天台", "spot_type": "人文", "visit_min": 40, "area_id": "A01", "geom": "POINT(114.410710 30.553520)"},
            {"spot_id": "S006", "spot_name": "东湖樱花园", "spot_type": "自然", "visit_min": 60, "area_id": "A01", "geom": "POINT(114.404570 30.548320)"},
            {"spot_id": "S007", "spot_name": "东湖梅园", "spot_type": "自然", "visit_min": 50, "area_id": "A01", "geom": "POINT(114.396680 30.544780)"},
            {"spot_id": "S008", "spot_name": "中国科学院武汉植物园", "spot_type": "自然", "visit_min": 90, "area_id": "A01", "geom": "POINT(114.417220 30.546600)"},
            {"spot_id": "S009", "spot_name": "落雁景区", "spot_type": "自然", "visit_min": 80, "area_id": "A01", "geom": "POINT(114.430690 30.561350)"},
            {"spot_id": "S010", "spot_name": "东湖绿道", "spot_type": "自然", "visit_min": 120, "area_id": "A01", "geom": "POINT(114.402090 30.593260)"},
            {"spot_id": "S011", "spot_name": "湖北省博物馆", "spot_type": "人文", "visit_min": 90, "area_id": "A01", "geom": "POINT(114.359980 30.564010)"},
            # A02 黄鹤楼公园及首义片区
            {"spot_id": "S012", "spot_name": "黄鹤楼", "spot_type": "人文", "visit_min": 60, "area_id": "A02", "geom": "POINT(114.297050 30.547080)"},
            {"spot_id": "S013", "spot_name": "白云阁", "spot_type": "人文", "visit_min": 20, "area_id": "A02", "geom": "POINT(114.299830 30.546750)"},
            {"spot_id": "S014", "spot_name": "搁笔亭", "spot_type": "人文", "visit_min": 15, "area_id": "A02", "geom": "POINT(114.298230 30.546470)"},
            {"spot_id": "S015", "spot_name": "户部巷", "spot_type": "人文", "visit_min": 45, "area_id": "A02", "geom": "POINT(114.292660 30.549660)"},
            {"spot_id": "S016", "spot_name": "武汉长江大桥建成纪念碑", "spot_type": "人文", "visit_min": 20, "area_id": "A02", "geom": "POINT(114.288020 30.548990)"},
            {"spot_id": "S017", "spot_name": "辛亥革命博物院(北区)", "spot_type": "人文", "visit_min": 60, "area_id": "A02", "geom": "POINT(114.300840 30.544450)"},
            {"spot_id": "S018", "spot_name": "蛇山", "spot_type": "自然", "visit_min": 45, "area_id": "A02", "geom": "POINT(114.304020 30.545610)"},
            {"spot_id": "S019", "spot_name": "首义广场", "spot_type": "人文", "visit_min": 30, "area_id": "A02", "geom": "POINT(114.299990 30.539550)"},
            {"spot_id": "S020", "spot_name": "起义门", "spot_type": "人文", "visit_min": 25, "area_id": "A02", "geom": "POINT(114.301940 30.528040)"},
            # A03 武汉大学
            {"spot_id": "S021", "spot_name": "武汉大学", "spot_type": "人文", "visit_min": 90, "area_id": "A03", "geom": "POINT(114.361540 30.537380)"},
            {"spot_id": "S022", "spot_name": "武汉大学图书馆", "spot_type": "人文", "visit_min": 20, "area_id": "A03", "geom": "POINT(114.357220 30.537580)"},
            {"spot_id": "S023", "spot_name": "武汉大学老牌坊", "spot_type": "人文", "visit_min": 15, "area_id": "A03", "geom": "POINT(114.344430 30.530760)"},
            {"spot_id": "S024", "spot_name": "武汉大学文理学部", "spot_type": "人文", "visit_min": 40, "area_id": "A03", "geom": "POINT(114.360860 30.539170)"},
            {"spot_id": "S025", "spot_name": "武汉大学工学部", "spot_type": "人文", "visit_min": 40, "area_id": "A03", "geom": "POINT(114.356640 30.544960)"},
            {"spot_id": "S026", "spot_name": "珞珈山", "spot_type": "自然", "visit_min": 50, "area_id": "A03", "geom": "POINT(114.364620 30.536940)"},
            # A04 汉口江滩
            {"spot_id": "S027", "spot_name": "汉口江滩", "spot_type": "自然", "visit_min": 90, "area_id": "A04", "geom": "POINT(114.298750 30.588650)"},
            {"spot_id": "S028", "spot_name": "汉口江滩三期", "spot_type": "自然", "visit_min": 60, "area_id": "A04", "geom": "POINT(114.317370 30.618190)"},
            {"spot_id": "S029", "spot_name": "江汉路步行街", "spot_type": "人文", "visit_min": 60, "area_id": "A04", "geom": "POINT(114.283630 30.585240)"},
            {"spot_id": "S030", "spot_name": "黎黄陂路", "spot_type": "人文", "visit_min": 40, "area_id": "A04", "geom": "POINT(114.295240 30.589300)"},
            {"spot_id": "S031", "spot_name": "吉庆街", "spot_type": "人文", "visit_min": 45, "area_id": "A04", "geom": "POINT(114.286100 30.588010)"},
            {"spot_id": "S032", "spot_name": "武汉天地", "spot_type": "人文", "visit_min": 50, "area_id": "A04", "geom": "POINT(114.306310 30.612790)"},
            # A05 解放公园
            {"spot_id": "S033", "spot_name": "解放公园", "spot_type": "自然", "visit_min": 70, "area_id": "A05", "geom": "POINT(114.293830 30.610610)"},
            # A06 沙湖公园—楚河汉街片区
            {"spot_id": "S034", "spot_name": "沙湖公园", "spot_type": "自然", "visit_min": 70, "area_id": "A06", "geom": "POINT(114.328880 30.568330)"},
            {"spot_id": "S035", "spot_name": "楚河汉街", "spot_type": "人文", "visit_min": 60, "area_id": "A06", "geom": "POINT(114.336020 30.559010)"},
            {"spot_id": "S036", "spot_name": "湖北省图书馆", "spot_type": "人文", "visit_min": 45, "area_id": "A06", "geom": "POINT(114.324180 30.558670)"},
            # A07 武汉园博园
            {"spot_id": "S037", "spot_name": "武汉园博园", "spot_type": "自然", "visit_min": 120, "area_id": "A07", "geom": "POINT(114.216350 30.624550)"},
            # A08 汉阳月湖—龟山片区
            {"spot_id": "S038", "spot_name": "晴川阁", "spot_type": "人文", "visit_min": 40, "area_id": "A08", "geom": "POINT(114.279890 30.558660)"},
            {"spot_id": "S039", "spot_name": "龟山", "spot_type": "自然", "visit_min": 45, "area_id": "A08", "geom": "POINT(114.274820 30.557890)"},
            {"spot_id": "S040", "spot_name": "龟山电视塔", "spot_type": "人文", "visit_min": 30, "area_id": "A08", "geom": "POINT(114.275080 30.558000)"},
            {"spot_id": "S041", "spot_name": "铁门关", "spot_type": "人文", "visit_min": 20, "area_id": "A08", "geom": "POINT(114.279020 30.558720)"},
            {"spot_id": "S042", "spot_name": "琴台", "spot_type": "人文", "visit_min": 45, "area_id": "A08", "geom": "POINT(114.260880 30.559990)"},
            {"spot_id": "S043", "spot_name": "月湖风景区", "spot_type": "自然", "visit_min": 60, "area_id": "A08", "geom": "POINT(114.255540 30.559560)"},
            {"spot_id": "S044", "spot_name": "归元禅寺", "spot_type": "人文", "visit_min": 50, "area_id": "A08", "geom": "POINT(114.253690 30.547840)"},
            # A09 中山公园
            {"spot_id": "S045", "spot_name": "中山公园", "spot_type": "自然", "visit_min": 60, "area_id": "A09", "geom": "POINT(114.266910 30.584520)"},
            # A10 武汉动物园
            {"spot_id": "S046", "spot_name": "武汉动物园", "spot_type": "自然", "visit_min": 90, "area_id": "A10", "geom": "POINT(114.236140 30.544760)"},
        ],
    )

    # 3. Trail（线 LINESTRING）
    db.create_table(
        "Trail",
        primary_key="trail_id",
        columns=["trail_id", "trail_name", "length_m", "surface", "difficulty", "area_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "Trail",
        [
            {"trail_id": "T001", "trail_name": "东湖绿道听涛—磨山段", "length_m": 6200.0, "surface": "沥青", "difficulty": "轻松", "area_id": "A01",
             "geom": "LINESTRING(114.368910 30.565130, 114.383500 30.560500, 114.404570 30.548320, 114.419340 30.550910)"},
            {"trail_id": "T002", "trail_name": "东湖绿道磨山—落雁段", "length_m": 3200.0, "surface": "沥青", "difficulty": "轻松", "area_id": "A01",
             "geom": "LINESTRING(114.419340 30.550910, 114.426000 30.556000, 114.430690 30.561350)"},
            {"trail_id": "T003", "trail_name": "武汉长江大桥", "length_m": 1670.0, "surface": "沥青", "difficulty": "适中", "area_id": "A02",
             "geom": "LINESTRING(114.288020 30.548990, 114.283000 30.552000, 114.276500 30.556500)"},
            {"trail_id": "T004", "trail_name": "武汉大学樱花大道", "length_m": 600.0, "surface": "沥青", "difficulty": "轻松", "area_id": "A03",
             "geom": "LINESTRING(114.357220 30.537580, 114.359500 30.537450, 114.361540 30.537380)"},
            {"trail_id": "T005", "trail_name": "汉口江滩步道", "length_m": 6500.0, "surface": "石板", "difficulty": "轻松", "area_id": "A04",
             "geom": "LINESTRING(114.293070 30.577170, 114.298750 30.588650, 114.306310 30.612790, 114.317370 30.618190)"},
            {"trail_id": "T006", "trail_name": "江汉路步行街", "length_m": 1200.0, "surface": "石板", "difficulty": "轻松", "area_id": "A04",
             "geom": "LINESTRING(114.283630 30.585240, 114.292080 30.578690)"},
            {"trail_id": "T007", "trail_name": "首义文化步道", "length_m": 1500.0, "surface": "石板", "difficulty": "轻松", "area_id": "A02",
             "geom": "LINESTRING(114.299990 30.539550, 114.300840 30.544450, 114.297050 30.547080)"},
            {"trail_id": "T008", "trail_name": "东湖绿道湖中道", "length_m": 4800.0, "surface": "沥青", "difficulty": "轻松", "area_id": "A01",
             "geom": "LINESTRING(114.368910 30.565130, 114.371120 30.567330, 114.366920 30.554770, 114.383500 30.560500)"},
        ],
    )

    # 4. Facility（点 POINT，真实文化场馆/码头/停车场/医疗点等）
    db.create_table(
        "Facility",
        primary_key="fac_id",
        columns=["fac_id", "fac_name", "fac_type", "open_flag", "area_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "Facility",
        [
            {"fac_id": "F001", "fac_name": "武汉关码头", "fac_type": "码头", "open_flag": "Y", "area_id": "A04", "geom": "POINT(114.293070 30.577170)"},
            {"fac_id": "F002", "fac_name": "黄鹤楼停车场", "fac_type": "停车场", "open_flag": "Y", "area_id": "A02", "geom": "POINT(114.302730 30.544830)"},
            {"fac_id": "F003", "fac_name": "武汉大学医院", "fac_type": "医疗", "open_flag": "Y", "area_id": "A03", "geom": "POINT(114.358480 30.535850)"},
            {"fac_id": "F004", "fac_name": "武汉东湖国际会议中心", "fac_type": "会议中心", "open_flag": "Y", "area_id": "A01", "geom": "POINT(114.365610 30.561740)"},
            {"fac_id": "F005", "fac_name": "武汉科技馆", "fac_type": "文化场馆", "open_flag": "Y", "area_id": "A04", "geom": "POINT(114.296000 30.625240)"},
            {"fac_id": "F006", "fac_name": "汉秀剧场", "fac_type": "文化场馆", "open_flag": "Y", "area_id": "A06", "geom": "POINT(114.342490 30.554160)"},
            {"fac_id": "F007", "fac_name": "武汉东湖海洋公园", "fac_type": "游乐场馆", "open_flag": "Y", "area_id": "A01", "geom": "POINT(114.370150 30.576600)"},
            {"fac_id": "F008", "fac_name": "东湖杉美术馆", "fac_type": "文化场馆", "open_flag": "Y", "area_id": "A01", "geom": "POINT(114.403760 30.538390)"},
            {"fac_id": "F009", "fac_name": "武汉美术馆", "fac_type": "文化场馆", "open_flag": "Y", "area_id": "A04", "geom": "POINT(114.287580 30.586440)"},
            {"fac_id": "F010", "fac_name": "江汉关博物馆", "fac_type": "文化场馆", "open_flag": "Y", "area_id": "A04", "geom": "POINT(114.292080 30.578690)"},
            {"fac_id": "F011", "fac_name": "八七会议会址纪念馆", "fac_type": "文化场馆", "open_flag": "N", "area_id": "A04", "geom": "POINT(114.294470 30.589030)"},
        ],
    )

    # 5. Manager（1:1，演示用管理员信息，不对应真实个人）
    db.create_table("Manager", primary_key="mgr_id", columns=["mgr_id", "mgr_name", "mgr_phone", "area_id"])
    db.insert_many(
        "Manager",
        [
            {"mgr_id": "M001", "mgr_name": "张伟", "mgr_phone": "13800000001", "area_id": "A01"},
            {"mgr_id": "M002", "mgr_name": "李娜", "mgr_phone": "13800000002", "area_id": "A02"},
            {"mgr_id": "M003", "mgr_name": "王强", "mgr_phone": "13800000003", "area_id": "A03"},
            {"mgr_id": "M004", "mgr_name": "刘洋", "mgr_phone": "13800000004", "area_id": "A04"},
            {"mgr_id": "M005", "mgr_name": "陈静", "mgr_phone": "13800000005", "area_id": "A05"},
            {"mgr_id": "M006", "mgr_name": "赵磊", "mgr_phone": "13800000006", "area_id": "A06"},
            {"mgr_id": "M007", "mgr_name": "孙婷", "mgr_phone": "13800000007", "area_id": "A07"},
            {"mgr_id": "M008", "mgr_name": "周明", "mgr_phone": "13800000008", "area_id": "A08"},
            {"mgr_id": "M009", "mgr_name": "吴芳", "mgr_phone": "13800000009", "area_id": "A09"},
            {"mgr_id": "M010", "mgr_name": "郑浩", "mgr_phone": "13800000010", "area_id": "A10"},
        ],
    )

    # 6. GuideRoute
    db.create_table("GuideRoute", primary_key="route_id", columns=["route_id", "route_name", "duration_min", "area_id"])
    db.insert_many(
        "GuideRoute",
        [
            {"route_id": "R001", "route_name": "东湖听涛—磨山半日游", "duration_min": 240, "area_id": "A01"},
            {"route_id": "R002", "route_name": "东湖绿道骑行线", "duration_min": 180, "area_id": "A01"},
            {"route_id": "R003", "route_name": "黄鹤楼—户部巷—长江大桥经典线", "duration_min": 180, "area_id": "A02"},
            {"route_id": "R004", "route_name": "武汉大学校园漫步线", "duration_min": 120, "area_id": "A03"},
            {"route_id": "R005", "route_name": "汉口江滩—江汉关漫步线", "duration_min": 150, "area_id": "A04"},
            {"route_id": "R006", "route_name": "沙湖公园—楚河汉街休闲线", "duration_min": 120, "area_id": "A06"},
            {"route_id": "R007", "route_name": "晴川阁—龟山—琴台文化线", "duration_min": 150, "area_id": "A08"},
            {"route_id": "R008", "route_name": "解放公园休闲线", "duration_min": 90, "area_id": "A05"},
            {"route_id": "R009", "route_name": "武汉园博园游园线", "duration_min": 180, "area_id": "A07"},
            {"route_id": "R010", "route_name": "武汉动物园亲子线", "duration_min": 150, "area_id": "A10"},
        ],
    )

    # 7. RouteSpot（M:N）
    db.create_table("RouteSpot", primary_key="rs_id", columns=["rs_id", "route_id", "spot_id", "seq_no", "stay_min"])
    db.insert_many(
        "RouteSpot",
        [
            {"rs_id": 1, "route_id": "R001", "spot_id": "S001", "seq_no": 1, "stay_min": 40},
            {"rs_id": 2, "route_id": "R001", "spot_id": "S002", "seq_no": 2, "stay_min": 30},
            {"rs_id": 3, "route_id": "R001", "spot_id": "S004", "seq_no": 3, "stay_min": 90},
            {"rs_id": 4, "route_id": "R001", "spot_id": "S005", "seq_no": 4, "stay_min": 30},
            {"rs_id": 5, "route_id": "R002", "spot_id": "S001", "seq_no": 1, "stay_min": 30},
            {"rs_id": 6, "route_id": "R002", "spot_id": "S006", "seq_no": 2, "stay_min": 45},
            {"rs_id": 7, "route_id": "R002", "spot_id": "S007", "seq_no": 3, "stay_min": 40},
            {"rs_id": 8, "route_id": "R002", "spot_id": "S009", "seq_no": 4, "stay_min": 50},
            {"rs_id": 9, "route_id": "R003", "spot_id": "S012", "seq_no": 1, "stay_min": 60},
            {"rs_id": 10, "route_id": "R003", "spot_id": "S015", "seq_no": 2, "stay_min": 45},
            {"rs_id": 11, "route_id": "R003", "spot_id": "S016", "seq_no": 3, "stay_min": 20},
            {"rs_id": 12, "route_id": "R003", "spot_id": "S017", "seq_no": 4, "stay_min": 45},
            {"rs_id": 13, "route_id": "R004", "spot_id": "S021", "seq_no": 1, "stay_min": 45},
            {"rs_id": 14, "route_id": "R004", "spot_id": "S022", "seq_no": 2, "stay_min": 20},
            {"rs_id": 15, "route_id": "R004", "spot_id": "S023", "seq_no": 3, "stay_min": 15},
            {"rs_id": 16, "route_id": "R004", "spot_id": "S024", "seq_no": 4, "stay_min": 30},
            {"rs_id": 17, "route_id": "R005", "spot_id": "S027", "seq_no": 1, "stay_min": 60},
            {"rs_id": 18, "route_id": "R005", "spot_id": "S030", "seq_no": 2, "stay_min": 30},
            {"rs_id": 19, "route_id": "R005", "spot_id": "S029", "seq_no": 3, "stay_min": 45},
            {"rs_id": 20, "route_id": "R005", "spot_id": "S028", "seq_no": 4, "stay_min": 40},
            {"rs_id": 21, "route_id": "R006", "spot_id": "S034", "seq_no": 1, "stay_min": 50},
            {"rs_id": 22, "route_id": "R006", "spot_id": "S035", "seq_no": 2, "stay_min": 45},
            {"rs_id": 23, "route_id": "R006", "spot_id": "S036", "seq_no": 3, "stay_min": 30},
            {"rs_id": 24, "route_id": "R007", "spot_id": "S038", "seq_no": 1, "stay_min": 40},
            {"rs_id": 25, "route_id": "R007", "spot_id": "S039", "seq_no": 2, "stay_min": 45},
            {"rs_id": 26, "route_id": "R007", "spot_id": "S042", "seq_no": 3, "stay_min": 30},
            {"rs_id": 27, "route_id": "R008", "spot_id": "S033", "seq_no": 1, "stay_min": 60},
            {"rs_id": 28, "route_id": "R009", "spot_id": "S037", "seq_no": 1, "stay_min": 90},
            {"rs_id": 29, "route_id": "R010", "spot_id": "S046", "seq_no": 1, "stay_min": 90},
        ],
    )

    # 8. Review（每个景点一条平均星级记录；已删除 visitor_id 与 content）
    db.create_table("Review", primary_key="review_id", columns=["review_id", "spot_id", "score"])
    score_map = {
        "S001": 4.8, "S002": 4.6, "S003": 4.5, "S004": 4.9, "S005": 4.7, "S006": 4.9, "S007": 4.6,
        "S008": 4.8, "S009": 4.7, "S010": 4.9, "S011": 4.9, "S012": 4.8, "S013": 4.5, "S014": 4.3,
        "S015": 4.4, "S016": 4.6, "S017": 4.7, "S018": 4.5, "S019": 4.6, "S020": 4.2, "S021": 4.9,
        "S022": 4.7, "S023": 4.6, "S024": 4.4, "S025": 4.3, "S026": 4.8, "S027": 4.7, "S028": 4.5,
        "S029": 4.4, "S030": 4.6, "S031": 4.5, "S032": 4.7, "S033": 4.6, "S034": 4.7, "S035": 4.5,
        "S036": 4.4, "S037": 4.5, "S038": 4.8, "S039": 4.6, "S040": 4.5, "S041": 4.4, "S042": 4.6,
        "S043": 4.5, "S044": 4.7, "S045": 4.3, "S046": 4.6,
    }
    db.insert_many(
        "Review",
        [{"review_id": f"W{i:03d}", "spot_id": sid, "score": score} for i, (sid, score) in enumerate(score_map.items(), start=1)],
    )

    # 创建业务视图
    db.create_view(
        view_name="v_open_facilities",
        base_table="Facility",
        columns=["fac_id", "fac_name", "fac_type", "open_flag", "area_id", "geom"],
        filter_rule={"col": "open_flag", "op": "==", "value": "Y"},
    )
    db.create_view(
        view_name="v_nature_spots",
        base_table="Spot",
        columns=["spot_id", "spot_name", "spot_type", "visit_min", "area_id"],
        filter_rule={"col": "spot_type", "op": "==", "value": "自然"},
    )

    return db


def _spot_scores(db: Database) -> dict:
    scores = {}
    if "Review" in db.tables:
        for r in db.select_all("Review"):
            scores[str(r.get("spot_id"))] = r.get("score")
    return scores


def render_scenic_map(db: Database, save_path: str) -> bool:
    """绘制武汉景区边界（面）、游步道（线）、景点与服务设施（点）空间分布图"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(8.5, 6))
    scores = _spot_scores(db)

    # 1. 景区面
    area_colors = ["#dcfce7", "#e0f2fe", "#fef9c3", "#fce7f3", "#ede9fe"]
    for idx, a in enumerate(db.select_all("ScenicArea")):
        g = Geometry.from_wkt(a["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.32, color=area_colors[idx % len(area_colors)], edgecolor="#475569", linewidth=1.2)
        cx, cy = g.centroid()
        ax.text(cx, cy, a["area_name"], ha="center", va="center", fontsize=8, fontweight="bold", color="#1e293b")

    # 2. 游步道线
    for idx, t in enumerate(db.select_all("Trail")):
        g = Geometry.from_wkt(t["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#d97706", linewidth=2.0, linestyle="-", label="游步道" if idx == 0 else "")

    # 3. 景点点（标签带平均星级）
    for idx, s in enumerate(db.select_all("Spot")):
        g = Geometry.from_wkt(s["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#dc2626", marker="^", s=55, zorder=5, label="景点" if idx == 0 else "")
        sc = scores.get(str(s.get("spot_id")))
        name = f"{s['spot_name']} ★{sc}" if sc is not None else s["spot_name"]
        ax.annotate(name, (x, y), textcoords="offset points", xytext=(4, 4), fontsize=6.5, color="#991b1b")

    # 4. 服务设施点
    for idx, f in enumerate(db.select_all("Facility")):
        g = Geometry.from_wkt(f["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#2563eb", marker="s", s=32, zorder=4, label="服务设施" if idx == 0 else "")

    ax.set_title("武汉景区智慧导览空间分布图 (MiniDB)")
    ax.set_xlabel("经度 (Longitude, WGS-84)")
    ax.set_ylabel("纬度 (Latitude, WGS-84)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower right")

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 景区导览地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_scenic_db(reset=True)
    print("✅ 景区智慧导览 MiniDB 初始化完成！共 8 张表：")
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_scenic_map(db, os.path.join(DATA_DIR, "scenic_map.png"))

"""
enrich_data.py —— 确定性空间与业务数据扩充器（种子固定，确保结果可复现）

在不破坏原有 5 个数据库种子主键与表结构的前提下，
基于每个库的真实空间多边形边界（点面包含校验）生成高密度、多簇分布的演示数据，
使热力密度分析、K-Means 聚类、缓冲区分析、最短路径与索引性能对比具备真实规模感。
"""

import math
import random
from typing import List, Tuple

from .database import Database
from .spatial import Geometry, SpatialEngine


def _sample_point_in_polygon(
    rng: random.Random, poly_wkt: str, jitter_center: Tuple[float, float] = None, sigma: float = 0.0
) -> Tuple[float, float]:
    g = Geometry.from_wkt(poly_wkt)
    min_x, min_y, max_x, max_y = g.mbr()
    for _ in range(80):
        if jitter_center and sigma > 0:
            x = rng.gauss(jitter_center[0], sigma)
            y = rng.gauss(jitter_center[1], sigma)
        else:
            x = rng.uniform(min_x, max_x)
            y = rng.uniform(min_y, max_y)
        if SpatialEngine.point_in_polygon((x, y), g.coords):
            return round(x, 6), round(y, 6)
    cx, cy = g.centroid()
    return round(cx, 6), round(cy, 6)


def enrich_bike(db: Database):
    rng = random.Random(202601)
    campuses = db.select_all("campus")
    existing_spots = db.select_all("spot")
    existing_spot_ids = {r["spot_id"] for r in existing_spots}

    spot_names = [
        "理学楼北侧停车点", "信息学部西门", "梅园宿舍区", "桂园操场东侧", "樱园食堂南门",
        "工学部主楼", "医学部图书馆", "研究生院停车点", "枫园生活广场", "湖滨宿舍停车点",
        "计算机学院楼下", "测绘学院广场", "经济管理学院", "校医院门前", "行政楼东侧",
        "西门地铁接驳点", "南门公交站旁", "东区创客中心",
    ]
    new_spots = []
    next_sid = max(existing_spot_ids) + 1
    for i, sname in enumerate(spot_names):
        if next_sid in existing_spot_ids:
            next_sid += 1
        c = campuses[0] if i < 13 else campuses[-1]
        x, y = _sample_point_in_polygon(rng, c["geom"])
        new_spots.append(
            {
                "spot_id": next_sid,
                "spot_name": sname,
                "capacity": rng.choice([20, 25, 30, 35, 40, 50]),
                "status": rng.choices(["正常", "饱和", "维护中"], weights=[80, 15, 5])[0],
                "has_charger": rng.choice(["Y", "N"]),
                "build_date": f"2025-0{rng.randint(1, 9)}-{rng.randint(10, 28)}",
                "campus_id": c["campus_id"],
                "geom": f"POINT({x} {y})",
            }
        )
        next_sid += 1
    if new_spots:
        db.insert_many("spot", new_spots, rebuild_index=True)

    all_spots = db.select_all("spot")
    spot_coords = {s["spot_id"]: Geometry.from_wkt(s["geom"]).centroid() for s in all_spots}

    # 扩充单车至 ~150 辆（围绕各停车点高斯聚集分布）
    existing_bikes = db.select_all("bike")
    next_bid = max(r["bike_id"] for r in existing_bikes) + 1
    new_bikes = []
    for i in range(138):
        s = rng.choice(all_spots)
        sx, sy = spot_coords[s["spot_id"]]
        bx = round(sx + rng.gauss(0, 0.00075), 6)
        by = round(sy + rng.gauss(0, 0.00065), 6)
        btype = rng.choices(["普通", "电助力"], weights=[62, 38])[0]
        new_bikes.append(
            {
                "bike_id": next_bid,
                "bike_no": f"BK-{next_bid}",
                "bike_type": btype,
                "status": rng.choices(["可用", "骑行中", "维修"], weights=[72, 20, 8])[0],
                "battery": rng.randint(25, 100) if btype == "电助力" else None,
                "purchase_date": f"2025-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                "spot_id": s["spot_id"],
                "geom": f"POINT({bx} {by})",
            }
        )
        next_bid += 1
    db.insert_many("bike", new_bikes, rebuild_index=True)

    # 扩充用户至 34 名
    existing_users = db.select_all("app_user")
    next_uid = max(r["user_id"] for r in existing_users) + 1
    surnames = ["陈", "林", "黄", "周", "吴", "徐", "孙", "胡", "朱", "高", "郭", "何", "罗", "郑", "梁"]
    names = ["宇", "涵", "轩", "桐", "泽", "晨", "悦", "宁", "航", "嘉", "博", "思", "雨", "然", "浩"]
    new_users = []
    for i in range(30):
        c = rng.choice(campuses)
        ux, uy = _sample_point_in_polygon(rng, c["geom"])
        new_users.append(
            {
                "user_id": next_uid,
                "user_name": rng.choice(surnames) + rng.choice(names),
                "phone": f"138{rng.randint(10000000, 99999999)}",
                "reg_date": f"2025-09-{rng.randint(1, 28):02d}",
                "credit": rng.randint(80, 100),
                "geom": f"POINT({ux} {uy})",
            }
        )
        next_uid += 1
    db.insert_many("app_user", new_users, rebuild_index=True)

    # 扩充骑行订单轨迹至 ~50 条
    existing_orders = db.select_all("ride_order")
    all_users = db.select_all("app_user")
    all_bikes = db.select_all("bike")
    next_oid = max(r["order_id"] for r in existing_orders) + 1
    new_orders = []
    for i in range(44):
        s1, s2 = rng.sample(all_spots, 2)
        p1, p2 = spot_coords[s1["spot_id"]], spot_coords[s2["spot_id"]]
        mid_x = round((p1[0] + p2[0]) / 2 + rng.uniform(-0.0012, 0.0012), 6)
        mid_y = round((p1[1] + p2[1]) / 2 + rng.uniform(-0.0012, 0.0012), 6)
        dist_m = round(SpatialEngine.haversine_m(p1, (mid_x, mid_y)) + SpatialEngine.haversine_m((mid_x, mid_y), p2), 1)
        new_orders.append(
            {
                "order_id": next_oid,
                "user_id": rng.choice(all_users)["user_id"],
                "bike_id": rng.choice(all_bikes)["bike_id"],
                "start_spot_id": s1["spot_id"],
                "end_spot_id": s2["spot_id"],
                "start_time": f"2026-03-{rng.randint(1, 28):02d} {rng.randint(7, 21):02d}:10:00",
                "end_time": f"2026-03-{rng.randint(1, 28):02d} {rng.randint(7, 21):02d}:24:00",
                "distance": dist_m,
                "fee": round(max(1.5, dist_m / 600.0), 1),
                "track": f"LINESTRING({p1[0]} {p1[1]}, {mid_x} {mid_y}, {p2[0]} {p2[1]})",
            }
        )
        next_oid += 1
    db.insert_many("ride_order", new_orders, rebuild_index=True)


def enrich_logistics(db: Database):
    """将城市物流系统扩充至 660+ 条杭州真实城区经纬度空间与业务记录（保持全部主外键完整）"""
    rng = random.Random(202602)
    zones = {z["zone_id"]: z["geom"] for z in db.select_all("zones")}
    existing_st = db.select_all("stations")
    next_sid = max(r["station_id"] for r in existing_st) + 1

    # 1. 扩充物流网点至 20 个（真实杭州西湖/上城/拱墅经纬度）
    extra_stations = [
        ("高新软件园站", 1, 120.108, 30.252), ("西湖科创站", 1, 120.140, 30.246), ("文三路集散点", 1, 120.116, 30.276),
        ("未来城分拨站", 1, 120.146, 30.274), ("城西云谷站", 1, 120.095, 30.264), ("蒋村物流点", 1, 120.130, 30.280),
        ("钱江新城网点", 2, 120.174, 30.248), ("城东火车站驿站", 2, 120.212, 30.250), ("商业中心北站", 2, 120.170, 30.276),
        ("滨江电商仓", 2, 120.216, 30.272), ("四季青集配站", 2, 120.192, 30.268), ("城东空港转运站", 2, 120.222, 30.258),
        ("大学城西区站", 3, 120.116, 30.306), ("拱墅物流枢纽", 3, 120.166, 30.302), ("城北冷链仓", 3, 120.132, 30.328),
        ("数字港网点", 3, 120.184, 30.330),
    ]
    new_st = []
    for name, zid, sx, sy in extra_stations:
        new_st.append(
            {
                "station_id": next_sid,
                "station_name": name,
                "zone_id": zid,
                "capacity": rng.choice([300, 400, 500, 650, 800]),
                "geom": f"POINT({sx:.6f} {sy:.6f})",
            }
        )
        next_sid += 1
    db.insert_many("stations", new_st, rebuild_index=True)
    all_st = db.select_all("stations")
    st_coords = {s["station_id"]: Geometry.from_wkt(s["geom"]).centroid() for s in all_st}

    # 2. 扩充配送员（30名）与专车（30辆，严格 1:1 绑定）
    existing_couriers = db.select_all("couriers")
    existing_vehicles = db.select_all("vehicles")
    next_cid = max(r["courier_id"] for r in existing_couriers) + 1
    next_vid = max(r["vehicle_id"] for r in existing_vehicles) + 1
    surnames = ["陈", "林", "黄", "周", "吴", "徐", "孙", "胡", "朱", "高", "郭", "何", "罗", "郑", "梁", "谢"]
    given = ["磊", "洋", "勇", "艳", "杰", "娟", "涛", "明", "超", "秀", "霞", "平", "刚", "桂", "鹏", "辉"]
    vtypes = [("电动三轮", 250), ("电动面包车", 800), ("轻型厢货", 1500), ("新能源冷链车", 1200)]

    new_couriers, new_vehicles = [], []
    for _ in range(25):
        s = rng.choice(all_st)
        vt, load_kg = rng.choice(vtypes)
        new_couriers.append(
            {
                "courier_id": next_cid,
                "name": rng.choice(surnames) + rng.choice(given),
                "phone": f"138{rng.randint(10000000, 99999999)}",
                "station_id": s["station_id"],
            }
        )
        new_vehicles.append(
            {
                "vehicle_id": next_vid,
                "plate_no": f"浙A·D{next_vid + 1000}",
                "vehicle_type": vt,
                "max_load_kg": load_kg,
                "courier_id": next_cid,
            }
        )
        next_cid += 1
        next_vid += 1
    db.insert_many("couriers", new_couriers, rebuild_index=True)
    db.insert_many("vehicles", new_vehicles, rebuild_index=True)

    # 3. 扩充配送路径至 40 条（平滑辐射折线）
    existing_rt = db.select_all("routes")
    next_rid = max(r["route_id"] for r in existing_rt) + 1
    new_rt = []
    for _ in range(35):
        s = rng.choice(all_st)
        sx, sy = st_coords[s["station_id"]]
        ang = rng.uniform(0, 2 * math.pi)
        step1 = rng.uniform(0.008, 0.016)
        p2x = round(max(120.088, min(120.226, sx + math.cos(ang) * step1)), 6)
        p2y = round(max(30.238, min(30.336, sy + math.sin(ang) * step1 * 0.85)), 6)
        ang2 = ang + rng.uniform(-0.5, 0.5)
        step2 = rng.uniform(0.006, 0.014)
        p3x = round(max(120.088, min(120.226, p2x + math.cos(ang2) * step2)), 6)
        p3y = round(max(30.238, min(30.336, p2y + math.sin(ang2) * step2 * 0.85)), 6)
        dist_km = round((SpatialEngine.haversine_m((sx, sy), (p2x, p2y)) + SpatialEngine.haversine_m((p2x, p2y), (p3x, p3y))) / 1000.0, 2)
        new_rt.append(
            {
                "route_id": next_rid,
                "route_name": f"{s['station_name'][:4]}干线-{next_rid}",
                "station_id": s["station_id"],
                "length_km": max(1.0, dist_km),
                "geom": f"LINESTRING({sx:.6f} {sy:.6f}, {p2x:.6f} {p2y:.6f}, {p3x:.6f} {p3y:.6f})",
            }
        )
        next_rid += 1
    db.insert_many("routes", new_rt, rebuild_index=True)

    # 4. 扩充排班记录至 80 条（M:N 配送员-路径）
    all_couriers = db.select_all("couriers")
    all_routes = db.select_all("routes")
    existing_cr = db.select_all("courier_routes")
    next_aid = max(r["assign_id"] for r in existing_cr) + 1
    new_cr = []
    for _ in range(74):
        c = rng.choice(all_couriers)
        r = rng.choice(all_routes)
        new_cr.append(
            {
                "assign_id": next_aid,
                "courier_id": c["courier_id"],
                "route_id": r["route_id"],
                "shift_date": f"2026-04-{rng.randint(1, 28):02d}",
            }
        )
        next_aid += 1
    db.insert_many("courier_routes", new_cr, rebuild_index=True)

    # 5. 扩充快递订单收货点至 460 笔（真实杭州 6 大商圈/园区高斯聚集热点）
    existing_ord = db.select_all("orders")
    next_oid = max(r["order_id"] for r in existing_ord) + 1
    hotspots = [
        (1, 120.120, 30.264), (1, 120.142, 30.272),
        (2, 120.195, 30.258), (2, 120.175, 30.270),
        (3, 120.136, 30.314), (3, 120.190, 30.318),
    ]
    new_ord = []
    for i in range(452):
        s = rng.choice(all_st)
        if i % 4 != 0:
            zid, hx, hy = rng.choice(hotspots)
            ox, oy = _sample_point_in_polygon(rng, zones[zid], jitter_center=(hx, hy), sigma=0.009)
        else:
            zid = rng.choice([1, 2, 3])
            ox, oy = _sample_point_in_polygon(rng, zones[zid])
        new_ord.append(
            {
                "order_id": next_oid,
                "receiver": f"客户-{next_oid}",
                "weight_kg": round(rng.uniform(0.5, 25.0), 1),
                "status": rng.choices(["已签收", "配送中", "待揽收", "异常"], weights=[55, 28, 13, 4])[0],
                "station_id": s["station_id"],
                "geom": f"POINT({ox:.6f} {oy:.6f})",
            }
        )
        next_oid += 1
    db.insert_many("orders", new_ord, rebuild_index=True)


def enrich_lake(db: Database):
    rng = random.Random(202603)
    lakes = db.select_all("Lake")
    existing_st = db.select_all("Station")
    existing_ids = {s["Station_ID"] for s in existing_st}
    new_st = []
    idx = 200
    for lake in lakes:
        for j in range(7):
            sid = f"S{idx:04d}"
            while sid in existing_ids:
                idx += 1
                sid = f"S{idx:04d}"
            existing_ids.add(sid)
            x, y = _sample_point_in_polygon(rng, lake["geom"])
            new_st.append(
                {
                    "Station_ID": sid,
                    "Station_Name": f"{lake['Lake_Name']}加密浮标站{j + 1}",
                    "Lake_ID": lake["Lake_ID"],
                    "Longitude": x,
                    "Latitude": y,
                    "geom": f"POINT({x} {y})",
                    "Station_Type": rng.choice(["自动浮标站", "湖心监测站", "入湖河口站"]),
                    "Establish_Date": f"2025-0{rng.randint(1, 9)}-15",
                    "Status": rng.choices(["运行中", "维护中"], weights=[90, 10])[0],
                }
            )
            idx += 1
    db.insert_many("Station", new_st, rebuild_index=True)


def enrich_park(db: Database):
    rng = random.Random(202604)
    parks = db.select_all("park")
    existing_plots = db.select_all("green_plot")
    existing_ids = {p["plot_id"] for p in existing_plots}
    plot_types = ["乔木林", "草坪", "灌木丛", "花卉绿地", "湿地景观"]

    new_plots = []
    num = 9
    for park in parks:
        pg = Geometry.from_wkt(park["geom"])
        min_x, min_y, max_x, max_y = pg.mbr()
        w = (max_x - min_x) * 0.14
        h = (max_y - min_y) * 0.14
        for _ in range(12):
            pid = f"G{num:02d}"
            while pid in existing_ids:
                num += 1
                pid = f"G{num:02d}"
            existing_ids.add(pid)
            cx, cy = _sample_point_in_polygon(rng, park["geom"])
            dx, dy = w * rng.uniform(0.35, 0.75), h * rng.uniform(0.35, 0.75)
            poly = f"POLYGON(({cx - dx:.6f} {cy - dy:.6f}, {cx + dx:.6f} {cy - dy:.6f}, {cx + dx:.6f} {cy + dy:.6f}, {cx - dx:.6f} {cy + dy:.6f}, {cx - dx:.6f} {cy - dy:.6f}))"
            new_plots.append(
                {
                    "plot_id": pid,
                    "park_id": park["park_id"],
                    "plot_type": rng.choice(plot_types),
                    "area": round(rng.uniform(1200, 8500), 1),
                    "plant_count": rng.randint(40, 320),
                    "geom": poly,
                }
            )
            num += 1
    db.insert_many("green_plot", new_plots, rebuild_index=True)


def enrich_scenic(db: Database):
    rng = random.Random(202605)
    areas = db.select_all("ScenicArea")
    existing_spots = db.select_all("Spot")
    existing_sids = {s["spot_id"] for s in existing_spots}
    spot_types = ["自然风光", "人文古迹", "观景平台", "亲水栈道", "生态秘境"]

    new_spots = []
    num = 9
    for area in areas:
        for i in range(18):
            sid = f"S{num:03d}"
            while sid in existing_sids:
                num += 1
                sid = f"S{num:03d}"
            existing_sids.add(sid)
            x, y = _sample_point_in_polygon(rng, area["geom"])
            new_spots.append(
                {
                    "spot_id": sid,
                    "spot_name": f"{area['area_name'][:3]}景观点{num}",
                    "spot_type": rng.choice(spot_types),
                    "visit_min": rng.choice([20, 30, 45, 60]),
                    "area_id": area["area_id"],
                    "geom": f"POINT({x} {y})",
                }
            )
            num += 1
    db.insert_many("Spot", new_spots, rebuild_index=True)

    # 扩充服务设施至 ~35 个
    existing_fac = db.select_all("Facility")
    existing_fids = {f["fac_id"] for f in existing_fac}
    fac_types = ["游客驿站", "卫生间", "医疗点", "观光车站", "补给商店"]
    new_fac = []
    fnum = 8
    for area in areas:
        for i in range(14):
            fid = f"F{fnum:03d}"
            while fid in existing_fids:
                fnum += 1
                fid = f"F{fnum:03d}"
            existing_fids.add(fid)
            x, y = _sample_point_in_polygon(rng, area["geom"])
            new_fac.append(
                {
                    "fac_id": fid,
                    "fac_name": f"{rng.choice(fac_types)}-{fnum}",
                    "fac_type": rng.choice(fac_types),
                    "open_flag": rng.choices(["Y", "N"], weights=[85, 15])[0],
                    "area_id": area["area_id"],
                    "geom": f"POINT({x} {y})",
                }
            )
            fnum += 1
    db.insert_many("Facility", new_fac, rebuild_index=True)

    # 扩充步道至 18 条
    all_spots = db.select_all("Spot")
    existing_trails = db.select_all("Trail")
    existing_tids = {t["trail_id"] for t in existing_trails}
    new_trails = []
    tnum = 5
    for area in areas:
        a_spots = [s for s in all_spots if s["area_id"] == area["area_id"]]
        for i in range(7):
            tid = f"T{tnum:03d}"
            while tid in existing_tids:
                tnum += 1
                tid = f"T{tnum:03d}"
            existing_tids.add(tid)
            s1, s2, s3 = rng.sample(a_spots, 3)
            p1 = Geometry.from_wkt(s1["geom"]).centroid()
            p2 = Geometry.from_wkt(s2["geom"]).centroid()
            p3 = Geometry.from_wkt(s3["geom"]).centroid()
            length_m = round(SpatialEngine.haversine_m(p1, p2) + SpatialEngine.haversine_m(p2, p3), 1)
            new_trails.append(
                {
                    "trail_id": tid,
                    "trail_name": f"{area['area_name'][:3]}游览步道{tnum}",
                    "length_m": length_m,
                    "surface": rng.choice(["石板路", "木栈道", "塑胶绿道"]),
                    "difficulty": rng.choice(["轻松", "适中", "挑战"]),
                    "area_id": area["area_id"],
                    "geom": f"LINESTRING({p1[0]} {p1[1]}, {p2[0]} {p2[1]}, {p3[0]} {p3[1]})",
                }
            )
            tnum += 1
    db.insert_many("Trail", new_trails, rebuild_index=True)


ENRICHERS = {
    "bike": enrich_bike,
    "logistics": enrich_logistics,
    "lake": enrich_lake,
    "park": enrich_park,
    "scenic": enrich_scenic,
}


def enrich_system(sys_key: str, db: Database):
    fn = ENRICHERS.get(sys_key)
    if fn:
        fn(db)

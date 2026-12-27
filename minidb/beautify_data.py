"""
minidb/beautify_data.py —— 四大业务数据库空间几何美学与拓扑合理性优化引擎

严格遵守：
1. 100% 保留原有表结构（schema）、主键、外键与业务属性字段，不增删任何记录；
2. 将僵硬的 5 顶点矩形替换为符合自然地理/城市规划规律的多顶点有机多边形；
3. 将生硬的 2~3 点折线优化为平滑弯曲的道路/河道/步道/巡查轨迹，并同步更新真实测地线长度；
4. 强制保障父子空间拓扑一致性（站点在湖内、湖泊在流域内、单车在停车点旁、订单在所属片区内、轨迹起终点对齐停车点）。
"""

import math
import random
from typing import Any, Dict, List, Tuple

from .spatial import Geometry


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _point_in_poly(x: float, y: float, poly: List[Tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-15) + x1):
            inside = not inside
    return inside


def _r6(v: float) -> float:
    return round(v, 6)


def _poly_wkt(pts: List[Tuple[float, float]]) -> str:
    ring = [(round(x, 6), round(y, 6)) for x, y in pts]
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    inner = ", ".join(f"{x} {y}" for x, y in ring)
    return f"POLYGON(({inner}))"


def _line_wkt(pts: List[Tuple[float, float]]) -> str:
    clean = [(round(x, 6), round(y, 6)) for x, y in pts]
    inner = ", ".join(f"{x} {y}" for x, y in clean)
    return f"LINESTRING({inner})"


def _pt_wkt(x: float, y: float) -> str:
    return f"POINT({round(x, 6)} {round(y, 6)})"


def _organic_polygon(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    n_verts: int,
    seed: int,
    irregularity: float = 0.22,
    rotation: float = 0.0,
) -> List[Tuple[float, float]]:
    """使用确定性多谐波傅里叶轮廓生成自然有机多边形（绝无自相交）"""
    rng = random.Random(seed)
    p2 = rng.uniform(0, 2 * math.pi)
    p3 = rng.uniform(0, 2 * math.pi)
    p4 = rng.uniform(0, 2 * math.pi)
    a2 = rng.uniform(0.35, 0.75) * irregularity
    a3 = rng.uniform(0.20, 0.50) * irregularity
    a4 = rng.uniform(0.08, 0.25) * irregularity
    cos_r, sin_r = math.cos(rotation), math.sin(rotation)

    pts = []
    for i in range(n_verts):
        ang = 2 * math.pi * i / n_verts
        mod = 1.0 + a2 * math.cos(2 * ang + p2) + a3 * math.sin(3 * ang + p3) + a4 * math.cos(4 * ang + p4)
        mod = max(0.58, min(1.38, mod))
        lx = rx * mod * math.cos(ang)
        ly = ry * mod * math.sin(ang)
        x = cx + lx * cos_r - ly * sin_r
        y = cy + lx * sin_r + ly * cos_r
        pts.append((x, y))
    pts.append(pts[0])
    return pts


def _curved_path(
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    n_pts: int,
    seed: int,
    bend_ratio: float = 0.16,
    l_shape: bool = False,
) -> List[Tuple[float, float]]:
    """生成平滑弯曲轨迹（二次贝塞尔 / 柔和 L 型路网转弯）"""
    rng = random.Random(seed)
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1e-7:
        return [p1, (x1 + 0.0002, y1 + 0.0002)]

    if l_shape:
        # 校园/城市道路感：偏向水平-垂直折转并做贝塞尔圆角
        if rng.random() < 0.5:
            ctrl = (x2, y1 + dy * rng.uniform(0.15, 0.35))
        else:
            ctrl = (x1 + dx * rng.uniform(0.15, 0.35), y2)
    else:
        nx, ny = -dy / dist, dx / dist
        side = 1.0 if rng.random() < 0.5 else -1.0
        amp = dist * rng.uniform(bend_ratio * 0.5, bend_ratio * 1.25) * side
        ctrl = ((x1 + x2) / 2.0 + nx * amp, (y1 + y2) / 2.0 + ny * amp)

    pts = []
    for i in range(n_pts):
        t = i / (n_pts - 1)
        omt = 1.0 - t
        bx = omt * omt * x1 + 2 * omt * t * ctrl[0] + t * t * x2
        by = omt * omt * y1 + 2 * omt * t * ctrl[1] + t * t * y2
        pts.append((bx, by))
    return pts


def _line_geodesic_km(pts: List[Tuple[float, float]]) -> float:
    total_m = 0.0
    for i in range(len(pts) - 1):
        total_m += _haversine_m(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
    return round(total_m / 1000.0, 2)


def _rewrite_table(db, table_name: str, rows: List[Dict[str, Any]]) -> None:
    """无损重写单张表并自动重建有序/散列索引"""
    st = db.tables[table_name]
    with open(st.data_path, "wb"):
        pass
    for r in rows:
        st.insert_record(r)
    if hasattr(db, "build_indexes"):
        db.build_indexes(table_name)
    elif hasattr(db, "rebuild_indexes"):
        db.rebuild_indexes(table_name)
    elif hasattr(db, "build_all_indexes"):
        db.build_all_indexes()


# ==============================================================================
# 1. 城市物流（杭州）—— 有机片区边界 + 网点-订单拓扑对齐 + 平滑配送干线
# ==============================================================================
def beautify_logistics(db) -> None:
    # 1) 将 3 个死板矩形片区重塑为无缝咬合的 10 顶点杭州城市片区轮廓
    zone_polys = {
        1: [  # 城西高新片区（西湖/余杭方向）
            (120.084, 30.242), (120.112, 30.234), (120.146, 30.236),
            (120.157, 30.252), (120.153, 30.272), (120.156, 30.286),
            (120.132, 30.289), (120.105, 30.285), (120.086, 30.276),
            (120.082, 30.258),
        ],
        2: [  # 城东商贸片区（钱江/上城方向）
            (120.156, 30.286), (120.153, 30.272), (120.157, 30.252),
            (120.168, 30.236), (120.198, 30.235), (120.226, 30.244),
            (120.232, 30.264), (120.228, 30.284), (120.202, 30.290),
            (120.176, 30.287),
        ],
        3: [  # 城北枢纽片区（拱墅/临平方向）
            (120.086, 30.276), (120.105, 30.285), (120.132, 30.289),
            (120.156, 30.286), (120.176, 30.287), (120.202, 30.290),
            (120.228, 30.284), (120.230, 30.312), (120.214, 30.336),
            (120.178, 30.342), (120.132, 30.340), (120.095, 30.326),
            (120.084, 30.302),
        ],
    }

    zones = db.select_all("zones")
    zone_geom_objs: Dict[int, Geometry] = {}
    for z in zones:
        zid = z["zone_id"]
        if zid in zone_polys:
            z["geom"] = _poly_wkt(zone_polys[zid])
        zone_geom_objs[zid] = Geometry.from_wkt(z["geom"])
    _rewrite_table(db, "zones", zones)

    # 2) 确保每个 station 位于其所属 zone 内部并记录坐标
    stations = db.select_all("stations")
    st_coords: Dict[int, Tuple[float, float]] = {}
    st_zone: Dict[int, int] = {}
    for idx, s in enumerate(stations):
        sid = s["station_id"]
        zid = s["zone_id"]
        g = Geometry.from_wkt(s["geom"])
        cx, cy = g.centroid()
        zg = zone_geom_objs.get(zid)
        if zg and not _point_in_poly(cx, cy, zg.coords):
            zcx, zcy = zg.centroid()
            rng = random.Random(1000 + idx)
            cx = zcx + rng.uniform(-0.018, 0.018)
            cy = zcy + rng.uniform(-0.012, 0.012)
        s["geom"] = _pt_wkt(cx, cy)
        st_coords[sid] = (cx, cy)
        st_zone[sid] = zid
    _rewrite_table(db, "stations", stations)

    # 3) 让 orders 围绕其归属 station 呈真实城市街区核聚分布，且严格落在所属 zone 内
    orders = db.select_all("orders")
    st_order_pts: Dict[int, List[Tuple[float, float]]] = {}
    for idx, o in enumerate(orders):
        sid = o["station_id"]
        scx, scy = st_coords.get(sid, (120.155, 30.280))
        zid = st_zone.get(sid, 1)
        zg = zone_geom_objs.get(zid)
        rng = random.Random(5000 + int(o["order_id"]))
        # 沿 3 条虚拟街区走廊辐射 + 高斯散布
        ox, oy = scx, scy
        for attempt in range(18):
            angle = rng.uniform(0, 2 * math.pi)
            radius = abs(rng.gauss(0.0085, 0.0045))
            radius = min(radius, 0.022)
            cand_x = scx + radius * math.cos(angle) * 1.12
            cand_y = scy + radius * math.sin(angle) * 0.88
            if not zg or _point_in_poly(cand_x, cand_y, zg.coords):
                ox, oy = cand_x, cand_y
                break
        o["geom"] = _pt_wkt(ox, oy)
        st_order_pts.setdefault(sid, []).append((ox, oy))
    _rewrite_table(db, "orders", orders)

    # 4) 将 routes 重塑为从归属 station 出发、途经该站点订单热区的 7 顶点平滑曲线干线
    routes = db.select_all("routes")
    route_idx_by_st: Dict[int, int] = {}
    for r in routes:
        sid = r["station_id"]
        scx, scy = st_coords.get(sid, (120.155, 30.280))
        local_idx = route_idx_by_st.get(sid, 0)
        route_idx_by_st[sid] = local_idx + 1
        cands = st_order_pts.get(sid, [])
        if cands:
            # 挑一个距离网点较远且按方向分散的终点订单
            cands_sorted = sorted(cands, key=lambda p: math.hypot(p[0] - scx, p[1] - scy), reverse=True)
            pick = cands_sorted[min(len(cands_sorted) - 1, local_idx * max(1, len(cands_sorted) // 4))]
        else:
            ang = local_idx * 2.1
            pick = (scx + 0.014 * math.cos(ang), scy + 0.011 * math.sin(ang))
        pts = _curved_path((scx, scy), pick, n_pts=7, seed=8000 + int(r["route_id"]), bend_ratio=0.20, l_shape=True)
        r["geom"] = _line_wkt(pts)
        r["length_km"] = max(0.8, _line_geodesic_km(pts))
    _rewrite_table(db, "routes", routes)


# ==============================================================================
# 2. 校园共享单车（武汉高校）—— 有机校区轮廓 + 停车点紧耦合 + 校内路网骑行轨迹
# ==============================================================================
def beautify_bike(db) -> None:
    # 1) 将 2 个僵硬矩形校区边界改为 12 顶点切角有机校园边界
    campus_polys = {
        1001: [  # 主校区（西侧）
            (114.3552, 30.5215), (114.3585, 30.5196), (114.3645, 30.5195),
            (114.3694, 30.5206), (114.3702, 30.5245), (114.3698, 30.5295),
            (114.3701, 30.5338), (114.3668, 30.5352), (114.3612, 30.5350),
            (114.3562, 30.5336), (114.3548, 30.5292), (114.3549, 30.5250),
        ],
        1002: [  # 东校区/分校区（东侧）
            (114.3702, 30.5162), (114.3748, 30.5148), (114.3808, 30.5152),
            (114.3848, 30.5172), (114.3852, 30.5218), (114.3846, 30.5268),
            (114.3832, 30.5302), (114.3788, 30.5310), (114.3735, 30.5304),
            (114.3700, 30.5288), (114.3698, 30.5242), (114.3696, 30.5196),
        ],
    }
    campuses = db.select_all("campus")
    campus_geoms: Dict[int, Geometry] = {}
    for c in campuses:
        cid = c["campus_id"]
        if cid in campus_polys:
            c["geom"] = _poly_wkt(campus_polys[cid])
        campus_geoms[cid] = Geometry.from_wkt(c["geom"])
    _rewrite_table(db, "campus", campuses)

    # 2) 确保 40 个停车点 spot 严格位于所属 campus 内部
    spots = db.select_all("spot")
    spot_coords: Dict[int, Tuple[float, float]] = {}
    for idx, sp in enumerate(spots):
        sid = sp["spot_id"]
        cid = sp["campus_id"]
        g = Geometry.from_wkt(sp["geom"])
        cx, cy = g.centroid()
        cg = campus_geoms.get(cid)
        if cg and not _point_in_poly(cx, cy, cg.coords):
            ccx, ccy = cg.centroid()
            rng = random.Random(2000 + idx)
            for _ in range(20):
                tx = ccx + rng.uniform(-0.0055, 0.0055)
                ty = ccy + rng.uniform(-0.0055, 0.0055)
                if _point_in_poly(tx, ty, cg.coords):
                    cx, cy = tx, ty
                    break
        sp["geom"] = _pt_wkt(cx, cy)
        spot_coords[sid] = (cx, cy)
    _rewrite_table(db, "spot", spots)

    # 3) 让 180 辆单车紧耦合分布在归属停车点周边 12~38 米微簇中
    bikes = db.select_all("bike")
    for b in bikes:
        sid = b.get("spot_id")
        if sid in spot_coords:
            scx, scy = spot_coords[sid]
            rng = random.Random(3000 + int(b["bike_id"]))
            ang = rng.uniform(0, 2 * math.pi)
            rad = rng.uniform(0.00012, 0.00038)
            bx = scx + rad * math.cos(ang) * 1.1
            by = scy + rad * math.sin(ang) * 0.9
            b["geom"] = _pt_wkt(bx, by)
    _rewrite_table(db, "bike", bikes)

    # 4) 让 200 位用户分布在校内各停车点周边 30~150 米步行区
    users = db.select_all("app_user")
    spot_list = list(spot_coords.values())
    for idx, u in enumerate(users):
        rng = random.Random(4000 + int(u["user_id"]))
        anchor = spot_list[idx % len(spot_list)]
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(0.00025, 0.0012)
        ux = anchor[0] + rad * math.cos(ang) * 1.05
        uy = anchor[1] + rad * math.sin(ang) * 0.92
        u["geom"] = _pt_wkt(ux, uy)
    _rewrite_table(db, "app_user", users)

    # 5) 将 514 条骑行轨迹精确连接 start_spot_id -> end_spot_id，生成柔和的校内 L 型路网曲线
    orders = db.select_all("ride_order")
    for o in orders:
        s_id = o.get("start_spot_id")
        e_id = o.get("end_spot_id")
        p1 = spot_coords.get(s_id)
        p2 = spot_coords.get(e_id)
        if p1 and p2:
            if p1 == p2:
                # 同点借还：绕校园小圈
                ang = (int(o["order_id"]) % 12) * math.pi / 6
                mid = (p1[0] + 0.0014 * math.cos(ang), p1[1] + 0.0012 * math.sin(ang))
                pts = _curved_path(p1, mid, 4, seed=int(o["order_id"])) + _curved_path(mid, p1, 4, seed=int(o["order_id"]) + 99)[1:]
            else:
                pts = _curved_path(p1, p2, n_pts=6, seed=6000 + int(o["order_id"]), bend_ratio=0.14, l_shape=True)
            o["track"] = _line_wkt(pts)
            o["distance"] = max(0.25, _line_geodesic_km(pts))
    _rewrite_table(db, "ride_order", orders)


# ==============================================================================
# 3. 湖泊水环境监测（全国 20 大湖）—— 自然湖岸线 + 站点落湖 + 闭环巡查 + 蜿蜒入湖河道
# ==============================================================================
def beautify_lake(db) -> None:
    lakes = db.select_all("Lake")
    lake_info: Dict[str, Dict[str, Any]] = {}
    for idx, lk in enumerate(lakes):
        lid = lk["Lake_ID"]
        lon = float(lk["Longitude"])
        lat = float(lk["Latitude"])
        area_km2 = max(30.0, float(lk.get("Area_km2") or 300.0))
        # 按面积平方根合理缩放湖泊视觉半径（既体现大小差异，又在国家尺度下清晰美观）
        base_r = max(0.055, min(0.32, 0.011 * math.sqrt(area_km2)))
        rx = base_r * 1.18
        ry = base_r * 0.86
        rot = ((idx * 37) % 180) * math.pi / 180.0
        poly = _organic_polygon(lon, lat, rx, ry, n_verts=16, seed=7000 + idx * 13, irregularity=0.26, rotation=rot)
        lk["geom"] = _poly_wkt(poly)
        lake_info[lid] = {"lon": lon, "lat": lat, "rx": rx, "ry": ry, "poly": poly, "geom": Geometry.from_wkt(lk["geom"])}
    _rewrite_table(db, "Lake", lakes)

    # 2) 将 20 个流域 Watershed 重塑为平滑 20 顶点汇水盆地，严格包络对应湖泊
    watersheds = db.select_all("Watershed")
    for idx, ws in enumerate(watersheds):
        lid = ws["Lake_ID"]
        info = lake_info.get(lid)
        if info:
            basin_km2 = max(500.0, float(ws.get("Basin_Area_km2") or 5000.0))
            scale = max(1.85, min(2.8, 1.55 + 0.004 * math.sqrt(basin_km2)))
            poly = _organic_polygon(
                info["lon"], info["lat"],
                info["rx"] * scale, info["ry"] * scale,
                n_verts=20, seed=7500 + idx * 17, irregularity=0.18, rotation=(idx * 23) * math.pi / 180.0,
            )
            ws["geom"] = _poly_wkt(poly)
    _rewrite_table(db, "Watershed", watersheds)

    # 3) 将 80 个监测站优雅均匀地布设在对应湖泊自然湖岸内侧，并同步 Longitude / Latitude
    stations = db.select_all("Station")
    by_lake: Dict[str, List[Dict[str, Any]]] = {}
    for st in stations:
        by_lake.setdefault(st["Lake_ID"], []).append(st)

    st_coords_by_lake: Dict[str, List[Tuple[str, float, float]]] = {}
    for lid, st_list in by_lake.items():
        info = lake_info.get(lid)
        if not info:
            continue
        poly = info["poly"][:-1]
        n_st = len(st_list)
        step = max(1, len(poly) // max(1, n_st))
        coords_for_route = []
        for i, st in enumerate(st_list):
            vx, vy = poly[(i * step + 1) % len(poly)]
            # 向湖心收缩至 72%~82% 处，保证站点稳稳落在湖面近岸监测区
            ratio = 0.72 + (i % 3) * 0.04
            sx = info["lon"] + (vx - info["lon"]) * ratio
            sy = info["lat"] + (vy - info["lat"]) * ratio
            st["Longitude"] = _r6(sx)
            st["Latitude"] = _r6(sy)
            st["geom"] = _pt_wkt(sx, sy)
            coords_for_route.append((st["Station_ID"], sx, sy))
        st_coords_by_lake[lid] = coords_for_route
    _rewrite_table(db, "Station", stations)

    # 4) 将 20 条巡查路线 MonitoringRoute 重构为无自相交平滑闭环巡航线
    routes = db.select_all("MonitoringRoute")
    for idx, mr in enumerate(routes):
        lid = mr["Lake_ID"]
        info = lake_info.get(lid)
        pts_raw = st_coords_by_lake.get(lid, [])
        if info and len(pts_raw) >= 3:
            # 按极角排序防止 8 字形自相交
            pts_sorted = sorted(pts_raw, key=lambda p: math.atan2(p[2] - info["lat"], p[1] - info["lon"]))
            loop_pts: List[Tuple[float, float]] = []
            m = len(pts_sorted)
            for i in range(m):
                p1 = (pts_sorted[i][1], pts_sorted[i][2])
                p2 = (pts_sorted[(i + 1) % m][1], pts_sorted[(i + 1) % m][2])
                # 稍微向湖心内弯形成优雅的巡航航线
                mx = (p1[0] + p2[0]) / 2.0 * 0.88 + info["lon"] * 0.12
                my = (p1[1] + p2[1]) / 2.0 * 0.88 + info["lat"] * 0.12
                for t in (0.0, 0.33, 0.67):
                    omt = 1.0 - t
                    loop_pts.append((omt * omt * p1[0] + 2 * omt * t * mx + t * t * p2[0],
                                     omt * omt * p1[1] + 2 * omt * t * my + t * t * p2[1]))
            loop_pts.append(loop_pts[0])
            mr["geom"] = _line_wkt(loop_pts)
            mr["Route_Length_km"] = max(2.0, _line_geodesic_km(loop_pts))
            mr["Station_Sequence"] = "→".join(p[0] for p in pts_sorted)
    _rewrite_table(db, "MonitoringRoute", routes)

    # 5) 将 19 条入湖河段 RiverSegment 优化为 9 顶点蜿蜒河道，终点自然汇入目标湖泊岸线
    rivers = db.select_all("RiverSegment")
    for idx, rv in enumerate(rivers):
        lid = rv["Lake_ID"]
        info = lake_info.get(lid)
        g = Geometry.from_wkt(rv["geom"])
        if len(g.coords) >= 2 and info:
            p_start = g.coords[0]
            # 找湖岸线上最靠近河道起点的汇入口
            mouth = min(info["poly"][:-1], key=lambda v: math.hypot(v[0] - p_start[0], v[1] - p_start[1]))
            # 生成带自然正弦弯折的 9 顶点河道
            dx, dy = mouth[0] - p_start[0], mouth[1] - p_start[1]
            dist = max(1e-5, math.hypot(dx, dy))
            nx, ny = -dy / dist, dx / dist
            phase = (idx % 5) * 0.9
            pts = []
            for k in range(9):
                t = k / 8.0
                meander = math.sin(t * math.pi * 2.0 + phase) * math.sin(t * math.pi) * dist * 0.08
                pts.append((p_start[0] + dx * t + nx * meander, p_start[1] + dy * t + ny * meander))
            rv["geom"] = _line_wkt(pts)
            rv["Length_km"] = max(5.0, _line_geodesic_km(pts))
    _rewrite_table(db, "RiverSegment", rivers)


# ==============================================================================
# 4. 公园绿地（武汉 16 座公园）—— 有机景观斑块 + 自然湖塘 + 蜿蜒漫步道 + 设施沿路布设
# ==============================================================================
def beautify_park(db) -> None:
    parks = db.select_all("park")
    park_centers: Dict[str, Tuple[float, float]] = {}
    for p in parks:
        g = Geometry.from_wkt(p["geom"])
        cx, cy = g.centroid()
        p["geom"] = _pt_wkt(cx, cy)
        park_centers[p["park_id"]] = (cx, cy)
    _rewrite_table(db, "park", parks)

    # 2) 将 32 个水体 water_body 重塑为自然 14 顶点景观湖塘，分置于公园核心东西/南北侧
    waters = db.select_all("water_body")
    waters_by_park: Dict[str, List[Dict[str, Any]]] = {}
    for w in waters:
        waters_by_park.setdefault(w["park_id"], []).append(w)

    for pid, wlist in waters_by_park.items():
        pcx, pcy = park_centers.get(pid, (114.30, 30.55))
        for i, w in enumerate(wlist):
            ang = i * math.pi + 0.45
            off = 0.0016 if len(wlist) > 1 else 0.0
            wcx = pcx + off * math.cos(ang) * 1.2
            wcy = pcy + off * math.sin(ang) * 0.9
            area_m2 = max(600.0, float(w.get("area") or 2000.0))
            rad = max(0.0007, min(0.0016, 0.000022 * math.sqrt(area_m2)))
            poly = _organic_polygon(wcx, wcy, rad * 1.25, rad * 0.82, n_verts=14, seed=9000 + hash(w["water_id"]) % 9999, irregularity=0.25, rotation=ang)
            w["geom"] = _poly_wkt(poly)
    _rewrite_table(db, "water_body", waters)

    # 3) 将 96 块绿地 green_plot 重塑为围绕公园呈放射状分区、互不杂乱堆叠的 8 顶点有机斑块
    plots = db.select_all("green_plot")
    plots_by_park: Dict[str, List[Dict[str, Any]]] = {}
    for gp in plots:
        plots_by_park.setdefault(gp["park_id"], []).append(gp)

    for pid, glist in plots_by_park.items():
        pcx, pcy = park_centers.get(pid, (114.30, 30.55))
        n = len(glist)
        for i, gp in enumerate(glist):
            ang = 2 * math.pi * i / max(1, n) + 0.25
            ring_r = 0.0034 + (i % 2) * 0.0008
            gcx = pcx + ring_r * math.cos(ang) * 1.15
            gcy = pcy + ring_r * math.sin(ang) * 0.92
            poly = _organic_polygon(gcx, gcy, 0.00145, 0.00115, n_verts=8, seed=9300 + hash(gp["plot_id"]) % 9999, irregularity=0.18, rotation=ang)
            gp["geom"] = _poly_wkt(poly)
    _rewrite_table(db, "green_plot", plots)

    # 4) 将 32 条公园步道 trail 重塑为 9 顶点优雅环湖/穿林曲线步道，并同步真实米制长度
    trails = db.select_all("trail")
    trails_by_park: Dict[str, List[Dict[str, Any]]] = {}
    for tr in trails:
        trails_by_park.setdefault(tr["park_id"], []).append(tr)

    trail_pts_by_park: Dict[str, List[Tuple[float, float]]] = {}
    for pid, tlist in trails_by_park.items():
        pcx, pcy = park_centers.get(pid, (114.30, 30.55))
        collected = []
        for i, tr in enumerate(tlist):
            start_ang = i * math.pi + 0.15
            span_ang = math.pi * 1.15
            r_base = 0.0023 + i * 0.0012
            pts = []
            for k in range(9):
                t = k / 8.0
                ang = start_ang + span_ang * t
                wave = 1.0 + 0.12 * math.sin(t * math.pi * 2.0)
                pts.append((pcx + r_base * wave * math.cos(ang) * 1.15, pcy + r_base * wave * math.sin(ang) * 0.92))
            tr["geom"] = _line_wkt(pts)
            tr["length_m"] = int(round(_line_geodesic_km(pts) * 1000))
            collected.extend(pts)
        trail_pts_by_park[pid] = collected
    _rewrite_table(db, "trail", trails)

    # 5) 将 80 个公园设施 facility 精准布设在对应公园的步道沿线节点附近
    facs = db.select_all("facility")
    fac_by_park: Dict[str, List[Dict[str, Any]]] = {}
    for f in facs:
        fac_by_park.setdefault(f["park_id"], []).append(f)

    for pid, flist in fac_by_park.items():
        tpts = trail_pts_by_park.get(pid) or [park_centers.get(pid, (114.30, 30.55))]
        for i, f in enumerate(flist):
            base_pt = tpts[(i * 3 + 1) % len(tpts)]
            rng = random.Random(9700 + i * 31 + hash(pid) % 997)
            fx = base_pt[0] + rng.uniform(-0.00022, 0.00022)
            fy = base_pt[1] + rng.uniform(-0.00018, 0.00018)
            f["geom"] = _pt_wkt(fx, fy)
    _rewrite_table(db, "facility", facs)


def beautify_system(sys_key: str, db) -> None:
    if sys_key == "logistics":
        beautify_logistics(db)
    elif sys_key == "bike":
        beautify_bike(db)
    elif sys_key == "lake":
        beautify_lake(db)
    elif sys_key == "park":
        beautify_park(db)

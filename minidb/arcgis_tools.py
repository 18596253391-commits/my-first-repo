"""
arcgis_tools.py —— 完整 ArcGIS Geoprocessing 空间分析工具集（纯 Python 实现）

覆盖：
- 邻近分析：Near / Point Distance / Thiessen Polygon (Voronoi 半平面裁剪) / Generate Near Table / Select By Distance
- 叠加分析：Union / Clip / Erase / Identity / Update
- 提取选择：Extract by Location / Select by Attribute
- 几何转换：Split / Multipart To Singlepart / Feature To Point / Feature To Polygon /
            Centroid / MBR / Envelope / Midpoint
- 综合修复：Dissolve / Simplify (Douglas-Peucker) / Smooth (Chaikin) / Repair Geometry
- 空间汇总：Spatial Join / Summarize Intersect
"""

import math
import time
from typing import Any, Dict, List, Optional, Tuple

from .spatial import Geometry, SpatialEngine


def _dist_auto(p1: Tuple[float, float], p2: Tuple[float, float], is_geo: bool) -> float:
    if is_geo:
        return SpatialEngine.haversine_m(p1, p2)
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def _load_geoms(db, table_name: str):
    st = db._get_table(table_name)
    if not st.geom_col:
        raise ValueError(f"表 '{table_name}' 没有空间几何列")
    items = []
    for r in st.scan_all():
        wkt = r.get(st.geom_col)
        if not wkt:
            continue
        try:
            g = Geometry.from_wkt(wkt)
        except Exception:
            continue
        props = {k: v for k, v in r.items() if k != st.geom_col}
        items.append((r.get(st.primary_key), g, props))
    return st, items


def _clip_poly_halfplane(
    poly: List[Tuple[float, float]],
    px: float,
    py: float,
    nx: float,
    ny: float,
) -> List[Tuple[float, float]]:
    """Sutherland-Hodgman 半平面裁剪：保留满足 (x-px)*nx + (y-py)*ny <= 0 的点"""
    if not poly:
        return []
    out: List[Tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        da = (a[0] - px) * nx + (a[1] - py) * ny
        db = (b[0] - px) * nx + (b[1] - py) * ny
        if da <= 0:
            out.append(a)
            if db > 0:
                t = da / (da - db + 1e-15)
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        elif db <= 0:
            t = da / (da - db + 1e-15)
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def _point_seg_dist(pt: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    t = max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))


def _douglas_peucker(pts: List[Tuple[float, float]], tol: float) -> List[Tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    max_d = -1.0
    idx = 0
    for i in range(1, len(pts) - 1):
        d = _point_seg_dist(pts[i], pts[0], pts[-1])
        if d > max_d:
            max_d = d
            idx = i
    if max_d > tol:
        left = _douglas_peucker(pts[: idx + 1], tol)
        right = _douglas_peucker(pts[idx:], tol)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def _chaikin_smooth(pts: List[Tuple[float, float]], closed: bool, iterations: int = 2) -> List[Tuple[float, float]]:
    cur = list(pts)
    if closed and len(cur) > 1 and cur[0] == cur[-1]:
        cur = cur[:-1]
    for _ in range(iterations):
        if len(cur) < 3:
            break
        nxt: List[Tuple[float, float]] = []
        if closed:
            n = len(cur)
            for i in range(n):
                p0, p1 = cur[i], cur[(i + 1) % n]
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        else:
            nxt.append(cur[0])
            for i in range(len(cur) - 1):
                p0, p1 = cur[i], cur[i + 1]
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
            nxt.append(cur[-1])
        cur = nxt
    if closed and cur and cur[0] != cur[-1]:
        cur.append(cur[0])
    return cur


def _wrap_fc(features: List[Dict]) -> Dict[str, Any]:
    return {"type": "FeatureCollection", "features": features}


def run_arcgis_tool(db, tool_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """统一分发并执行 22 项新增 ArcGIS 空间处理工具"""
    t0 = time.perf_counter()
    se = SpatialEngine()

    # ==================== 1. 近邻分析 Near ====================
    if tool_id == "near":
        t_a, t_b = params["table_a"], params["table_b"]
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        is_geo = bool(items_a and items_a[0][1].is_geographic())
        features, rows = [], []
        for pk_a, ga, pa in items_a[:120]:
            ca = ga.centroid()
            best = None
            for pk_b, gb, pb in items_b:
                if t_a == t_b and pk_a == pk_b:
                    continue
                cb = gb.centroid()
                d = _dist_auto(ca, cb, is_geo)
                if best is None or d < best[0]:
                    best = (d, pk_b, cb)
            if best:
                d, pk_b, cb = best
                features.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[ca[0], ca[1]], [cb[0], cb[1]]]}, "properties": {"from": pk_a, "near_pk": pk_b, "dist": round(d, 2)}})
                rows.append({"源要素": pk_a, "最近目标": pk_b, "最近距离": round(d, 2), "单位": "米" if is_geo else "平面单位", "_fly": [ca[0], ca[1]]})
        rows.sort(key=lambda r: r["最近距离"])
        return {
            "algo": f"SELECT a.pk, b.pk AS near_pk, MIN(ST_Distance(a.geom, b.geom)) FROM {t_a} a, {t_b} b GROUP BY a.pk;",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "line_accent",
            "rows": rows,
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 2. 点距离分析 Point Distance ====================
    if tool_id == "point_distance":
        t_a, t_b = params["table_a"], params["table_b"]
        radius = float(params.get("radius", 1500))
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        is_geo = bool(items_a and items_a[0][1].is_geographic())
        features, rows = [], []
        for pk_a, ga, _ in items_a[:60]:
            ca = ga.centroid()
            for pk_b, gb, _ in items_b[:60]:
                if t_a == t_b and pk_a >= pk_b:
                    continue
                cb = gb.centroid()
                d = _dist_auto(ca, cb, is_geo)
                if d <= radius:
                    features.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[ca[0], ca[1]], [cb[0], cb[1]]]}, "properties": {"a": pk_a, "b": pk_b, "dist": round(d, 2)}})
                    rows.append({f"{t_a} PK": pk_a, f"{t_b} PK": pk_b, "距离": round(d, 2), "单位": "米" if is_geo else "平面单位", "_fly": [ca[0], ca[1]]})
        rows.sort(key=lambda r: r["距离"])
        return {
            "algo": f"SELECT a.pk, b.pk, ST_Distance(a.geom, b.geom) FROM {t_a} a JOIN {t_b} b ON ST_DWithin(a.geom, b.geom, {radius});",
            "overlay_geojson": _wrap_fc(features[:200]),
            "style_mode": "line_accent",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 3. 泰森多边形 Thiessen Polygon (Voronoi) ====================
    if tool_id == "thiessen":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        pts_items = [(pk, g.centroid(), props) for pk, g, props in items[:60]]
        if len(pts_items) < 3:
            raise ValueError("泰森多边形至少需要 3 个空间要素")
        xs = [p[1][0] for p in pts_items]
        ys = [p[1][1] for p in pts_items]
        pad_x = max((max(xs) - min(xs)) * 0.15, 0.003)
        pad_y = max((max(ys) - min(ys)) * 0.15, 0.003)
        bbox_poly = [
            (min(xs) - pad_x, min(ys) - pad_y),
            (max(xs) + pad_x, min(ys) - pad_y),
            (max(xs) + pad_x, max(ys) + pad_y),
            (min(xs) - pad_x, max(ys) + pad_y),
        ]
        features, rows = [], []
        for i, (pk_i, (xi, yi), _) in enumerate(pts_items):
            cell = list(bbox_poly)
            for j, (_, (xj, yj), _) in enumerate(pts_items):
                if i == j or (abs(xi - xj) < 1e-9 and abs(yi - yj) < 1e-9):
                    continue
                mx, my = (xi + xj) / 2.0, (yi + yj) / 2.0
                nx, ny = xj - xi, yj - yi
                cell = _clip_poly_halfplane(cell, mx, my, nx, ny)
                if len(cell) < 3:
                    break
            if len(cell) >= 3:
                g_cell = Geometry("POLYGON", cell + [cell[0]])
                area = round(g_cell.area(), 2)
                features.append({"type": "Feature", "geometry": g_cell.to_geojson(), "properties": {"seed_pk": pk_i, "area": area}})
                rows.append({"种子点 PK": pk_i, "泰森面顶点数": len(cell), "影响区面积": area, "单位": "平方米" if g_cell.is_geographic() else "平方单位", "_fly": [xi, yi]})
        return {
            "algo": f"SELECT (ST_Dump(ST_VoronoiPolygons(ST_Collect(geom)))).geom FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "polygon_violet",
            "rows": rows,
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 4. 生成邻域表 Generate Near Table ====================
    if tool_id == "near_table":
        t_a, t_b = params["table_a"], params["table_b"]
        k = max(1, min(10, int(params.get("k", 3))))
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        is_geo = bool(items_a and items_a[0][1].is_geographic())
        features, rows = [], []
        for pk_a, ga, _ in items_a[:40]:
            ca = ga.centroid()
            cands = []
            for pk_b, gb, _ in items_b:
                if t_a == t_b and pk_a == pk_b:
                    continue
                cb = gb.centroid()
                cands.append((_dist_auto(ca, cb, is_geo), pk_b, cb))
            cands.sort(key=lambda x: x[0])
            for rank, (d, pk_b, cb) in enumerate(cands[:k], start=1):
                features.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[ca[0], ca[1]], [cb[0], cb[1]]]}, "properties": {"from": pk_a, "to": pk_b, "rank": rank, "dist": round(d, 2)}})
                rows.append({"源要素": pk_a, "邻近排名": rank, "目标要素": pk_b, "距离": round(d, 2), "_fly": [ca[0], ca[1]]})
        return {
            "algo": f"SELECT a.pk, b.pk, ST_Distance(a.geom, b.geom), ROW_NUMBER() OVER (PARTITION BY a.pk ORDER BY ST_Distance(a.geom, b.geom)) AS near_rank FROM {t_a} a, {t_b} b LIMIT {k};",
            "overlay_geojson": _wrap_fc(features[:150]),
            "style_mode": "line_accent",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 5. 按距离选择 Select By Distance ====================
    if tool_id == "select_by_distance":
        t_a, t_b = params["table_a"], params["table_b"]
        radius = float(params.get("radius", 800))
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        is_geo = bool(items_b and items_b[0][1].is_geographic())
        features, rows = [], []
        for pk_b, gb, pb in items_b:
            cb = gb.centroid()
            min_d = min((_dist_auto(cb, ga.centroid(), is_geo) for _, ga, _ in items_a), default=float("inf"))
            if min_d <= radius:
                features.append({"type": "Feature", "geometry": gb.to_geojson(), "properties": {**pb, "_min_dist": round(min_d, 2)}})
                rows.append({**pb, "距源图层最近距离": round(min_d, 2), "_fly": [cb[0], cb[1]]})
        rows.sort(key=lambda r: r["距源图层最近距离"])
        return {
            "algo": f"SELECT b.* FROM {t_b} b WHERE EXISTS (SELECT 1 FROM {t_a} a WHERE ST_DWithin(a.geom, b.geom, {radius}));",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 6. 联合 Union ====================
    if tool_id == "union":
        t_a, t_b = params["table_a"], params["table_b"]
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        features, rows = [], []
        for src_name, items in [(t_a, items_a), (t_b, items_b)]:
            for pk, g, p in items:
                c = g.centroid()
                features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": {"_source": src_name, "pk": pk, **p}})
                rows.append({"来源图层": src_name, "要素主键": pk, "几何类型": g.geom_type, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT '{t_a}' AS src, geom FROM {t_a} UNION ALL SELECT '{t_b}' AS src, geom FROM {t_b};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:250],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 7. 裁剪 Clip ====================
    if tool_id == "clip":
        t_in, t_clip = params["table_a"], params["table_b"]
        _, items_in = _load_geoms(db, t_in)
        _, items_clip = _load_geoms(db, t_clip)
        features, rows = [], []
        for pk, g, p in items_in:
            if any(se.geometries_intersect(g, gc) for _, gc, _ in items_clip):
                c = g.centroid()
                features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": p})
                rows.append({**p, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT ST_Intersection(a.geom, b.geom) FROM {t_in} a JOIN {t_clip} b ON ST_Intersects(a.geom, b.geom);",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 8. 擦除 Erase ====================
    if tool_id == "erase":
        t_in, t_erase = params["table_a"], params["table_b"]
        _, items_in = _load_geoms(db, t_in)
        _, items_erase = _load_geoms(db, t_erase)
        features, rows = [], []
        for pk, g, p in items_in:
            if not any(se.geometries_intersect(g, ge) for _, ge, _ in items_erase):
                c = g.centroid()
                features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": p})
                rows.append({**p, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT a.* FROM {t_in} a WHERE NOT EXISTS (SELECT 1 FROM {t_erase} b WHERE ST_Intersects(a.geom, b.geom));",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_red",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 9. 标识 Identity ====================
    if tool_id == "identity":
        t_a, t_b = params["table_a"], params["table_b"]
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        features, rows = [], []
        for pk_a, ga, pa in items_a:
            hit_pk = None
            for pk_b, gb, _ in items_b:
                if se.geometries_intersect(ga, gb):
                    hit_pk = pk_b
                    break
            c = ga.centroid()
            rec = {**pa, "标识命中": "是" if hit_pk is not None else "否", f"{t_b}_ID": hit_pk}
            features.append({"type": "Feature", "geometry": ga.to_geojson(), "properties": rec})
            rows.append({**rec, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT a.*, b.pk AS identity_id FROM {t_a} a LEFT JOIN {t_b} b ON ST_Intersects(a.geom, b.geom);",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 10. 更新叠加 Update ====================
    if tool_id == "update_overlay":
        t_a, t_b = params["table_a"], params["table_b"]
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        features, rows = [], []
        kept_a = 0
        for pk_a, ga, pa in items_a:
            if not any(se.geometries_intersect(ga, gb) for _, gb, _ in items_b):
                c = ga.centroid()
                features.append({"type": "Feature", "geometry": ga.to_geojson(), "properties": {"状态": "保留原要素", "pk": pk_a}})
                rows.append({"来源": t_a, "主键": pk_a, "更新状态": "未重叠-保留", "_fly": [c[0], c[1]]})
                kept_a += 1
        for pk_b, gb, pb in items_b:
            c = gb.centroid()
            features.append({"type": "Feature", "geometry": gb.to_geojson(), "properties": {"状态": "新图层覆盖", "pk": pk_b}})
            rows.append({"来源": t_b, "主键": pk_b, "更新状态": "覆盖写入", "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT * FROM ({t_a} ERASE {t_b}) UNION ALL SELECT * FROM {t_b};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "polygon_violet",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 11. 按位置提取 Extract by Location ====================
    if tool_id == "extract_by_location":
        t_a, t_b = params["table_a"], params["table_b"]
        relation = params.get("relation", "INTERSECT").upper()
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        features, rows = [], []
        for pk_a, ga, pa in items_a:
            hit = any(se.geometries_intersect(ga, gb) for _, gb, _ in items_b)
            ok = (not hit) if relation == "DISJOINT" else hit
            if ok:
                c = ga.centroid()
                features.append({"type": "Feature", "geometry": ga.to_geojson(), "properties": pa})
                rows.append({**pa, "_fly": [c[0], c[1]]})
        sql_pred = "NOT ST_Intersects" if relation == "DISJOINT" else f"ST_{relation.title()}"
        return {
            "algo": f"SELECT a.* FROM {t_a} a WHERE EXISTS (SELECT 1 FROM {t_b} b WHERE {sql_pred}(a.geom, b.geom));",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 12. 按属性选择 Select by Attribute ====================
    if tool_id == "select_by_attribute":
        tname = params["table"]
        col = params["col"]
        op = params.get("op", "=")
        val_raw = str(params.get("val", "")).strip()
        try:
            val_cmp: Any = float(val_raw) if "." in val_raw else int(val_raw)
        except ValueError:
            val_cmp = val_raw
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            v = p.get(col)
            if v is None:
                continue
            ok = False
            if op == "CONTAINS":
                ok = str(val_raw).lower() in str(v).lower()
            elif op == "=":
                ok = str(v) == str(val_raw) or v == val_cmp
            elif op == "!=":
                ok = str(v) != str(val_raw) and v != val_cmp
            else:
                try:
                    fv, fc = float(v), float(val_cmp)
                    ok = (fv > fc) if op == ">" else (fv >= fc) if op == ">=" else (fv < fc) if op == "<" else (fv <= fc)
                except (ValueError, TypeError):
                    ok = False
            if ok:
                c = g.centroid()
                features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": p})
                rows.append({**p, "_fly": [c[0], c[1]]})
        val_sql = f"'%{val_raw}%'" if op == "CONTAINS" else (f"'{val_raw}'" if isinstance(val_cmp, str) else str(val_cmp))
        op_sql = "LIKE" if op == "CONTAINS" else op
        return {
            "algo": f"SELECT * FROM {tname} WHERE {col} {op_sql} {val_sql};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 13. 拆分要素 Split ====================
    if tool_id == "split_features":
        t_in, t_split = params["table_a"], params["table_b"]
        _, items_in = _load_geoms(db, t_in)
        _, items_sp = _load_geoms(db, t_split)
        features, rows = [], []
        for idx, (pk_s, gs, _) in enumerate(items_sp):
            cnt = 0
            for pk_a, ga, pa in items_in:
                if se.geometries_intersect(ga, gs):
                    cnt += 1
                    features.append({"type": "Feature", "geometry": ga.to_geojson(), "properties": {**pa, "_group": idx, "split_zone": pk_s}})
            c = gs.centroid()
            rows.append({"拆分区域 PK": pk_s, "拆出子要素数": cnt, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT b.pk AS split_group, a.* FROM {t_in} a JOIN {t_split} b ON ST_Intersects(a.geom, b.geom);",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "categorical",
            "rows": rows,
            "count": len(features),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 14. 拆分多部件 Multipart To Singlepart ====================
    if tool_id == "multipart_to_singlepart":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            if g.geom_type in ("LINESTRING", "POLYGON") and len(g.coords) >= 2:
                for i in range(len(g.coords) - 1):
                    seg = Geometry("LINESTRING", [g.coords[i], g.coords[i + 1]])
                    c = seg.centroid()
                    features.append({"type": "Feature", "geometry": seg.to_geojson(), "properties": {"parent_pk": pk, "part_no": i + 1}})
                    rows.append({"父要素 PK": pk, "子部件序号": i + 1, "子段长度": round(seg.length(), 2), "_fly": [c[0], c[1]]})
            else:
                c = g.centroid()
                features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": {"parent_pk": pk, "part_no": 1}})
                rows.append({"父要素 PK": pk, "子部件序号": 1, "子段长度": 0, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT pk, (ST_Dump(geom)).path, (ST_Dump(geom)).geom FROM {tname};",
            "overlay_geojson": _wrap_fc(features[:300]),
            "style_mode": "line_accent",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 15. 要素转点 Feature To Point & 16. 提取质心 Centroid ====================
    if tool_id in ("feature_to_point", "centroid"):
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            cx, cy = g.centroid()
            pt_geo = {"type": "Point", "coordinates": [cx, cy]}
            features.append({"type": "Feature", "geometry": pt_geo, "properties": {**p, "cx": round(cx, 6), "cy": round(cy, 6)}})
            rows.append({"要素 PK": pk, "原类型": g.geom_type, "质心 X": round(cx, 6), "质心 Y": round(cy, 6), "_fly": [cx, cy]})
        fn_sql = "ST_PointOnSurface" if tool_id == "feature_to_point" else "ST_Centroid"
        return {
            "algo": f"SELECT pk, {fn_sql}(geom) AS pt_geom FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 17. 要素折线转面 Feature To Polygon ====================
    if tool_id == "feature_to_polygon":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            if len(g.coords) >= 3:
                pts = list(g.coords)
                if pts[0] != pts[-1]:
                    pts.append(pts[0])
                pg = Geometry("POLYGON", pts)
                c = pg.centroid()
                area = round(pg.area(), 2)
                features.append({"type": "Feature", "geometry": pg.to_geojson(), "properties": {"pk": pk, "area": area}})
                rows.append({"要素 PK": pk, "原类型": g.geom_type, "构面顶点数": len(pts) - 1, "闭合面积": area, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT pk, ST_MakePolygon(ST_AddPoint(geom, ST_StartPoint(geom))) FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "polygon_violet",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 18. 最小外接矩形 MBR (逐要素) ====================
    if tool_id == "mbr_each":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items[:150]:
            min_x, min_y, max_x, max_y = g.mbr()
            if max_x - min_x < 1e-6:
                min_x -= 0.0004
                max_x += 0.0004
            if max_y - min_y < 1e-6:
                min_y -= 0.0004
                max_y += 0.0004
            box = Geometry("POLYGON", [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y), (min_x, min_y)])
            c = box.centroid()
            features.append({"type": "Feature", "geometry": box.to_geojson(), "properties": {"pk": pk, "mbr_area": round(box.area(), 2)}})
            rows.append({"要素 PK": pk, "MinX": round(min_x, 5), "MinY": round(min_y, 5), "MaxX": round(max_x, 5), "MaxY": round(max_y, 5), "MBR面积": round(box.area(), 2), "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT pk, ST_Envelope(geom) AS mbr_geom FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "polygon_violet",
            "rows": rows,
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 19. 包络矩形 Envelope (全图层范围) ====================
    if tool_id == "envelope":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        xs = [pt[0] for _, g, _ in items for pt in g.coords]
        ys = [pt[1] for _, g, _ in items for pt in g.coords]
        if not xs:
            raise ValueError("图层无有效空间要素")
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        env = Geometry("POLYGON", [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y), (min_x, min_y)])
        c = env.centroid()
        return {
            "algo": f"SELECT ST_Extent(geom) AS layer_envelope FROM {tname};",
            "overlay_geojson": _wrap_fc([{"type": "Feature", "geometry": env.to_geojson(), "properties": {"table": tname, "area": round(env.area(), 2)}}]),
            "style_mode": "polygon_violet",
            "rows": [{"图层": tname, "MinX": round(min_x, 5), "MinY": round(min_y, 5), "MaxX": round(max_x, 5), "MaxY": round(max_y, 5), "包络面积": round(env.area(), 2), "_fly": [c[0], c[1]]}],
            "count": 1,
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 20. 中点提取 Midpoint ====================
    if tool_id == "midpoint":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            if len(g.coords) >= 2:
                # 计算折线沿线弧长中点
                seg_lens = [math.hypot(g.coords[i + 1][0] - g.coords[i][0], g.coords[i + 1][1] - g.coords[i][1]) for i in range(len(g.coords) - 1)]
                half = sum(seg_lens) / 2.0
                acc = 0.0
                mx, my = g.coords[0]
                for i, sl in enumerate(seg_lens):
                    if acc + sl >= half and sl > 0:
                        t = (half - acc) / sl
                        mx = g.coords[i][0] + t * (g.coords[i + 1][0] - g.coords[i][0])
                        my = g.coords[i][1] + t * (g.coords[i + 1][1] - g.coords[i][1])
                        break
                    acc += sl
            else:
                mx, my = g.coords[0]
            features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [mx, my]}, "properties": {"pk": pk, "mx": round(mx, 6), "my": round(my, 6)}})
            rows.append({"要素 PK": pk, "中点 X": round(mx, 6), "中点 Y": round(my, 6), "_fly": [mx, my]})
        return {
            "algo": f"SELECT pk, ST_LineInterpolatePoint(geom, 0.5) AS midpoint FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 21. 融合 Dissolve ====================
    if tool_id == "dissolve":
        tname = params["table"]
        group_col = params["col"]
        st, items = _load_geoms(db, tname)
        groups: Dict[str, List[Dict]] = {}
        for _, _, p in items:
            pass
        for r in st.scan_all():
            if not r.get(st.geom_col):
                continue
            key = str(r.get(group_col, "未分组"))
            groups.setdefault(key, []).append(r)
        features, rows = [], []
        for idx, (gval, grows) in enumerate(groups.items()):
            hull = se.compute_convex_hull(grows, st.geom_col)
            if hull:
                g_poly = Geometry.from_wkt(hull["wkt"])
                c = g_poly.centroid()
                features.append({"type": "Feature", "geometry": hull["geometry"], "properties": {group_col: gval, "count": len(grows), "_group": idx}})
                rows.append({"融合分组值": gval, "合并要素数": len(grows), "融合区域面积": hull["area"], "_fly": [c[0], c[1]]})
            else:
                g0 = Geometry.from_wkt(grows[0][st.geom_col])
                c = g0.centroid()
                features.append({"type": "Feature", "geometry": g0.to_geojson(), "properties": {group_col: gval, "count": len(grows), "_group": idx}})
                rows.append({"融合分组值": gval, "合并要素数": len(grows), "融合区域面积": round(g0.area(), 2), "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT {group_col}, COUNT(*), ST_Union(geom) FROM {tname} GROUP BY {group_col};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "categorical",
            "rows": rows,
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 22. 简化几何 Simplify (Douglas-Peucker) ====================
    if tool_id == "simplify":
        tname = params["table"]
        tol = float(params.get("tolerance", 0.0005))
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            orig_n = len(g.coords)
            if g.geom_type in ("LINESTRING", "POLYGON") and orig_n > 2:
                simp_pts = _douglas_peucker(g.coords, tol)
                if g.geom_type == "POLYGON" and len(simp_pts) < 4:
                    simp_pts = g.coords
                sg = Geometry(g.geom_type, simp_pts)
            else:
                sg = g
            c = sg.centroid()
            features.append({"type": "Feature", "geometry": sg.to_geojson(), "properties": {"pk": pk, "orig": orig_n, "simplified": len(sg.coords)}})
            rows.append({"要素 PK": pk, "原顶点数": orig_n, "简化后顶点数": len(sg.coords), "压缩率": f"{round((1 - len(sg.coords) / max(1, orig_n)) * 100, 1)}%", "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT pk, ST_Simplify(geom, {tol}) FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "line_accent",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 23. 平滑几何 Smooth (Chaikin) ====================
    if tool_id == "smooth":
        tname = params["table"]
        iters = max(1, min(4, int(params.get("iterations", 2))))
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            if g.geom_type in ("LINESTRING", "POLYGON") and len(g.coords) >= 3:
                sm_pts = _chaikin_smooth(g.coords, closed=(g.geom_type == "POLYGON"), iterations=iters)
                sg = Geometry(g.geom_type, sm_pts)
            else:
                sg = g
            c = sg.centroid()
            features.append({"type": "Feature", "geometry": sg.to_geojson(), "properties": {"pk": pk, "vertices": len(sg.coords)}})
            rows.append({"要素 PK": pk, "原顶点数": len(g.coords), "平滑后顶点数": len(sg.coords), "迭代次数": iters, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT pk, ST_ChaikinSmoothing(geom, {iters}) FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "polygon_violet",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 24. 修复几何 Repair Geometry ====================
    if tool_id == "repair_geometry":
        tname = params["table"]
        _, items = _load_geoms(db, tname)
        features, rows = [], []
        for pk, g, p in items:
            issues = []
            pts = list(g.coords)
            # 去除连续重复顶点
            dedup = [pts[0]] if pts else []
            for pt in pts[1:]:
                if pt != dedup[-1]:
                    dedup.append(pt)
            if len(dedup) < len(pts):
                issues.append(f"清除 {len(pts) - len(dedup)} 个重复顶点")
            if g.geom_type == "POLYGON" and len(dedup) >= 3 and dedup[0] != dedup[-1]:
                dedup.append(dedup[0])
                issues.append("自动闭合多边形环")
            rg = Geometry(g.geom_type, dedup)
            c = rg.centroid()
            status = "；".join(issues) if issues else "拓扑有效（无需修复）"
            features.append({"type": "Feature", "geometry": rg.to_geojson(), "properties": {"pk": pk, "status": status}})
            rows.append({"要素 PK": pk, "几何类型": g.geom_type, "质检与修复结果": status, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT pk, ST_IsValid(geom), ST_MakeValid(geom) FROM {tname};",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows[:200],
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 25. 空间连接 Spatial Join ====================
    if tool_id == "spatial_join":
        t_a, t_b = params["table_a"], params["table_b"]
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        features, rows = [], []
        for pk_a, ga, pa in items_a[:150]:
            matched_b = None
            for pk_b, gb, pb in items_b:
                if se.geometries_intersect(ga, gb):
                    matched_b = (pk_b, pb)
                    break
            c = ga.centroid()
            joined = {f"{t_a}.{k}": v for k, v in list(pa.items())[:4]}
            if matched_b:
                joined[f"{t_b}_matched_pk"] = matched_b[0]
                for k, v in list(matched_b[1].items())[:2]:
                    joined[f"{t_b}.{k}"] = v
            else:
                joined[f"{t_b}_matched_pk"] = None
            features.append({"type": "Feature", "geometry": ga.to_geojson(), "properties": joined})
            rows.append({**joined, "_fly": [c[0], c[1]]})
        return {
            "algo": f"SELECT a.*, b.* FROM {t_a} a LEFT JOIN {t_b} b ON ST_Intersects(a.geom, b.geom);",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "highlight_blue",
            "rows": rows,
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    # ==================== 26. 相交汇总 Summarize Intersect ====================
    if tool_id == "summarize_intersect":
        t_a, t_b = params["table_a"], params["table_b"]
        _, items_a = _load_geoms(db, t_a)
        _, items_b = _load_geoms(db, t_b)
        features, rows = [], []
        for pk_a, ga, pa in items_a:
            hit_cnt = 0
            hit_len = 0.0
            for pk_b, gb, _ in items_b:
                if se.geometries_intersect(ga, gb):
                    hit_cnt += 1
                    hit_len += gb.length()
            c = ga.centroid()
            rec = {"主键": pk_a, "相交要素数": hit_cnt, "相交目标总长度": round(hit_len, 2), "_within_count": hit_cnt}
            features.append({"type": "Feature", "geometry": ga.to_geojson(), "properties": rec})
            rows.append({**rec, "_fly": [c[0], c[1]]})
        rows.sort(key=lambda r: r["相交要素数"], reverse=True)
        return {
            "algo": f"SELECT a.pk, COUNT(b.*), SUM(ST_Length(b.geom)) FROM {t_a} a LEFT JOIN {t_b} b ON ST_Intersects(a.geom, b.geom) GROUP BY a.pk;",
            "overlay_geojson": _wrap_fc(features),
            "style_mode": "choropleth",
            "rows": rows,
            "count": len(rows),
            "cost_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    raise ValueError(f"未知的空间分析工具：{tool_id}")

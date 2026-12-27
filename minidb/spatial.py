"""
spatial.py —— 空间数据与 ArcGIS 风格 GIS 空间分析引擎
（对应加分项第 10、11 条：仿 Oracle Spatial + ArcGIS 空间分析算法与可视化）

支持标准 WKT（Well-Known Text）空间格式存储与解析：
- 点   ：POINT(x y)
- 线   ：LINESTRING(x1 y1, x2 y2, ...)
- 面   ：POLYGON((x1 y1, x2 y2, ...))

内置 ArcGIS 核心空间分析算法（纯 Python 实现，零外部 GIS 依赖）：
1. 几何量算（Geometry Metrics）：面积（鞋带公式/球面近似）、长度/周长、质心、MBR
2. 矩形窗口查询（Bounding Box / MBR Filter）
3. 缓冲区生成与分析（Buffer Generation & Within Distance）
4. 点面包含判断（Point-in-Polygon 射线法）
5. 空间叠加相交（Intersect：跨立实验线线相交 + 线面/面面相交）
6. K-最近邻分析（Near / KNN）
7. 最小外接凸包（Minimum Bounding Geometry - Convex Hull，Andrew 单调链 O(n log n)）
8. 空间 K-Means 聚类（Spatial Clustering + 簇质心与簇凸包）
9. 区域内汇总统计（Summarize Within：面图层统计内部点/线数量）
10. 网络最短路径分析（Network Analyst - Dijkstra 最短路径）
11. GeoJSON 导出器（直接驱动 WebGIS 交互式地图渲染）
"""

import heapq
import math
from typing import Any, Dict, List, Optional, Tuple


class Geometry:
    """仿 Oracle Spatial SDO_GEOMETRY 的几何对象"""

    def __init__(self, geom_type: str, coords: List[Tuple[float, float]]):
        self.geom_type = geom_type.upper()
        self.coords = coords

    @classmethod
    def from_wkt(cls, wkt: str) -> "Geometry":
        text = wkt.strip()
        upper = text.upper()
        if upper.startswith("POINT"):
            inner = text[text.find("(") + 1 : text.rfind(")")].strip()
            x, y = map(float, inner.split())
            return cls("POINT", [(x, y)])
        if upper.startswith("LINESTRING"):
            inner = text[text.find("(") + 1 : text.rfind(")")].strip()
            pts = [tuple(map(float, p.strip().split())) for p in inner.split(",")]
            return cls("LINESTRING", pts)
        if upper.startswith("POLYGON"):
            inner = text[text.find("((") + 2 : text.rfind("))")].strip()
            pts = [tuple(map(float, p.strip().split())) for p in inner.split(",")]
            return cls("POLYGON", pts)
        raise ValueError(f"暂不支持的 WKT 格式：{wkt}")

    def to_wkt(self) -> str:
        if self.geom_type == "POINT":
            x, y = self.coords[0]
            return f"POINT({x:.6f} {y:.6f})"
        if self.geom_type == "LINESTRING":
            body = ", ".join(f"{x:.6f} {y:.6f}" for x, y in self.coords)
            return f"LINESTRING({body})"
        if self.geom_type == "POLYGON":
            pts = list(self.coords)
            if pts and pts[0] != pts[-1]:
                pts.append(pts[0])
            body = ", ".join(f"{x:.6f} {y:.6f}" for x, y in pts)
            return f"POLYGON(({body}))"
        raise ValueError(f"不支持的几何类型：{self.geom_type}")

    def to_geojson(self) -> Dict[str, Any]:
        """转换为标准 GeoJSON geometry 对象"""
        if self.geom_type == "POINT":
            x, y = self.coords[0]
            return {"type": "Point", "coordinates": [x, y]}
        if self.geom_type == "LINESTRING":
            return {"type": "LineString", "coordinates": [[x, y] for x, y in self.coords]}
        if self.geom_type == "POLYGON":
            pts = [[x, y] for x, y in self.coords]
            if pts and pts[0] != pts[-1]:
                pts.append(pts[0])
            return {"type": "Polygon", "coordinates": [pts]}
        raise ValueError(f"不支持的几何类型：{self.geom_type}")

    def mbr(self) -> Tuple[float, float, float, float]:
        """计算最小外接矩形 (min_x, min_y, max_x, max_y)"""
        xs = [p[0] for p in self.coords]
        ys = [p[1] for p in self.coords]
        return min(xs), min(ys), max(xs), max(ys)

    def centroid(self) -> Tuple[float, float]:
        """计算几何中心点"""
        pts = self.coords
        if self.geom_type == "POLYGON" and len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return sum(xs) / len(xs), sum(ys) / len(ys)

    def is_geographic(self) -> bool:
        """启发式判断是否为经纬度坐标（区分中国经纬度 100.5~145, 15~55 与 0~100 平面坐标）"""
        cx, cy = self.centroid()
        return 100.5 <= cx <= 145.0 and 15.0 <= cy <= 55.0

    def length(self) -> float:
        """计算折线长度或多边形周长（平面坐标返回单位长度，经纬度返回米）"""
        if len(self.coords) < 2:
            return 0.0
        geo = self.is_geographic()
        total = 0.0
        for i in range(len(self.coords) - 1):
            p1, p2 = self.coords[i], self.coords[i + 1]
            if geo:
                total += SpatialEngine.haversine_m(p1, p2)
            else:
                total += math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        return total

    def area(self) -> float:
        """鞋带公式计算多边形面积（平面返回平方单位，经纬度返回平方米近似值）"""
        if self.geom_type != "POLYGON" or len(self.coords) < 3:
            return 0.0
        pts = list(self.coords)
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        geo = self.is_geographic()
        if geo:
            # 局部等距投影近似（以质心纬度做米制换算）
            cx, cy = self.centroid()
            m_per_deg_lat = 111320.0
            m_per_deg_lon = 111320.0 * math.cos(math.radians(cy))
            pts = [((x - cx) * m_per_deg_lon, (y - cy) * m_per_deg_lat) for x, y in pts]
        s = 0.0
        for i in range(len(pts) - 1):
            s += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
        return abs(s) * 0.5


class SpatialEngine:
    """空间查询、ArcGIS 风格空间分析与 GIS 可视化引擎"""

    @staticmethod
    def haversine_m(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        """球面 Haversine 距离（米）"""
        lon1, lat1 = map(math.radians, p1)
        lon2, lat2 = map(math.radians, p2)
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return 6371000.0 * 2 * math.asin(min(1.0, math.sqrt(a)))

    @staticmethod
    def _mbr_intersects(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> bool:
        return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])

    @staticmethod
    def point_in_polygon(pt: Tuple[float, float], poly_coords: List[Tuple[float, float]]) -> bool:
        """射线法判断点是否在多边形内部"""
        x, y = pt
        pts = list(poly_coords)
        if pts and pts[0] != pts[-1]:
            pts.append(pts[0])
        inside = False
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            if (y1 > y) != (y2 > y):
                x_intersect = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
                if x < x_intersect:
                    inside = not inside
        return inside

    @staticmethod
    def _cross(o: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    @classmethod
    def segments_intersect(
        cls,
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        p3: Tuple[float, float],
        p4: Tuple[float, float],
    ) -> bool:
        """跨立实验判断两条线段是否相交"""
        if max(p1[0], p2[0]) < min(p3[0], p4[0]) or max(p3[0], p4[0]) < min(p1[0], p2[0]):
            return False
        if max(p1[1], p2[1]) < min(p3[1], p4[1]) or max(p3[1], p4[1]) < min(p1[1], p2[1]):
            return False
        d1 = cls._cross(p3, p4, p1)
        d2 = cls._cross(p3, p4, p2)
        d3 = cls._cross(p1, p2, p3)
        d4 = cls._cross(p1, p2, p4)
        return (d1 * d2 <= 0) and (d3 * d4 <= 0)

    @classmethod
    def geometries_intersect(cls, g1: Geometry, g2: Geometry) -> bool:
        """通用两阶段空间相交判断（MBR 粗过滤 + 精确几何拓扑判断）"""
        if not cls._mbr_intersects(g1.mbr(), g2.mbr()):
            return False
        t1, t2 = g1.geom_type, g2.geom_type

        if t1 == "POINT" and t2 == "POLYGON":
            return cls.point_in_polygon(g1.coords[0], g2.coords)
        if t1 == "POLYGON" and t2 == "POINT":
            return cls.point_in_polygon(g2.coords[0], g1.coords)
        if t1 == "POINT" and t2 == "POINT":
            return math.hypot(g1.coords[0][0] - g2.coords[0][0], g1.coords[0][1] - g2.coords[0][1]) < 1e-6

        # 线/面边界线段相交检查
        segs1 = [(g1.coords[i], g1.coords[i + 1]) for i in range(len(g1.coords) - 1)]
        segs2 = [(g2.coords[i], g2.coords[i + 1]) for i in range(len(g2.coords) - 1)]
        for a, b in segs1:
            for c, d in segs2:
                if cls.segments_intersect(a, b, c, d):
                    return True

        # 包含关系兜底（线完全在面内，或面完全在面内）
        if t2 == "POLYGON" and any(cls.point_in_polygon(p, g2.coords) for p in g1.coords):
            return True
        if t1 == "POLYGON" and any(cls.point_in_polygon(p, g1.coords) for p in g2.coords):
            return True
        return False

    @staticmethod
    def generate_buffer_polygon(
        center_x: float, center_y: float, radius: float, segments: int = 48, is_meters: bool = False
    ) -> Geometry:
        """
        生成围绕中心点的缓冲区多边形：
        - 若 is_meters=True 且位于经纬度范围，按当前纬度将米制半径精确换算为经纬度椭圆（真实测地线圆）
        - 否则按平面坐标单位生成圆
        """
        pts = []
        if is_meters and (100.5 <= center_x <= 145.0 and 15.0 <= center_y <= 55.0):
            d_lat = radius / 111320.0
            d_lon = radius / (111320.0 * max(0.1, math.cos(math.radians(center_y))))
        else:
            d_lon = radius
            d_lat = radius
        for i in range(segments + 1):
            angle = 2.0 * math.pi * i / segments
            pts.append((center_x + d_lon * math.cos(angle), center_y + d_lat * math.sin(angle)))
        return Geometry("POLYGON", pts)

    def query_within_distance_auto(
        self,
        rows: List[Dict],
        geom_col: str,
        center_x: float,
        center_y: float,
        radius: float,
        is_meters: bool = False,
    ) -> List[Dict]:
        """支持米制球面距离（Haversine）或平面欧氏距离的缓冲区查询"""
        use_geo = is_meters and (100.5 <= center_x <= 145.0 and 15.0 <= center_y <= 55.0)
        matched = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            if use_geo:
                dist = self.haversine_m((center_x, center_y), (cx, cy))
            else:
                dist = math.hypot(cx - center_x, cy - center_y)
            if dist <= radius:
                item = dict(r)
                item["_distance"] = round(dist, 1 if use_geo else 3)
                item["_unit"] = "米" if use_geo else "平面单位"
                matched.append(item)
        matched.sort(key=lambda x: x["_distance"])
        return matched

    def compute_density_grid(
        self,
        rows: List[Dict],
        geom_col: str,
        grid_size: int = 8,
    ) -> Dict[str, Any]:
        """
        ArcGIS Kernel Density / Spatial Grid Heatmap（空间核密度热力网格分析）：
        将图层范围划分为 grid_size x grid_size 空间网格，采用高斯核平滑统计每个像元的空间密度值
        """
        pts = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            pts.append(g.centroid())
        if not pts:
            return {"cells": [], "max_density": 0, "grid_size": grid_size}

        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(max_x - min_x, 1e-4)
        span_y = max(max_y - min_y, 1e-4)
        # 边缘外扩 8% 避免边界点被裁掉
        min_x -= span_x * 0.08
        max_x += span_x * 0.08
        min_y -= span_y * 0.08
        max_y += span_y * 0.08
        dx = (max_x - min_x) / grid_size
        dy = (max_y - min_y) / grid_size
        bw = math.hypot(dx, dy) * 1.15

        cells = []
        max_score = 0.0
        for r_i in range(grid_size):
            for c_i in range(grid_size):
                x0 = min_x + c_i * dx
                y0 = min_y + r_i * dy
                x1, y1 = x0 + dx, y0 + dy
                cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                exact_cnt = sum(1 for px, py in pts if x0 <= px <= x1 and y0 <= py <= y1)
                # 高斯核平滑密度得分
                score = 0.0
                for px, py in pts:
                    d = math.hypot(px - cx, py - cy)
                    if d <= bw * 2.5:
                        score += math.exp(-0.5 * (d / bw) ** 2)
                if score > 0.15 or exact_cnt > 0:
                    max_score = max(max_score, score)
                    poly = Geometry("POLYGON", [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
                    cells.append(
                        {
                            "grid_id": f"R{r_i + 1}C{c_i + 1}",
                            "count": exact_cnt,
                            "density_score": round(score, 2),
                            "center": [round(cx, 5), round(cy, 5)],
                            "geometry": poly.to_geojson(),
                        }
                    )

        cells.sort(key=lambda c: c["density_score"], reverse=True)
        for c in cells:
            c["intensity"] = round(c["density_score"] / max(max_score, 1e-6), 3)
        return {"cells": cells, "max_density": round(max_score, 2), "grid_size": grid_size}

    # ===================== 基础空间查询 =====================
    def query_bbox(
        self,
        rows: List[Dict],
        geom_col: str,
        min_x: float,
        min_y: float,
        max_x: float,
        max_y: float,
    ) -> List[Dict]:
        """矩形窗口范围查询（类似地图拉框搜索）"""
        box = (min_x, min_y, max_x, max_y)
        matched = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            if self._mbr_intersects(g.mbr(), box):
                matched.append(r)
        return matched

    def query_within_distance(
        self,
        rows: List[Dict],
        geom_col: str,
        center_x: float,
        center_y: float,
        radius: float,
    ) -> List[Dict]:
        """距离缓冲区查询（查距离某点 radius 以内的所有空间对象）"""
        matched = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            dist = math.hypot(cx - center_x, cy - center_y)
            if dist <= radius:
                item = dict(r)
                item["_distance"] = round(dist, 5)
                if g.is_geographic():
                    item["_distance_m"] = round(self.haversine_m((center_x, center_y), (cx, cy)), 1)
                matched.append(item)
        matched.sort(key=lambda x: x["_distance"])
        return matched

    def query_points_in_polygon(
        self,
        rows: List[Dict],
        geom_col: str,
        polygon_wkt: str,
    ) -> List[Dict]:
        """查询落在指定多边形区域内的所有要素"""
        poly = Geometry.from_wkt(polygon_wkt)
        matched = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            if self.point_in_polygon(g.centroid(), poly.coords):
                matched.append(r)
        return matched

    # ===================== ArcGIS 高阶空间分析算法 =====================
    def query_nearest_k(
        self,
        rows: List[Dict],
        geom_col: str,
        center_x: float,
        center_y: float,
        k: int = 5,
    ) -> List[Dict]:
        """ArcGIS Near / KNN：查找距离指定坐标最近的 K 个空间要素"""
        scored = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            dist = math.hypot(cx - center_x, cy - center_y)
            item = dict(r)
            item["_distance"] = round(dist, 5)
            item["_centroid"] = [cx, cy]
            if g.is_geographic():
                item["_distance_m"] = round(self.haversine_m((center_x, center_y), (cx, cy)), 1)
            scored.append(item)
        scored.sort(key=lambda x: x["_distance"])
        return scored[: max(1, k)]

    def compute_convex_hull(self, rows: List[Dict], geom_col: str) -> Optional[Dict[str, Any]]:
        """
        ArcGIS Minimum Bounding Geometry (Convex Hull)：
        采用 Andrew 单调链算法 O(n log n) 计算图层所有要素的最小外接凸包
        """
        pts: List[Tuple[float, float]] = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            pts.extend(g.coords)
        unique_pts = sorted(set(pts))
        if len(unique_pts) < 3:
            return None

        lower: List[Tuple[float, float]] = []
        for p in unique_pts:
            while len(lower) >= 2 and self._cross(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)

        upper: List[Tuple[float, float]] = []
        for p in reversed(unique_pts):
            while len(upper) >= 2 and self._cross(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)

        hull_pts = lower[:-1] + upper[:-1]
        hull_pts.append(hull_pts[0])
        hull_geom = Geometry("POLYGON", hull_pts)
        is_geo = hull_geom.is_geographic()
        return {
            "geometry": hull_geom.to_geojson(),
            "wkt": hull_geom.to_wkt(),
            "vertex_count": len(hull_pts) - 1,
            "input_points": len(unique_pts),
            "area": round(hull_geom.area(), 2),
            "perimeter": round(hull_geom.length(), 2),
            "unit": "米 / 平方米" if is_geo else "平面单位",
        }

    def spatial_kmeans_cluster(
        self,
        rows: List[Dict],
        geom_col: str,
        k: int = 3,
        max_iter: int = 30,
    ) -> Dict[str, Any]:
        """
        ArcGIS Spatial Clustering（空间 K-Means 聚类）：
        自动将空间要素按位置划分为 K 个簇，输出簇标签、质心及每簇凸包
        """
        items = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            items.append((r, g, (cx, cy)))

        if not items:
            return {"clusters": [], "features": []}

        k = max(1, min(k, len(items)))
        # 确定性 K-Means++ 风格初始化（保证每次演示结果稳定美观）
        sorted_items = sorted(items, key=lambda it: (it[2][0], it[2][1]))
        step = max(1, len(sorted_items) // k)
        centers = [sorted_items[min(i * step, len(sorted_items) - 1)][2] for i in range(k)]

        labels = [0] * len(items)
        for _ in range(max_iter):
            changed = False
            for idx, (_, _, pt) in enumerate(items):
                best_c = min(range(k), key=lambda c: math.hypot(pt[0] - centers[c][0], pt[1] - centers[c][1]))
                if labels[idx] != best_c:
                    labels[idx] = best_c
                    changed = True
            for c in range(k):
                members = [items[i][2] for i in range(len(items)) if labels[i] == c]
                if members:
                    centers[c] = (
                        sum(p[0] for p in members) / len(members),
                        sum(p[1] for p in members) / len(members),
                    )
            if not changed:
                break

        clustered_rows = []
        cluster_summaries = []
        for idx, (r, g, pt) in enumerate(items):
            rec = dict(r)
            rec["_cluster"] = labels[idx]
            rec["_geojson"] = g.to_geojson()
            clustered_rows.append(rec)

        for c in range(k):
            c_rows = [items[i][0] for i in range(len(items)) if labels[i] == c]
            hull = self.compute_convex_hull(c_rows, geom_col) if len(c_rows) >= 3 else None
            cluster_summaries.append(
                {
                    "cluster_id": c,
                    "count": len(c_rows),
                    "centroid": [round(centers[c][0], 6), round(centers[c][1], 6)],
                    "hull": hull["geometry"] if hull else None,
                }
            )

        return {"clusters": cluster_summaries, "features": clustered_rows}

    def summarize_within(
        self,
        poly_rows: List[Dict],
        poly_geom_col: str,
        poly_pk: str,
        target_rows: List[Dict],
        target_geom_col: str,
    ) -> List[Dict]:
        """ArcGIS Summarize Within（区域内汇总）：统计每个面要素内部包含或相交的目标要素数"""
        results = []
        for pr in poly_rows:
            pwkt = pr.get(poly_geom_col)
            if not pwkt:
                continue
            pg = Geometry.from_wkt(pwkt)
            if pg.geom_type != "POLYGON":
                continue
            hit_count = 0
            for tr in target_rows:
                twkt = tr.get(target_geom_col)
                if not twkt:
                    continue
                tg = Geometry.from_wkt(twkt)
                if self.geometries_intersect(pg, tg):
                    hit_count += 1
            row = {k: v for k, v in pr.items() if k != poly_geom_col}
            row["_within_count"] = hit_count
            row["_area"] = round(pg.area(), 2)
            row["_geojson"] = pg.to_geojson()
            results.append(row)
        results.sort(key=lambda x: x["_within_count"], reverse=True)
        return results

    def spatial_intersect_layers(
        self,
        rows_a: List[Dict],
        geom_col_a: str,
        pk_a: str,
        rows_b: List[Dict],
        geom_col_b: str,
        pk_b: str,
    ) -> List[Dict]:
        """ArcGIS Intersect（空间叠加相交）：找出图层 A 与图层 B 所有相交的要素对"""
        pairs = []
        for ra in rows_a:
            wa = ra.get(geom_col_a)
            if not wa:
                continue
            ga = Geometry.from_wkt(wa)
            for rb in rows_b:
                wb = rb.get(geom_col_b)
                if not wb:
                    continue
                gb = Geometry.from_wkt(wb)
                if self.geometries_intersect(ga, gb):
                    pairs.append(
                        {
                            "layer_a_pk": ra.get(pk_a),
                            "layer_b_pk": rb.get(pk_b),
                            "geom_type_a": ga.geom_type,
                            "geom_type_b": gb.geom_type,
                            "geojson_a": ga.to_geojson(),
                            "geojson_b": gb.to_geojson(),
                            "props_a": {k: v for k, v in ra.items() if k != geom_col_a},
                            "props_b": {k: v for k, v in rb.items() if k != geom_col_b},
                        }
                    )
        return pairs

    def shortest_path_dijkstra(
        self,
        rows: List[Dict],
        geom_col: str,
        pk_col: str,
        start_pk: Any,
        end_pk: Any,
        k_neighbors: int = 3,
    ) -> Optional[Dict[str, Any]]:
        """
        ArcGIS Network Analyst（Dijkstra 最短路径分析）：
        基于空间要素构建局部邻近路网图，计算起点到终点的最短路径折线与总距离
        """
        nodes: Dict[str, Tuple[float, float]] = {}
        node_records: Dict[str, Dict] = {}
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            key = str(r.get(pk_col))
            g = Geometry.from_wkt(wkt)
            nodes[key] = g.centroid()
            node_records[key] = r

        s_key, e_key = str(start_pk), str(end_pk)
        if s_key not in nodes or e_key not in nodes:
            return None

        is_geo = Geometry("POINT", [nodes[s_key]]).is_geographic()

        def dist_fn(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
            return self.haversine_m(p1, p2) if is_geo else math.hypot(p2[0] - p1[0], p2[1] - p1[1])

        # 构建对称 k-NN 空间连接图
        adj: Dict[str, List[Tuple[str, float]]] = {nid: [] for nid in nodes}
        keys = list(nodes.keys())
        for u in keys:
            dists = [(dist_fn(nodes[u], nodes[v]), v) for v in keys if v != u]
            dists.sort(key=lambda x: x[0])
            for d, v in dists[: min(k_neighbors, len(dists))]:
                adj[u].append((v, d))
                adj[v].append((u, d))

        # 若空间节点分簇导致图不连通，使用最近桥接边连通各分量（确保跨区域可达）
        def get_components() -> List[List[str]]:
            visited = set()
            comps = []
            for nid in keys:
                if nid in visited:
                    continue
                comp = []
                stack = [nid]
                visited.add(nid)
                while stack:
                    cur_n = stack.pop()
                    comp.append(cur_n)
                    for nb, _ in adj[cur_n]:
                        if nb not in visited:
                            visited.add(nb)
                            stack.append(nb)
                comps.append(comp)
            return comps

        comps = get_components()
        while len(comps) > 1:
            base = comps[0]
            best_pair = None
            best_w = float("inf")
            for other in comps[1:]:
                for u in base:
                    for v in other:
                        w = dist_fn(nodes[u], nodes[v])
                        if w < best_w:
                            best_w = w
                            best_pair = (u, v)
            if not best_pair:
                break
            adj[best_pair[0]].append((best_pair[1], best_w))
            adj[best_pair[1]].append((best_pair[0], best_w))
            comps = get_components()

        # Dijkstra 最短路径
        pq: List[Tuple[float, str]] = [(0.0, s_key)]
        best_dist: Dict[str, float] = {s_key: 0.0}
        prev: Dict[str, Optional[str]] = {s_key: None}
        while pq:
            cur_d, u = heapq.heappop(pq)
            if u == e_key:
                break
            if cur_d > best_dist.get(u, float("inf")):
                continue
            for v, w in adj[u]:
                nd = cur_d + w
                if nd < best_dist.get(v, float("inf")):
                    best_dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))

        if e_key not in best_dist:
            return None

        path_ids: List[str] = []
        cur: Optional[str] = e_key
        while cur is not None:
            path_ids.append(cur)
            cur = prev.get(cur)
        path_ids.reverse()

        path_coords = [nodes[nid] for nid in path_ids]
        path_geom = Geometry("LINESTRING", path_coords)
        return {
            "path_ids": path_ids,
            "hop_count": len(path_ids) - 1,
            "total_distance": round(best_dist[e_key], 2),
            "unit": "米" if is_geo else "平面单位",
            "geometry": path_geom.to_geojson(),
            "nodes": [{"pk": nid, "coord": list(nodes[nid])} for nid in path_ids],
        }

    def compute_layer_metrics(self, rows: List[Dict], geom_col: str, pk_col: str) -> List[Dict]:
        """ArcGIS Calculate Geometry Attributes：批量计算图层所有要素的面积、长度/周长、质心与 MBR"""
        out = []
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            mbr = g.mbr()
            is_geo = g.is_geographic()
            out.append(
                {
                    "pk": r.get(pk_col),
                    "geom_type": g.geom_type,
                    "length_or_perimeter": round(g.length(), 2),
                    "area": round(g.area(), 2),
                    "centroid": f"({cx:.4f}, {cy:.4f})",
                    "mbr": f"[{mbr[0]:.4f}, {mbr[1]:.4f}, {mbr[2]:.4f}, {mbr[3]:.4f}]",
                    "unit": "米 / 平方米" if is_geo else "平面单位",
                }
            )
        return out

    def visualize(
        self,
        rows: List[Dict],
        geom_col: str,
        label_col: Optional[str] = None,
        title: str = "MiniDB Spatial Visualization",
        save_path: Optional[str] = None,
    ) -> bool:
        """
        将空间记录可视化输出为图片（保留兼容旧版静态 PNG 导出）
        """
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            print("⚠️ 未安装 matplotlib，跳过绘图")
            return False

        plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

        fig, ax = plt.subplots(figsize=(7, 5))
        for r in rows:
            wkt = r.get(geom_col)
            if not wkt:
                continue
            g = Geometry.from_wkt(wkt)
            xs = [p[0] for p in g.coords]
            ys = [p[1] for p in g.coords]
            label = str(r.get(label_col, "")) if label_col else ""

            if g.geom_type == "POINT":
                ax.scatter(xs, ys, s=60, zorder=3)
                if label:
                    ax.annotate(label, (xs[0], ys[0]), textcoords="offset points", xytext=(6, 6))
            elif g.geom_type == "LINESTRING":
                ax.plot(xs, ys, linewidth=2, zorder=2)
                if label:
                    cx, cy = g.centroid()
                    ax.text(cx, cy, label, fontsize=9)
            elif g.geom_type == "POLYGON":
                ax.fill(xs, ys, alpha=0.25, edgecolor="blue", linewidth=1.5, zorder=1)
                if label:
                    cx, cy = g.centroid()
                    ax.text(cx, cy, label, ha="center", va="center", fontsize=9)

        ax.set_title(title)
        ax.set_xlabel("X")
        ax.set_ylabel("Y")
        ax.grid(True, linestyle="--", alpha=0.4)

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches="tight")
            plt.close(fig)
        else:
            plt.show()
        return True

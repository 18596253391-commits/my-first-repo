"""
init_logistics_data.py —— 城市物流网点与配送路径空间管理系统：建表与初始化数据

包含 6 个核心实体 + 1 个多对多关联表（满足实验一：实体集 > 5，完整覆盖 1:1 / 1:N / M:N，达到 3NF）：
1. zones          （配送片区，面 POLYGON）
2. stations       （物流网点，点 POINT）        —— zones 1:N stations
3. couriers       （配送员）                     —— stations 1:N couriers
4. vehicles       （配送车辆）                   —— couriers 1:1 vehicles（专车绑定）
5. routes         （配送路径，线 LINESTRING）    —— stations 1:N routes
6. orders         （快递订单，点 POINT 收货地）  —— stations 1:N orders
7. courier_routes （排班表）                     —— couriers M:N routes
"""

import os
import shutil
import sys

# 确保能导入上一级目录的 minidb
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logistics_data")


def init_logistics_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # 1. 配送片区（面 POLYGON）
    db.create_table(
        "zones",
        primary_key="zone_id",
        columns=["zone_id", "zone_name", "district", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "zones",
        [
            {"zone_id": 1, "zone_name": "城西高新片区", "district": "西湖区", "geom": "POLYGON((120.085 30.235, 120.155 30.235, 120.155 30.285, 120.085 30.285, 120.085 30.235))"},
            {"zone_id": 2, "zone_name": "城东商业片区", "district": "上城区", "geom": "POLYGON((120.155 30.235, 120.230 30.235, 120.230 30.285, 120.155 30.285, 120.155 30.235))"},
            {"zone_id": 3, "zone_name": "城北大学城片区", "district": "拱墅区", "geom": "POLYGON((120.095 30.285, 120.220 30.285, 120.220 30.340, 120.095 30.340, 120.095 30.285))"},
        ],
    )

    # 2. 物流网点（点 POINT，zones 1:N stations）
    db.create_table(
        "stations",
        primary_key="station_id",
        columns=["station_id", "station_name", "zone_id", "capacity", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "stations",
        [
            {"station_id": 101, "station_name": "城西中心转运站", "zone_id": 1, "capacity": 500, "geom": "POINT(120.125 30.262)"},
            {"station_id": 102, "station_name": "城东万象网点", "zone_id": 2, "capacity": 400, "geom": "POINT(120.198 30.256)"},
            {"station_id": 103, "station_name": "大学城东门网点", "zone_id": 3, "capacity": 600, "geom": "POINT(120.142 30.312)"},
            {"station_id": 104, "station_name": "城北科技园网点", "zone_id": 3, "capacity": 350, "geom": "POINT(120.192 30.318)"},
        ],
    )

    # 3. 配送员（stations 1:N couriers）
    db.create_table(
        "couriers",
        primary_key="courier_id",
        columns=["courier_id", "name", "phone", "station_id"],
    )
    db.insert_many(
        "couriers",
        [
            {"courier_id": 201, "name": "张伟", "phone": "13800010001", "station_id": 101},
            {"courier_id": 202, "name": "李娜", "phone": "13800010002", "station_id": 101},
            {"courier_id": 203, "name": "王强", "phone": "13800010003", "station_id": 102},
            {"courier_id": 204, "name": "赵敏", "phone": "13800010004", "station_id": 103},
            {"courier_id": 205, "name": "刘洋", "phone": "13800010005", "station_id": 104},
        ],
    )

    # 4. 配送车辆（couriers 1:1 vehicles）
    db.create_table(
        "vehicles",
        primary_key="vehicle_id",
        columns=["vehicle_id", "plate_no", "vehicle_type", "max_load_kg", "courier_id"],
    )
    db.insert_many(
        "vehicles",
        [
            {"vehicle_id": 301, "plate_no": "浙A·D1001", "vehicle_type": "电动三轮", "max_load_kg": 200, "courier_id": 201},
            {"vehicle_id": 302, "plate_no": "浙A·D1002", "vehicle_type": "电动面包车", "max_load_kg": 800, "courier_id": 202},
            {"vehicle_id": 303, "plate_no": "浙A·D1003", "vehicle_type": "电动三轮", "max_load_kg": 200, "courier_id": 203},
            {"vehicle_id": 304, "plate_no": "浙A·D1004", "vehicle_type": "轻型厢货", "max_load_kg": 1500, "courier_id": 204},
            {"vehicle_id": 305, "plate_no": "浙A·D1005", "vehicle_type": "电动三轮", "max_load_kg": 250, "courier_id": 205},
        ],
    )

    # 5. 配送路径（线 LINESTRING，stations 1:N routes）
    db.create_table(
        "routes",
        primary_key="route_id",
        columns=["route_id", "route_name", "station_id", "length_km", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "routes",
        [
            {"route_id": 401, "route_name": "城西主干线A", "station_id": 101, "length_km": 6.5, "geom": "LINESTRING(120.125 30.262, 120.112 30.272, 120.098 30.278)"},
            {"route_id": 402, "route_name": "城西主干线B", "station_id": 101, "length_km": 5.2, "geom": "LINESTRING(120.125 30.262, 120.138 30.252, 120.148 30.266)"},
            {"route_id": 403, "route_name": "城东商圈线", "station_id": 102, "length_km": 7.8, "geom": "LINESTRING(120.198 30.256, 120.182 30.268, 120.215 30.274)"},
            {"route_id": 404, "route_name": "大学城环线", "station_id": 103, "length_km": 8.4, "geom": "LINESTRING(120.142 30.312, 120.118 30.322, 120.158 30.328)"},
            {"route_id": 405, "route_name": "科技园专线", "station_id": 104, "length_km": 4.9, "geom": "LINESTRING(120.192 30.318, 120.208 30.304, 120.212 30.330)"},
        ],
    )

    # 6. 快递订单（点 POINT 收货坐标，stations 1:N orders）
    db.create_table(
        "orders",
        primary_key="order_id",
        columns=["order_id", "receiver", "weight_kg", "status", "station_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "orders",
        [
            {"order_id": 1005, "receiver": "陈先生", "weight_kg": 1.2, "status": "配送中", "station_id": 101, "geom": "POINT(120.112 30.272)"},
            {"order_id": 1001, "receiver": "林女士", "weight_kg": 8.5, "status": "待派送", "station_id": 101, "geom": "POINT(120.138 30.252)"},
            {"order_id": 1008, "receiver": "周同学", "weight_kg": 2.0, "status": "已签收", "station_id": 103, "geom": "POINT(120.118 30.322)"},
            {"order_id": 1003, "receiver": "吴女士", "weight_kg": 12.0, "status": "配送中", "station_id": 102, "geom": "POINT(120.182 30.268)"},
            {"order_id": 1002, "receiver": "郑先生", "weight_kg": 0.8, "status": "待派送", "station_id": 103, "geom": "POINT(120.158 30.328)"},
            {"order_id": 1006, "receiver": "孙先生", "weight_kg": 5.6, "status": "配送中", "station_id": 104, "geom": "POINT(120.208 30.304)"},
            {"order_id": 1004, "receiver": "钱女士", "weight_kg": 15.0, "status": "待派送", "station_id": 102, "geom": "POINT(120.215 30.274)"},
            {"order_id": 1007, "receiver": "黄同学", "weight_kg": 3.4, "status": "已签收", "station_id": 101, "geom": "POINT(120.098 30.278)"},
        ],
    )

    # 7. 配送员-路径排班表（couriers M:N routes）
    db.create_table(
        "courier_routes",
        primary_key="assign_id",
        columns=["assign_id", "courier_id", "route_id", "shift_date"],
    )
    db.insert_many(
        "courier_routes",
        [
            {"assign_id": 1, "courier_id": 201, "route_id": 401, "shift_date": "2026-12-20"},
            {"assign_id": 2, "courier_id": 201, "route_id": 402, "shift_date": "2026-12-20"},
            {"assign_id": 3, "courier_id": 202, "route_id": 402, "shift_date": "2026-12-20"},
            {"assign_id": 4, "courier_id": 203, "route_id": 403, "shift_date": "2026-12-20"},
            {"assign_id": 5, "courier_id": 204, "route_id": 404, "shift_date": "2026-12-20"},
            {"assign_id": 6, "courier_id": 205, "route_id": 405, "shift_date": "2026-12-20"},
        ],
    )

    # 创建两个实用视图（方案二第 6 条）
    db.create_view(
        view_name="v_heavy_orders",
        base_table="orders",
        columns=["order_id", "receiver", "weight_kg", "status", "station_id"],
        filter_rule={"col": "weight_kg", "op": ">=", "value": 5.0},
    )
    db.create_view(
        view_name="v_large_stations",
        base_table="stations",
        columns=["station_id", "station_name", "capacity", "geom"],
        filter_rule={"col": "capacity", "op": ">=", "value": 450},
    )

    return db


def render_combined_map(db: Database, save_path: str) -> bool:
    """将片区（面）、路径（线）、网点与订单（点）叠加画在一张综合 GIS 地图上"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(8, 6))

    # 1. 画片区（面）
    zone_colors = ["#dbeafe", "#fef3c7", "#dcfce7"]
    for i, z in enumerate(db.select_all("zones")):
        g = Geometry.from_wkt(z["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.4, color=zone_colors[i % len(zone_colors)], edgecolor="#64748b", linewidth=1.2)
        cx, cy = g.centroid()
        ax.text(cx, cy, z["zone_name"], ha="center", va="center", fontsize=10, color="#334155", alpha=0.7)

    # 2. 画配送路径（线）
    for r in db.select_all("routes"):
        g = Geometry.from_wkt(r["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#2563eb", linewidth=2, linestyle="-", label="配送路径" if r["route_id"] == 401 else "")

    # 3. 画网点（红方块）
    for idx, s in enumerate(db.select_all("stations")):
        g = Geometry.from_wkt(s["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#dc2626", marker="s", s=90, zorder=5, label="物流网点" if idx == 0 else "")
        ax.annotate(s["station_name"], (x, y), textcoords="offset points", xytext=(6, 6), fontsize=8, fontweight="bold", color="#991b1b")

    # 4. 画订单收货点（绿圆点）
    for idx, o in enumerate(db.select_all("orders")):
        g = Geometry.from_wkt(o["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#16a34a", marker="o", s=45, zorder=4, label="订单收货点" if idx == 0 else "")
        ax.annotate(f"#{o['order_id']}({o['receiver']})", (x, y), textcoords="offset points", xytext=(4, -10), fontsize=7, color="#166534")

    ax.set_title("城市物流网点与配送路径空间分布图")
    ax.set_xlabel("X 坐标 (km)")
    ax.set_ylabel("Y 坐标 (km)")
    ax.set_xlim(-5, 105)
    ax.set_ylim(-5, 105)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right")

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 综合地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_logistics_db(reset=True)
    print("✅ 城市物流空间数据库初始化完成！共 7 张表：")
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_combined_map(db, os.path.join(DATA_DIR, "logistics_map.png"))

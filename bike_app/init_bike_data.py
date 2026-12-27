"""
init_bike_data.py —— 校园共享单车空间管理系统（迁移至 MiniDB 引擎）

完整保留原 Oracle SQL 中的全部 10 张表结构、真实武汉校区经纬度数据与视图，
彻底摆脱 Oracle 依赖，直接复用小组共用的 minidb/ 引擎：
1. campus        （校区，面 POLYGON）
2. spot          （停车点，点 POINT）
3. bike          （单车，点 POINT）
4. app_user      （用户，点 POINT）
5. realname_auth （实名认证，1:1）
6. ride_order    （骑行订单，线 LINESTRING）
7. staff         （运维人员）
8. favorite      （收藏，M:N）
9. maintenance   （维修记录，M:N）
10. charge       （负责校区，M:N）
"""

import os
import shutil
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bike_data")


def init_bike_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # 1. 校区（面）
    db.create_table(
        "campus",
        primary_key="campus_id",
        columns=["campus_id", "campus_name", "campus_code", "address", "area", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "campus",
        [
            {
                "campus_id": 1001,
                "campus_name": "主校区",
                "campus_code": "MAIN",
                "address": "武汉市洪山区珞喻路",
                "area": 1200000,
                "geom": "POLYGON((114.355 30.520, 114.370 30.520, 114.370 30.535, 114.355 30.535, 114.355 30.520))",
            },
            {
                "campus_id": 1002,
                "campus_name": "东校区",
                "campus_code": "EAST",
                "address": "武汉市洪山区喻家山路",
                "area": 600000,
                "geom": "POLYGON((114.375 30.515, 114.385 30.515, 114.385 30.525, 114.375 30.525, 114.375 30.515))",
            },
        ],
    )

    # 2. 停车点（点）
    db.create_table(
        "spot",
        primary_key="spot_id",
        columns=["spot_id", "spot_name", "capacity", "status", "has_charger", "build_date", "campus_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "spot",
        [
            {"spot_id": 2001, "spot_name": "图书馆东门停车点", "capacity": 40, "status": "正常", "has_charger": "Y", "build_date": "2024-03-01", "campus_id": 1001, "geom": "POINT(114.3600 30.5280)"},
            {"spot_id": 2002, "spot_name": "一号教学楼停车点", "capacity": 30, "status": "正常", "has_charger": "N", "build_date": "2024-03-01", "campus_id": 1001, "geom": "POINT(114.3645 30.5310)"},
            {"spot_id": 2003, "spot_name": "学生食堂停车点", "capacity": 25, "status": "正常", "has_charger": "Y", "build_date": "2024-04-15", "campus_id": 1001, "geom": "POINT(114.3580 30.5235)"},
            {"spot_id": 2004, "spot_name": "体育馆停车点", "capacity": 35, "status": "正常", "has_charger": "N", "build_date": "2024-04-15", "campus_id": 1001, "geom": "POINT(114.3670 30.5245)"},
            {"spot_id": 2005, "spot_name": "东校区南门停车点", "capacity": 20, "status": "正常", "has_charger": "N", "build_date": "2025-09-01", "campus_id": 1002, "geom": "POINT(114.3790 30.5175)"},
            {"spot_id": 2006, "spot_name": "实验楼停车点", "capacity": 28, "status": "正常", "has_charger": "Y", "build_date": "2025-09-01", "campus_id": 1002, "geom": "POINT(114.3820 30.5215)"},
        ],
    )

    # 3. 单车（点）
    db.create_table(
        "bike",
        primary_key="bike_id",
        columns=["bike_id", "bike_no", "bike_type", "status", "battery", "purchase_date", "spot_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "bike",
        [
            {"bike_id": 3001, "bike_no": "BK-0001", "bike_type": "普通", "status": "可用", "battery": None, "purchase_date": "2025-03-01", "spot_id": 2001, "geom": "POINT(114.3601 30.5281)"},
            {"bike_id": 3002, "bike_no": "BK-0002", "bike_type": "普通", "status": "骑行中", "battery": None, "purchase_date": "2025-03-01", "spot_id": 2001, "geom": "POINT(114.3602 30.5279)"},
            {"bike_id": 3003, "bike_no": "BK-0003", "bike_type": "电助力", "status": "可用", "battery": 95, "purchase_date": "2025-03-01", "spot_id": 2002, "geom": "POINT(114.3646 30.5311)"},
            {"bike_id": 3004, "bike_no": "BK-0004", "bike_type": "电助力", "status": "可用", "battery": 88, "purchase_date": "2025-03-01", "spot_id": 2002, "geom": "POINT(114.3644 30.5309)"},
            {"bike_id": 3005, "bike_no": "BK-0005", "bike_type": "普通", "status": "可用", "battery": None, "purchase_date": "2025-05-20", "spot_id": 2003, "geom": "POINT(114.3581 30.5236)"},
            {"bike_id": 3006, "bike_no": "BK-0006", "bike_type": "普通", "status": "可用", "battery": None, "purchase_date": "2025-05-20", "spot_id": 2003, "geom": "POINT(114.3579 30.5234)"},
            {"bike_id": 3007, "bike_no": "BK-0007", "bike_type": "普通", "status": "维修", "battery": None, "purchase_date": "2025-05-20", "spot_id": 2004, "geom": "POINT(114.3671 30.5246)"},
            {"bike_id": 3008, "bike_no": "BK-0008", "bike_type": "电助力", "status": "可用", "battery": 72, "purchase_date": "2025-09-01", "spot_id": 2004, "geom": "POINT(114.3669 30.5244)"},
            {"bike_id": 3009, "bike_no": "BK-0009", "bike_type": "普通", "status": "可用", "battery": None, "purchase_date": "2025-09-01", "spot_id": 2005, "geom": "POINT(114.3791 30.5176)"},
            {"bike_id": 3010, "bike_no": "BK-0010", "bike_type": "普通", "status": "可用", "battery": None, "purchase_date": "2025-09-01", "spot_id": 2005, "geom": "POINT(114.3789 30.5174)"},
            {"bike_id": 3011, "bike_no": "BK-0011", "bike_type": "电助力", "status": "可用", "battery": 60, "purchase_date": "2025-09-01", "spot_id": 2006, "geom": "POINT(114.3821 30.5216)"},
            {"bike_id": 3012, "bike_no": "BK-0012", "bike_type": "普通", "status": "可用", "battery": None, "purchase_date": "2026-02-20", "spot_id": 2006, "geom": "POINT(114.3819 30.5214)"},
        ],
    )

    # 4. 用户（点）
    db.create_table(
        "app_user",
        primary_key="user_id",
        columns=["user_id", "user_name", "phone", "reg_date", "credit", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "app_user",
        [
            {"user_id": 4001, "user_name": "张明", "phone": "13800000001", "reg_date": "2025-09-01", "credit": 100, "geom": "POINT(114.3595 30.5270)"},
            {"user_id": 4002, "user_name": "李婷", "phone": "13800000002", "reg_date": "2025-09-10", "credit": 98, "geom": "POINT(114.3650 30.5300)"},
            {"user_id": 4003, "user_name": "王磊", "phone": "13800000003", "reg_date": "2025-10-05", "credit": 95, "geom": "POINT(114.3800 30.5180)"},
            {"user_id": 4004, "user_name": "陈晓", "phone": "13800000004", "reg_date": "2026-03-01", "credit": 100, "geom": "POINT(114.3830 30.5220)"},
        ],
    )

    # 5. 实名认证（1:1）
    db.create_table(
        "realname_auth",
        primary_key="id_card",
        columns=["id_card", "real_name", "verify_time", "verify_status", "user_id"],
    )
    db.insert_many(
        "realname_auth",
        [
            {"id_card": "420111200301011234", "real_name": "张明", "verify_time": "2025-09-01", "verify_status": "已认证", "user_id": 4001},
            {"id_card": "420111200302022345", "real_name": "李婷", "verify_time": "2025-09-10", "verify_status": "已认证", "user_id": 4002},
            {"id_card": "420111200303033456", "real_name": "王磊", "verify_time": "2025-10-05", "verify_status": "已认证", "user_id": 4003},
        ],
    )

    # 6. 骑行订单（线）
    db.create_table(
        "ride_order",
        primary_key="order_id",
        columns=["order_id", "user_id", "bike_id", "start_spot_id", "end_spot_id", "start_time", "end_time", "distance", "fee", "track"],
        geom_col="track",
    )
    db.insert_many(
        "ride_order",
        [
            {"order_id": 6001, "user_id": 4001, "bike_id": 3001, "start_spot_id": 2001, "end_spot_id": 2002, "start_time": "2026-11-20 08:12:00", "end_time": "2026-11-20 08:26:00", "distance": 2.1, "fee": 1.5, "track": "LINESTRING(114.3600 30.5280, 114.3645 30.5310)"},
            {"order_id": 6002, "user_id": 4002, "bike_id": 3003, "start_spot_id": 2002, "end_spot_id": 2003, "start_time": "2026-11-21 12:05:00", "end_time": "2026-11-21 12:20:00", "distance": 1.8, "fee": 2.0, "track": "LINESTRING(114.3645 30.5310, 114.3580 30.5235)"},
            {"order_id": 6003, "user_id": 4003, "bike_id": 3009, "start_spot_id": 2005, "end_spot_id": 2006, "start_time": "2026-11-22 18:40:00", "end_time": "2026-11-22 18:55:00", "distance": 1.2, "fee": 1.0, "track": "LINESTRING(114.3790 30.5175, 114.3820 30.5215)"},
            {"order_id": 6004, "user_id": 4001, "bike_id": 3005, "start_spot_id": 2003, "end_spot_id": 2004, "start_time": "2026-11-25 09:30:00", "end_time": "2026-11-25 09:48:00", "distance": 2.6, "fee": 2.0, "track": "LINESTRING(114.3580 30.5235, 114.3670 30.5245)"},
            {"order_id": 6005, "user_id": 4004, "bike_id": 3011, "start_spot_id": 2006, "end_spot_id": 2005, "start_time": "2026-12-01 16:10:00", "end_time": "2026-12-01 16:22:00", "distance": 1.1, "fee": 1.0, "track": "LINESTRING(114.3820 30.5215, 114.3790 30.5175)"},
            {"order_id": 6006, "user_id": 4002, "bike_id": 3002, "start_spot_id": 2001, "end_spot_id": None, "start_time": "2026-12-06 09:00:00", "end_time": None, "distance": None, "fee": None, "track": None},
        ],
    )

    # 7. 运维人员
    db.create_table(
        "staff",
        primary_key="staff_id",
        columns=["staff_id", "staff_name", "phone", "post", "on_job"],
    )
    db.insert_many(
        "staff",
        [
            {"staff_id": 5001, "staff_name": "刘师傅", "phone": "13900000001", "post": "调度员", "on_job": "Y"},
            {"staff_id": 5002, "staff_name": "赵师傅", "phone": "13900000002", "post": "维修工", "on_job": "Y"},
            {"staff_id": 5003, "staff_name": "孙师傅", "phone": "13900000003", "post": "巡检员", "on_job": "Y"},
        ],
    )

    # 8. 收藏（M:N）
    db.create_table(
        "favorite",
        primary_key="fav_id",
        columns=["fav_id", "user_id", "spot_id", "fav_time"],
    )
    db.insert_many(
        "favorite",
        [
            {"fav_id": 1, "user_id": 4001, "spot_id": 2001, "fav_time": "2025-09-02"},
            {"fav_id": 2, "user_id": 4001, "spot_id": 2003, "fav_time": "2025-09-05"},
            {"fav_id": 3, "user_id": 4002, "spot_id": 2002, "fav_time": "2025-09-12"},
            {"fav_id": 4, "user_id": 4004, "spot_id": 2006, "fav_time": "2026-03-02"},
        ],
    )

    # 9. 维修记录（M:N）
    db.create_table(
        "maintenance",
        primary_key="maint_id",
        columns=["maint_id", "staff_id", "bike_id", "m_date", "m_type", "cost"],
    )
    db.insert_many(
        "maintenance",
        [
            {"maint_id": 1, "staff_id": 5002, "bike_id": 3007, "m_date": "2026-11-28", "m_type": "刹车失灵", "cost": 45.0},
            {"maint_id": 2, "staff_id": 5002, "bike_id": 3007, "m_date": "2026-12-03", "m_type": "更换轮胎", "cost": 80.0},
            {"maint_id": 3, "staff_id": 5002, "bike_id": 3002, "m_date": "2026-10-15", "m_type": "链条上油", "cost": 10.0},
        ],
    )

    # 10. 负责校区（M:N）
    db.create_table(
        "charge",
        primary_key="charge_id",
        columns=["charge_id", "staff_id", "campus_id", "start_date"],
    )
    db.insert_many(
        "charge",
        [
            {"charge_id": 1, "staff_id": 5001, "campus_id": 1001, "start_date": "2025-09-01"},
            {"charge_id": 2, "staff_id": 5002, "campus_id": 1001, "start_date": "2025-09-01"},
            {"charge_id": 3, "staff_id": 5003, "campus_id": 1002, "start_date": "2025-09-01"},
        ],
    )

    # 创建视图（对应原 04_views.sql 的业务场景）
    db.create_view(
        view_name="v_available_bikes",
        base_table="bike",
        columns=["bike_id", "bike_no", "bike_type", "battery", "spot_id", "geom"],
        filter_rule={"col": "status", "op": "==", "value": "可用"},
    )
    db.create_view(
        view_name="v_high_battery_ebikes",
        base_table="bike",
        columns=["bike_id", "bike_no", "battery", "spot_id"],
        filter_rule={"col": "battery", "op": ">=", "value": 70},
    )

    return db


def render_bike_map(db: Database, save_path: str) -> bool:
    """将校区（面）、骑行轨迹（线）、停车点与单车（点）叠加画成 GIS 地图"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(8.5, 6))

    # 1. 画校区边界（面）
    colors = ["#dbeafe", "#fef3c7"]
    for i, c in enumerate(db.select_all("campus")):
        g = Geometry.from_wkt(c["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.35, color=colors[i % len(colors)], edgecolor="#475569", linewidth=1.4)
        cx, cy = g.centroid()
        ax.text(cx, cy + 0.0055, c["campus_name"], ha="center", va="center", fontsize=11, fontweight="bold", color="#334155")

    # 2. 画骑行轨迹（线）
    first_track = True
    for o in db.select_all("ride_order"):
        if not o.get("track"):
            continue
        g = Geometry.from_wkt(o["track"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#2563eb", linewidth=1.8, linestyle="--", alpha=0.8, label="骑行轨迹" if first_track else "")
        first_track = False

    # 3. 画停车点（红方块）
    for idx, s in enumerate(db.select_all("spot")):
        g = Geometry.from_wkt(s["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#dc2626", marker="s", s=85, zorder=5, label="停车点" if idx == 0 else "")
        ax.annotate(s["spot_name"], (x, y), textcoords="offset points", xytext=(5, 6), fontsize=8, color="#991b1b")

    # 4. 画单车（绿点/灰点）
    for idx, b in enumerate(db.select_all("bike")):
        g = Geometry.from_wkt(b["geom"])
        x, y = g.coords[0]
        color = "#16a34a" if b["status"] == "可用" else "#f97316"
        ax.scatter([x], [y], c=color, marker="o", s=30, zorder=6, label="单车位置" if idx == 0 else "")

    ax.set_title("校园共享单车空间分布与骑行轨迹图 (MiniDB)")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right")

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 共享单车地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_bike_db(reset=True)
    print("✅ 校园共享单车 MiniDB 初始化完成！共 10 张表：")
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_bike_map(db, os.path.join(DATA_DIR, "bike_map.png"))

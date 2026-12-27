"""
init_scenic_data.py —— 景区智慧导览信息系统（接入小组共用 MiniDB 引擎）

完整保留原 build_scenic.sql 的全部 9 张表结构、杭州景区真实经纬度数据（面/线/点）与视图：
1. ScenicArea  （景区，面 POLYGON）
2. Spot        （景点，点 POINT）
3. Trail       （游步道，线 LINESTRING）
4. Facility    （服务设施，点 POINT）
5. Manager     （管理员，与 ScenicArea 1:1）
6. Visitor     （游客）
7. GuideRoute  （导览路线）
8. RouteSpot   （路线-景点联系表，M:N）
9. Review      （游客评价表，M:N）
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

    # 1. ScenicArea（面 POLYGON）
    db.create_table(
        "ScenicArea",
        primary_key="area_id",
        columns=["area_id", "area_name", "level_code", "open_time", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "ScenicArea",
        [
            {
                "area_id": "A01",
                "area_name": "青云山国家森林公园",
                "level_code": "4A",
                "open_time": "07:30-17:30",
                "geom": "POLYGON((120.1000 30.2400, 120.1200 30.2400, 120.1200 30.2600, 120.1000 30.2600, 120.1000 30.2400))",
            },
            {
                "area_id": "A02",
                "area_name": "碧波湖湿地公园",
                "level_code": "5A",
                "open_time": "08:00-18:00",
                "geom": "POLYGON((120.2000 30.3000, 120.2200 30.3000, 120.2200 30.3200, 120.2000 30.3200, 120.2000 30.3000))",
            },
        ],
    )

    # 2. Spot（点 POINT）
    db.create_table(
        "Spot",
        primary_key="spot_id",
        columns=["spot_id", "spot_name", "spot_type", "visit_min", "area_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "Spot",
        [
            {"spot_id": "S001", "spot_name": "迎客松观景台", "spot_type": "自然", "visit_min": 40, "area_id": "A01", "geom": "POINT(120.1050 30.2450)"},
            {"spot_id": "S002", "spot_name": "飞瀑崖", "spot_type": "自然", "visit_min": 60, "area_id": "A01", "geom": "POINT(120.1120 30.2530)"},
            {"spot_id": "S003", "spot_name": "云栖竹径", "spot_type": "自然", "visit_min": 30, "area_id": "A01", "geom": "POINT(120.1080 30.2570)"},
            {"spot_id": "S004", "spot_name": "青云古寺", "spot_type": "人文", "visit_min": 50, "area_id": "A01", "geom": "POINT(120.1160 30.2480)"},
            {"spot_id": "S005", "spot_name": "观鸟长廊", "spot_type": "自然", "visit_min": 45, "area_id": "A02", "geom": "POINT(120.2050 30.3050)"},
            {"spot_id": "S006", "spot_name": "荷花荡", "spot_type": "自然", "visit_min": 50, "area_id": "A02", "geom": "POINT(120.2130 30.3120)"},
            {"spot_id": "S007", "spot_name": "渔文化馆", "spot_type": "人文", "visit_min": 35, "area_id": "A02", "geom": "POINT(120.2160 30.3030)"},
            {"spot_id": "S008", "spot_name": "游船码头", "spot_type": "娱乐", "visit_min": 40, "area_id": "A02", "geom": "POINT(120.2090 30.3160)"},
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
            {"trail_id": "T001", "trail_name": "环山石板路", "length_m": 2800.0, "surface": "石板", "difficulty": "适中", "area_id": "A01", "geom": "LINESTRING(120.1050 30.2450, 120.1120 30.2530, 120.1160 30.2480)"},
            {"trail_id": "T002", "trail_name": "竹径木栈道", "length_m": 1500.0, "surface": "木栈道", "difficulty": "轻松", "area_id": "A01", "geom": "LINESTRING(120.1050 30.2450, 120.1080 30.2570)"},
            {"trail_id": "T003", "trail_name": "环湖栈道", "length_m": 3200.0, "surface": "木栈道", "difficulty": "轻松", "area_id": "A02", "geom": "LINESTRING(120.2050 30.3050, 120.2130 30.3120, 120.2090 30.3160)"},
            {"trail_id": "T004", "trail_name": "湿地土路", "length_m": 1800.0, "surface": "土路", "difficulty": "困难", "area_id": "A02", "geom": "LINESTRING(120.2160 30.3030, 120.2090 30.3160)"},
        ],
    )

    # 4. Facility（点 POINT）
    db.create_table(
        "Facility",
        primary_key="fac_id",
        columns=["fac_id", "fac_name", "fac_type", "open_flag", "area_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "Facility",
        [
            {"fac_id": "F001", "fac_name": "青云山游客中心", "fac_type": "游客中心", "open_flag": "Y", "area_id": "A01", "geom": "POINT(120.1040 30.2440)"},
            {"fac_id": "F002", "fac_name": "观景台卫生间", "fac_type": "卫生间", "open_flag": "Y", "area_id": "A01", "geom": "POINT(120.1060 30.2460)"},
            {"fac_id": "F003", "fac_name": "半山休息区", "fac_type": "休息区", "open_flag": "N", "area_id": "A01", "geom": "POINT(120.1100 30.2500)"},
            {"fac_id": "F004", "fac_name": "碧波湖游客中心", "fac_type": "游客中心", "open_flag": "Y", "area_id": "A02", "geom": "POINT(120.2040 30.3040)"},
            {"fac_id": "F005", "fac_name": "湖心餐饮亭", "fac_type": "餐饮", "open_flag": "Y", "area_id": "A02", "geom": "POINT(120.2110 30.3090)"},
            {"fac_id": "F006", "fac_name": "码头停车场", "fac_type": "停车场", "open_flag": "Y", "area_id": "A02", "geom": "POINT(120.2095 30.3165)"},
            {"fac_id": "F007", "fac_name": "湖畔医疗点", "fac_type": "医疗", "open_flag": "Y", "area_id": "A02", "geom": "POINT(120.2140 30.3080)"},
        ],
    )

    # 5. Manager（1:1）
    db.create_table("Manager", primary_key="mgr_id", columns=["mgr_id", "mgr_name", "mgr_phone", "area_id"])
    db.insert_many(
        "Manager",
        [
            {"mgr_id": "M001", "mgr_name": "张伟", "mgr_phone": "13800000001", "area_id": "A01"},
            {"mgr_id": "M002", "mgr_name": "李娜", "mgr_phone": "13800000002", "area_id": "A02"},
        ],
    )

    # 6. Visitor
    db.create_table("Visitor", primary_key="visitor_id", columns=["visitor_id", "nickname", "city"])
    db.insert_many(
        "Visitor",
        [
            {"visitor_id": "V001", "nickname": "小明", "city": "杭州"},
            {"visitor_id": "V002", "nickname": "阿杰", "city": "上海"},
            {"visitor_id": "V003", "nickname": "晓雯", "city": "南京"},
            {"visitor_id": "V004", "nickname": "老周", "city": "苏州"},
        ],
    )

    # 7. GuideRoute
    db.create_table("GuideRoute", primary_key="route_id", columns=["route_id", "route_name", "duration_min", "area_id"])
    db.insert_many(
        "GuideRoute",
        [
            {"route_id": "R001", "route_name": "青云山经典半日游", "duration_min": 240, "area_id": "A01"},
            {"route_id": "R002", "route_name": "竹径轻松线", "duration_min": 120, "area_id": "A01"},
            {"route_id": "R003", "route_name": "碧波湖环湖线", "duration_min": 180, "area_id": "A02"},
        ],
    )

    # 8. RouteSpot（M:N）
    db.create_table("RouteSpot", primary_key="rs_id", columns=["rs_id", "route_id", "spot_id", "seq_no", "stay_min"])
    db.insert_many(
        "RouteSpot",
        [
            {"rs_id": 1, "route_id": "R001", "spot_id": "S001", "seq_no": 1, "stay_min": 30},
            {"rs_id": 2, "route_id": "R001", "spot_id": "S002", "seq_no": 2, "stay_min": 50},
            {"rs_id": 3, "route_id": "R001", "spot_id": "S004", "seq_no": 3, "stay_min": 40},
            {"rs_id": 4, "route_id": "R002", "spot_id": "S001", "seq_no": 1, "stay_min": 20},
            {"rs_id": 5, "route_id": "R002", "spot_id": "S003", "seq_no": 2, "stay_min": 30},
            {"rs_id": 6, "route_id": "R003", "spot_id": "S005", "seq_no": 1, "stay_min": 45},
            {"rs_id": 7, "route_id": "R003", "spot_id": "S006", "seq_no": 2, "stay_min": 50},
            {"rs_id": 8, "route_id": "R003", "spot_id": "S008", "seq_no": 3, "stay_min": 40},
        ],
    )

    # 9. Review（M:N）
    db.create_table("Review", primary_key="review_id", columns=["review_id", "visitor_id", "spot_id", "score", "content"])
    db.insert_many(
        "Review",
        [
            {"review_id": "W001", "visitor_id": "V001", "spot_id": "S001", "score": 5, "content": "视野开阔，值得一去"},
            {"review_id": "W002", "visitor_id": "V002", "spot_id": "S002", "score": 4, "content": "瀑布很壮观，就是路有点陡"},
            {"review_id": "W003", "visitor_id": "V003", "spot_id": "S006", "score": 5, "content": "荷花季来太美了"},
            {"review_id": "W004", "visitor_id": "V004", "spot_id": "S008", "score": 3, "content": "排队太久"},
            {"review_id": "W005", "visitor_id": "V001", "spot_id": "S006", "score": 4, "content": "环境干净"},
            {"review_id": "W006", "visitor_id": "V002", "spot_id": "S001", "score": 4, "content": "第二次来了"},
        ],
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


def render_scenic_map(db: Database, save_path: str) -> bool:
    """绘制景区边界（面）、游步道（线）、景点与服务设施（点）空间分布图"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(8.5, 6))

    # 1. 景区面
    area_colors = ["#dcfce7", "#e0f2fe"]
    for idx, a in enumerate(db.select_all("ScenicArea")):
        g = Geometry.from_wkt(a["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.45, color=area_colors[idx % len(area_colors)], edgecolor="#475569", linewidth=1.4)
        cx, cy = g.centroid()
        ax.text(cx, cy + 0.0115, f"{a['area_name']} ({a['level_code']})", ha="center", va="center", fontsize=9.5, fontweight="bold", color="#1e293b")

    # 2. 游步道线
    for idx, t in enumerate(db.select_all("Trail")):
        g = Geometry.from_wkt(t["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#d97706", linewidth=2.2, linestyle="-", label="游步道" if idx == 0 else "")

    # 3. 景点点
    for idx, s in enumerate(db.select_all("Spot")):
        g = Geometry.from_wkt(s["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#dc2626", marker="^", s=75, zorder=5, label="景点" if idx == 0 else "")
        ax.annotate(s["spot_name"], (x, y), textcoords="offset points", xytext=(5, 5), fontsize=7.5, color="#991b1b")

    # 4. 服务设施点
    for idx, f in enumerate(db.select_all("Facility")):
        g = Geometry.from_wkt(f["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#2563eb", marker="s", s=38, zorder=4, label="服务设施" if idx == 0 else "")

    ax.set_title("景区智慧导览空间分布图 (MiniDB)")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower right")

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 景区导览地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_scenic_db(reset=True)
    print("✅ 景区智慧导览 MiniDB 初始化完成！共 9 张表：")
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_scenic_map(db, os.path.join(DATA_DIR, "scenic_map.png"))

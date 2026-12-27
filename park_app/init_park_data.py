"""
init_park_data.py —— 公园绿地管理信息系统（接入小组共用 MiniDB 引擎）

完整保留原 schema.py 的全部 7 张表结构、武汉公园真实经纬度数据与乔木林视图：
1. park         （公园，点 POINT）
2. green_plot   （绿地地块，面 POLYGON）
3. species      （植物种类）
4. plant_record （植物台账，M:N）
5. staff        （养护人员）
6. maintenance  （养护记录）
7. inspection   （巡查记录）
"""

import os
import shutil
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "park_data")


def _poly_wkt(pts) -> str:
    ring = list(pts)
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    return "POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))"


def init_park_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # 1. park（点）
    db.create_table(
        "park",
        primary_key="park_id",
        columns=["park_id", "name", "address", "area", "build_date", "manager_id", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "park",
        [
            {"park_id": "P01", "name": "洪山公园", "address": "洪山区珞喻路100号", "area": 32000, "build_date": "1998-05-01", "manager_id": "S01", "geom": "POINT(114.3035 30.5065)"},
            {"park_id": "P02", "name": "南湖公园", "address": "洪山区南湖路28号", "area": 28000, "build_date": "2005-10-01", "manager_id": "S01", "geom": "POINT(114.3065 30.5235)"},
            {"park_id": "P03", "name": "东湖绿道示范区", "address": "东湖风景区绿道段", "area": 56000, "build_date": "2012-04-20", "manager_id": "S04", "geom": "POINT(114.3185 30.5095)"},
        ],
    )

    # 2. green_plot（面）
    db.create_table(
        "green_plot",
        primary_key="plot_id",
        columns=["plot_id", "park_id", "plot_type", "area", "plant_count", "geom"],
        geom_col="geom",
    )
    db.insert_many(
        "green_plot",
        [
            {"plot_id": "G01", "park_id": "P01", "plot_type": "乔木林", "area": 2500, "plant_count": 52, "geom": _poly_wkt([[114.301, 30.501], [114.306, 30.501], [114.306, 30.506], [114.301, 30.506]])},
            {"plot_id": "G02", "park_id": "P01", "plot_type": "草坪", "area": 2800, "plant_count": 1, "geom": _poly_wkt([[114.307, 30.501], [114.312, 30.501], [114.312, 30.506], [114.307, 30.506]])},
            {"plot_id": "G03", "park_id": "P01", "plot_type": "花卉地被", "area": 1800, "plant_count": 60, "geom": _poly_wkt([[114.301, 30.507], [114.306, 30.507], [114.306, 30.512], [114.301, 30.512]])},
            {"plot_id": "G04", "park_id": "P02", "plot_type": "乔木林", "area": 2300, "plant_count": 45, "geom": _poly_wkt([[114.301, 30.521], [114.306, 30.521], [114.306, 30.526], [114.301, 30.526]])},
            {"plot_id": "G05", "park_id": "P02", "plot_type": "灌木林", "area": 2100, "plant_count": 50, "geom": _poly_wkt([[114.307, 30.521], [114.312, 30.521], [114.312, 30.526], [114.307, 30.526]])},
            {"plot_id": "G06", "park_id": "P03", "plot_type": "乔木林", "area": 3000, "plant_count": 62, "geom": _poly_wkt([[114.316, 30.501], [114.321, 30.501], [114.321, 30.506], [114.316, 30.506]])},
            {"plot_id": "G07", "park_id": "P03", "plot_type": "草坪", "area": 2600, "plant_count": 1, "geom": _poly_wkt([[114.316, 30.507], [114.321, 30.507], [114.321, 30.512], [114.316, 30.512]])},
            {"plot_id": "G08", "park_id": "P03", "plot_type": "灌木林", "area": 1900, "plant_count": 35, "geom": _poly_wkt([[114.316, 30.513], [114.321, 30.513], [114.321, 30.518], [114.316, 30.518]])},
        ],
    )

    # 3. species
    db.create_table(
        "species",
        primary_key="species_id",
        columns=["species_id", "species_name", "category", "crown_density", "survival_rate"],
    )
    db.insert_many(
        "species",
        [
            {"species_id": "SP01", "species_name": "香樟", "category": "乔木", "crown_density": 0.85, "survival_rate": 0.98},
            {"species_id": "SP02", "species_name": "桂花", "category": "乔木", "crown_density": 0.78, "survival_rate": 0.96},
            {"species_id": "SP03", "species_name": "红叶石楠", "category": "灌木", "crown_density": 0.70, "survival_rate": 0.95},
            {"species_id": "SP04", "species_name": "马尼拉草", "category": "草坪", "crown_density": 0.90, "survival_rate": 0.99},
            {"species_id": "SP05", "species_name": "月季", "category": "花卉", "crown_density": 0.60, "survival_rate": 0.92},
            {"species_id": "SP06", "species_name": "杜鹃", "category": "灌木", "crown_density": 0.65, "survival_rate": 0.94},
        ],
    )

    # 4. plant_record (M:N)
    db.create_table(
        "plant_record",
        primary_key="record_id",
        columns=["record_id", "plot_id", "species_id", "plant_date", "quantity", "status"],
    )
    db.insert_many(
        "plant_record",
        [
            {"record_id": "PR01", "plot_id": "G01", "species_id": "SP01", "plant_date": "2021-03-12", "quantity": 12, "status": "正常"},
            {"record_id": "PR02", "plot_id": "G01", "species_id": "SP03", "plant_date": "2021-03-12", "quantity": 40, "status": "正常"},
            {"record_id": "PR03", "plot_id": "G02", "species_id": "SP04", "plant_date": "2022-04-02", "quantity": 1, "status": "正常"},
            {"record_id": "PR04", "plot_id": "G03", "species_id": "SP05", "plant_date": "2022-04-10", "quantity": 60, "status": "正常"},
            {"record_id": "PR05", "plot_id": "G04", "species_id": "SP01", "plant_date": "2020-05-01", "quantity": 10, "status": "正常"},
            {"record_id": "PR06", "plot_id": "G05", "species_id": "SP06", "plant_date": "2023-03-20", "quantity": 50, "status": "正常"},
            {"record_id": "PR07", "plot_id": "G06", "species_id": "SP02", "plant_date": "2019-04-15", "quantity": 15, "status": "正常"},
            {"record_id": "PR08", "plot_id": "G07", "species_id": "SP04", "plant_date": "2023-05-08", "quantity": 1, "status": "正常"},
            {"record_id": "PR09", "plot_id": "G08", "species_id": "SP03", "plant_date": "2023-05-08", "quantity": 35, "status": "缺水"},
        ],
    )

    # 5. staff
    db.create_table("staff", primary_key="staff_id", columns=["staff_id", "name", "phone", "post", "team"])
    db.insert_many(
        "staff",
        [
            {"staff_id": "S01", "name": "王敏", "phone": "13807100001", "post": "园长", "team": "管理组"},
            {"staff_id": "S02", "name": "李强", "phone": "13807100002", "post": "园艺工", "team": "养护一组"},
            {"staff_id": "S03", "name": "赵芳", "phone": "13807100003", "post": "园艺工", "team": "养护二组"},
            {"staff_id": "S04", "name": "陈杰", "phone": "13807100004", "post": "巡查员", "team": "巡查组"},
        ],
    )

    # 6. maintenance
    db.create_table(
        "maintenance",
        primary_key="main_id",
        columns=["main_id", "plot_id", "staff_id", "m_date", "work_type", "cost", "remark"],
    )
    db.insert_many(
        "maintenance",
        [
            {"main_id": "M01", "plot_id": "G01", "staff_id": "S02", "m_date": "2026-03-10", "work_type": "修剪", "cost": 320, "remark": "香樟修枝"},
            {"main_id": "M02", "plot_id": "G02", "staff_id": "S03", "m_date": "2026-03-11", "work_type": "浇灌", "cost": 150, "remark": "草坪补水"},
            {"main_id": "M03", "plot_id": "G03", "staff_id": "S02", "m_date": "2026-03-12", "work_type": "施肥", "cost": 260, "remark": "月季追肥"},
            {"main_id": "M04", "plot_id": "G04", "staff_id": "S03", "m_date": "2026-03-15", "work_type": "除草", "cost": 180, "remark": ""},
            {"main_id": "M05", "plot_id": "G06", "staff_id": "S02", "m_date": "2026-03-18", "work_type": "修剪", "cost": 300, "remark": ""},
            {"main_id": "M06", "plot_id": "G08", "staff_id": "S03", "m_date": "2026-03-19", "work_type": "病虫害防治", "cost": 420, "remark": "灌木叶斑病"},
        ],
    )

    # 7. inspection
    db.create_table(
        "inspection",
        primary_key="insp_id",
        columns=["insp_id", "park_id", "staff_id", "i_date", "result", "issue"],
    )
    db.insert_many(
        "inspection",
        [
            {"insp_id": "I01", "park_id": "P01", "staff_id": "S04", "i_date": "2026-03-20", "result": "正常", "issue": "无"},
            {"insp_id": "I02", "park_id": "P02", "staff_id": "S04", "i_date": "2026-03-20", "result": "需关注", "issue": "西南角草坪发黄"},
            {"insp_id": "I03", "park_id": "P03", "staff_id": "S04", "i_date": "2026-03-21", "result": "正常", "issue": "无"},
        ],
    )

    # 创建视图（原 schema.py 中的乔木林视图）
    db.create_view(
        view_name="arbor_view",
        base_table="green_plot",
        columns=["plot_id", "park_id", "plot_type", "area", "plant_count"],
        filter_rule={"col": "plot_type", "op": "==", "value": "乔木林"},
    )

    return db


def render_park_map(db: Database, save_path: str) -> bool:
    """绘制公园中心点与 8 块绿地地块（按类型着色）空间分布图"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    type_colors = {
        "乔木林": "#15803d",
        "草坪": "#86efac",
        "花卉地被": "#f472b6",
        "灌木林": "#4ade80",
    }

    fig, ax = plt.subplots(figsize=(8.5, 6))
    seen_types = set()

    for gp in db.select_all("green_plot"):
        g = Geometry.from_wkt(gp["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        pt = gp["plot_type"]
        color = type_colors.get(pt, "#22c55e")
        label = pt if pt not in seen_types else ""
        seen_types.add(pt)
        ax.fill(xs, ys, alpha=0.45, color=color, edgecolor="#14532d", linewidth=1.3, label=label)
        cx, cy = g.centroid()
        ax.text(cx, cy, f"{gp['plot_id']}\n{pt}", ha="center", va="center", fontsize=8, color="#0f172a")

    for idx, p in enumerate(db.select_all("park")):
        g = Geometry.from_wkt(p["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#dc2626", marker="*", s=180, zorder=6, label="公园中心" if idx == 0 else "")
        ax.annotate(p["name"], (x, y), textcoords="offset points", xytext=(8, 6), fontsize=9, fontweight="bold", color="#991b1b")

    ax.set_title("公园绿地地块空间分布图 (MiniDB)")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right")

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 公园绿地地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_park_db(reset=True)
    print("✅ 公园绿地 MiniDB 初始化完成！共 7 张表：")
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_park_map(db, os.path.join(DATA_DIR, "park_map.png"))

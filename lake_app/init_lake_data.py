"""
init_lake_data.py —— 湖泊水环境监测信息管理系统（接入小组共用 MiniDB 引擎）

完整保留原 LakeWaterDB 的全部 10 张表结构、随机种子(20261220)生成的 390 条数据，
将 GeoJSON 空间对象转换为标准 WKT 格式，自动生成有序索引(.idx)与散列索引(.hidx)：
1. Lake           （湖泊，面 POLYGON）
2. Station        （监测站，点 POINT）
3. WaterRecord    （水质监测记录，240 条）
4. Staff          （工作人员，15 条）
5. Equipment      （监测设备，20 条）
6. Task           （监测任务，10 条）
7. Report         （监测报告，10 条，与 Task 1:1）
8. Staff_Task     （人员-任务排班，M:N）
9. Equipment_Task （设备-任务使用，M:N）
10. Station_Task  （站点-任务覆盖，M:N）
"""

from datetime import date, timedelta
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
    coord_str = ", ".join(f"{x:.6f} {y:.6f}" for x, y in pts)
    return f"POLYGON(({coord_str}))"


def init_lake_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    random.seed(20261220)
    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # 1. Lake（面 POLYGON）
    lake_base = [
        ("L001", "呼伦湖", "内蒙古自治区", 117.400, 48.900, 2339.0, "淡水湖"),
        ("L002", "太湖", "江苏省", 120.200, 31.200, 2427.0, "淡水湖"),
        ("L003", "巢湖", "安徽省", 117.500, 31.600, 760.0, "淡水湖"),
        ("L004", "洞庭湖", "湖南省", 112.800, 29.300, 2625.0, "淡水湖"),
        ("L005", "鄱阳湖", "江西省", 116.200, 29.100, 3283.0, "淡水湖"),
    ]
    lakes = [
        {
            "Lake_ID": lid,
            "Lake_Name": name,
            "Province": prov,
            "Longitude": lon,
            "Latitude": lat,
            "Area_km2": area,
            "Lake_Type": ltype,
            "geom": _make_polygon_wkt(lon, lat),
            "Description": f"{name}水环境监测管理对象",
        }
        for lid, name, prov, lon, lat, area, ltype in lake_base
    ]
    db.create_table(
        "Lake",
        primary_key="Lake_ID",
        columns=["Lake_ID", "Lake_Name", "Province", "Longitude", "Latitude", "Area_km2", "Lake_Type", "geom", "Description"],
        geom_col="geom",
    )
    db.insert_many("Lake", lakes)

    # 2. Station（点 POINT）
    stations = []
    for lake_idx, lake in enumerate(lakes):
        for i in range(4):
            lon = lake["Longitude"] + [-0.07, 0.06, -0.04, 0.08][i]
            lat = lake["Latitude"] + [0.05, 0.04, -0.06, -0.03][i]
            stations.append(
                {
                    "Station_ID": f"S{lake_idx + 1:02d}{i + 1:02d}",
                    "Station_Name": f"{lake['Lake_Name']}监测站{i + 1}",
                    "Lake_ID": lake["Lake_ID"],
                    "Longitude": round(lon, 6),
                    "Latitude": round(lat, 6),
                    "geom": _make_point_wkt(lon, lat),
                    "Station_Type": ["常规监测站", "自动监测站", "人工采样站", "综合监测站"][i],
                    "Establish_Date": "2020-06-01",
                    "Status": "正常运行",
                }
            )
    db.create_table(
        "Station",
        primary_key="Station_ID",
        columns=["Station_ID", "Station_Name", "Lake_ID", "Longitude", "Latitude", "geom", "Station_Type", "Establish_Date", "Status"],
        geom_col="geom",
    )
    db.insert_many("Station", stations)

    # 3. Staff
    departments = ["水质监测部", "环境管理部", "数据分析部", "设备维护部", "综合管理部"]
    positions = ["监测工程师", "采样员", "数据分析员", "设备管理员", "项目负责人"]
    staff_rows = [
        {
            "Staff_ID": f"STF{i + 1:03d}",
            "Staff_Name": f"工作人员{i + 1:02d}",
            "Gender": "男" if i % 2 == 0 else "女",
            "Department": departments[i % len(departments)],
            "Position": positions[i % len(positions)],
            "Phone": f"1380000{i + 1:04d}",
            "Hire_Date": str(date(2020, 1, 1) + timedelta(days=i * 80)),
            "Status": "在职",
        }
        for i in range(15)
    ]
    db.create_table(
        "Staff",
        primary_key="Staff_ID",
        columns=["Staff_ID", "Staff_Name", "Gender", "Department", "Position", "Phone", "Hire_Date", "Status"],
    )
    db.insert_many("Staff", staff_rows)

    # 4. Equipment
    eq_types = [("水质多参数分析仪", "WQ"), ("溶解氧测定仪", "DO"), ("pH测定仪", "PH"), ("浊度仪", "TB"), ("氨氮分析仪", "NH")]
    equipment_rows = [
        {
            "Equipment_ID": f"EQ{i + 1:03d}",
            "Equipment_Name": eq_types[i % len(eq_types)][0],
            "Equipment_Type": eq_types[i % len(eq_types)][1],
            "Model": f"MODEL-{2020 + i % 5}-{i + 1:02d}",
            "Manufacturer": ["国产设备A", "国产设备B", "环境仪器公司"][i % 3],
            "Purchase_Date": str(date(2021, 1, 1) + timedelta(days=i * 30)),
            "Status": "正常",
            "Unit": "台",
        }
        for i in range(20)
    ]
    db.create_table(
        "Equipment",
        primary_key="Equipment_ID",
        columns=["Equipment_ID", "Equipment_Name", "Equipment_Type", "Model", "Manufacturer", "Purchase_Date", "Status", "Unit"],
    )
    db.insert_many("Equipment", equipment_rows)

    # 5. Task
    tasks = []
    for lake_idx, lake in enumerate(lakes):
        for r_idx in range(2):
            tnum = lake_idx * 2 + r_idx + 1
            tdate = date(2025, 5, 15) if r_idx == 0 else date(2025, 8, 15)
            tasks.append(
                {
                    "Task_ID": f"T{tnum:03d}",
                    "Task_Name": f"{lake['Lake_Name']}第{r_idx + 1}期水质监测任务",
                    "Lake_ID": lake["Lake_ID"],
                    "Task_Type": "例行水质监测",
                    "Start_Date": str(tdate),
                    "End_Date": str(tdate + timedelta(days=35)),
                    "Task_Leader": f"STF{(tnum - 1) % 15 + 1:03d}",
                    "Task_Status": "已完成",
                    "Description": "湖泊常规水质采样、检测与数据整理",
                }
            )
    db.create_table(
        "Task",
        primary_key="Task_ID",
        columns=["Task_ID", "Task_Name", "Lake_ID", "Task_Type", "Start_Date", "End_Date", "Task_Leader", "Task_Status", "Description"],
    )
    db.insert_many("Task", tasks)

    # 6-8. 三张 M:N 关联表
    staff_tasks, eq_tasks, st_tasks = [], [], []
    st_id, eq_id, sn_id = 1, 1, 1
    for t_idx, task in enumerate(tasks):
        lake_idx = t_idx // 2
        for j in range(3):
            staff_tasks.append(
                {
                    "ID": st_id,
                    "Staff_ID": staff_rows[(t_idx * 2 + j) % len(staff_rows)]["Staff_ID"],
                    "Task_ID": task["Task_ID"],
                    "Assigned_Role": ["任务负责人", "采样人员", "数据记录人员"][j],
                    "Work_Hours": 8 + j * 2,
                }
            )
            st_id += 1
        for j in range(2):
            eq_tasks.append(
                {
                    "ID": eq_id,
                    "Equipment_ID": equipment_rows[(t_idx * 2 + j) % len(equipment_rows)]["Equipment_ID"],
                    "Task_ID": task["Task_ID"],
                    "Usage_Purpose": ["现场采样", "水质检测"][j],
                    "Usage_Status": "已使用",
                }
            )
            eq_id += 1
        for st in stations:
            if st["Lake_ID"] == lakes[lake_idx]["Lake_ID"]:
                st_tasks.append(
                    {
                        "ID": sn_id,
                        "Station_ID": st["Station_ID"],
                        "Task_ID": task["Task_ID"],
                        "Sampling_Status": "已完成",
                    }
                )
                sn_id += 1

    db.create_table("Staff_Task", primary_key="ID", columns=["ID", "Staff_ID", "Task_ID", "Assigned_Role", "Work_Hours"])
    db.insert_many("Staff_Task", staff_tasks)
    db.create_table("Equipment_Task", primary_key="ID", columns=["ID", "Equipment_ID", "Task_ID", "Usage_Purpose", "Usage_Status"])
    db.insert_many("Equipment_Task", eq_tasks)
    db.create_table("Station_Task", primary_key="ID", columns=["ID", "Station_ID", "Task_ID", "Sampling_Status"])
    db.insert_many("Station_Task", st_tasks)

    # 9. WaterRecord（240 条）
    water_records = []
    rec_num = 1
    for st in stations:
        lake_idx = int(st["Lake_ID"][1:]) - 1
        rel_tasks = [tasks[lake_idx * 2], tasks[lake_idx * 2 + 1]]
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
                if cod <= 3 and ammonia <= 0.15 and tp <= 0.05:
                    quality = "较好"
                elif cod <= 5 and ammonia <= 0.5 and tp <= 0.1:
                    quality = "一般"
                else:
                    quality = "需关注"
                water_records.append(
                    {
                        "Record_ID": f"WR{rec_num:04d}",
                        "Station_ID": st["Station_ID"],
                        "Task_ID": task["Task_ID"],
                        "Record_Date": str(rdate),
                        "Water_Temperature_C": temp,
                        "pH": ph,
                        "Dissolved_Oxygen_mg_L": do,
                        "CODMn_mg_L": cod,
                        "Ammonia_Nitrogen_mg_L": ammonia,
                        "Total_Phosphorus_mg_L": tp,
                        "Total_Nitrogen_mg_L": tn,
                        "Turbidity_NTU": turb,
                        "Water_Quality_Status": quality,
                    }
                )
                rec_num += 1
    db.create_table(
        "WaterRecord",
        primary_key="Record_ID",
        columns=[
            "Record_ID", "Station_ID", "Task_ID", "Record_Date",
            "Water_Temperature_C", "pH", "Dissolved_Oxygen_mg_L", "CODMn_mg_L",
            "Ammonia_Nitrogen_mg_L", "Total_Phosphorus_mg_L", "Total_Nitrogen_mg_L",
            "Turbidity_NTU", "Water_Quality_Status",
        ],
    )
    db.insert_many("WaterRecord", water_records)

    # 10. Report（与 Task 1:1）
    reports = [
        {
            "Report_ID": f"R{i + 1:03d}",
            "Task_ID": task["Task_ID"],
            "Report_Title": f"{lakes[i // 2]['Lake_Name']}水质监测报告",
            "Report_Date": task["End_Date"],
            "Lake_ID": lakes[i // 2]["Lake_ID"],
            "Record_Count": 24,
            "Report_Author": task["Task_Leader"],
            "Report_Status": "已完成",
        }
        for i, task in enumerate(tasks)
    ]
    db.create_table(
        "Report",
        primary_key="Report_ID",
        columns=["Report_ID", "Task_ID", "Report_Title", "Report_Date", "Lake_ID", "Record_Count", "Report_Author", "Report_Status"],
    )
    db.insert_many("Report", reports)

    # 创建业务视图
    db.create_view(
        view_name="v_alert_water_records",
        base_table="WaterRecord",
        columns=["Record_ID", "Station_ID", "Record_Date", "pH", "CODMn_mg_L", "Total_Phosphorus_mg_L", "Water_Quality_Status"],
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
    """绘制五大湖泊边界（面）与 20 个水质监测站（点）空间分布图"""
    try:
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(8.5, 6))

    # 1. 画湖泊边界（面）
    for idx, lake in enumerate(db.select_all("Lake")):
        g = Geometry.from_wkt(lake["geom"])
        xs = [p[0] for p in g.coords]
        ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.35, color="#38bdf8", edgecolor="#0284c7", linewidth=1.5, label="湖泊水域边界" if idx == 0 else "")
        cx, cy = g.centroid()
        ax.annotate(f"{lake['Lake_Name']} ({lake['Area_km2']} km²)", (cx, cy), textcoords="offset points", xytext=(8, 8), fontsize=9, fontweight="bold", color="#0369a1")

    # 2. 画监测站点（红点）
    for idx, st in enumerate(db.select_all("Station")):
        g = Geometry.from_wkt(st["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#ef4444", s=28, zorder=5, label="水质监测站" if idx == 0 else "")

    ax.set_title("湖泊水环境监测对象与站点空间分布图 (MiniDB)")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower right")

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 湖泊监测地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_lake_db(reset=True)
    print("✅ 湖泊水环境 MiniDB 初始化完成！共 10 张表：")
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_lake_map(db, os.path.join(DATA_DIR, "lake_map.png"))

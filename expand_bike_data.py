"""
expand_bike_data.py —— 在不改动表结构（不加字段）的前提下，为校园共享单车库追加数据

做法：
1. 直接打开 bike_app/bike_data 已有的 MiniDB 库（表结构与主键保持不变）；
2. 沿用原有主键区间继续编号（campus 1001+ / spot 2001+ / bike 3001+ / user 4001+ ...）；
3. 只为已有列填值，外键全部指向真实存在的主/从记录，坐标落在对应校区面内；
4. 追加完成后自动重建有序索引与散列索引，并输出总量与一致性自检结果。

运行：python expand_bike_data.py
"""

import math
import os
import random
import sys
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from minidb import Database

DATA_DIR = os.path.join(BASE_DIR, "bike_app", "bike_data")
SEED = 20261227

# 目标记录数（总量落在 1000-1500 区间）
TARGET = {
    "campus": 2,
    "spot": 40,
    "bike": 180,
    "app_user": 200,
    "realname_auth": 190,
    "ride_order": 520,
    "staff": 12,
    "favorite": 60,
    "maintenance": 45,
    "charge": 12,
}

# 校区面范围（与 init_bike_data.py 中的 POLYGON 保持一致）
CAMPUS_BOUNDS = {
    1001: (114.3550, 30.5200, 114.3700, 30.5350),
    1002: (114.3750, 30.5150, 114.3850, 30.5250),
}

random.seed(SEED)


# ---------------------------------------------------------------- 基础工具
def haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def point_wkt(x, y):
    return f"POINT({x:.6f} {y:.6f})"


def parse_point(wkt):
    inner = wkt[wkt.index("(") + 1: wkt.index(")")]
    x, y = inner.split()
    return float(x), float(y)


def rand_point(campus_id, margin=0.0008):
    x0, y0, x1, y1 = CAMPUS_BOUNDS[campus_id]
    return (
        round(random.uniform(x0 + margin, x1 - margin), 6),
        round(random.uniform(y0 + margin, y1 - margin), 6),
    )


def near_point(px, py, radius=0.00025):
    return round(px + random.uniform(-radius, radius), 6), round(py + random.uniform(-radius, radius), 6)


def rand_date(start, end):
    delta = (end - start).days
    return (start + timedelta(days=random.randint(0, delta))).strftime("%Y-%m-%d")


def build_track(p1, p2):
    """由起点、终点生成一条带轻微弯曲的骑行轨迹（线要素）"""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1e-9
    nx, ny = -dy / length, dx / length
    pts = [(x1, y1)]
    for t, factor in ((0.35, 0.6), (0.7, 0.4)):
        bend = random.uniform(0.15, 0.55) * length * factor
        pts.append((x1 + dx * t + nx * bend, y1 + dy * t + ny * bend))
    pts.append((x2, y2))
    return "LINESTRING(" + ", ".join(f"{x:.6f} {y:.6f}" for x, y in pts) + ")"


# ---------------------------------------------------------------- 造数素材
SURNAMES = list("王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许邓冯韩曹曾彭萧蔡潘田董袁于余叶蒋杜苏魏程吕丁沈任姚卢傅钟")
GIVEN = ["子涵", "雨桐", "浩然", "思远", "嘉怡", "雅雯", "宇轩", "梓萱", "俊杰", "一鸣",
         "欣怡", "诗涵", "明轩", "泽宇", "语彤", "佳琪", "天佑", "邵华", "志强", "文博",
         "春燕", "晓东", "慧敏", "国强", "琳琳", "海洋", "梦洁", "长江", "雪怡", "家豪"]

FACILITIES_MAIN = ["图书馆", "一号教学楼", "二号教学楼", "三号教学楼", "四号教学楼", "实验楼",
                   "学生食堂", "体育馆", "研究生公寓", "大学生活动中心", "行政楼", "机械楼",
                   "材料楼", "信息楼", "资环楼", "南湖广场", "校医院", "快递中心", "创业楼",
                   "留学生公寓", "地下车库", "西门", "东门", "北门", "南门"]
FACILITIES_EAST = ["东区食堂", "东区教学楼", "东区宿舍", "东区体育馆", "东区实验中心",
                   "东区图书馆", "东区超市", "东区南门", "东区北门"]
SUFFIXES = ["东侧", "西侧", "南侧", "北侧", "北门", "南门", "旁", "停车场旁"]

MAINT_TYPES = ["刹车失灵", "更换轮胎", "链条上油", "车锁故障", "电池更换", "车架校正",
               "座椅松动", "踏板更换", "车铃损坏", "轮毂变形"]


def build_spot_rows(db, spots, campuses):
    """补充停车点：主校区 30 个、东校区 10 个"""
    existing_ids = {s["spot_id"] for s in spots}
    used_names = {s["spot_name"] for s in spots}
    coords = [parse_point(s["geom"]) for s in spots]
    target = {1001: 30, 1002: 10}
    current = {cid: sum(1 for s in spots if s["campus_id"] == cid) for cid in target}

    next_id = max(existing_ids) + 1
    rows = []
    for cid in (1001, 1002):
        pool = FACILITIES_MAIN if cid == 1001 else FACILITIES_EAST
        need = target[cid] - current[cid]
        tries = 0
        while need > 0 and tries < 4000:
            tries += 1
            px, py = rand_point(cid)
            if any(abs(px - x) < 0.0006 and abs(py - y) < 0.0006 for x, y in coords):
                continue
            name = f"{random.choice(pool)}{random.choice(SUFFIXES)}停车点"
            if name in used_names:
                continue
            used_names.add(name)
            coords.append((px, py))
            rows.append({
                "spot_id": next_id,
                "spot_name": name,
                "capacity": random.choice([15, 20, 24, 25, 28, 30, 32, 35, 40, 45, 50, 60]),
                "status": random.choices(["正常", "维护中", "停用"], weights=[90, 7, 3])[0],
                "has_charger": random.choices(["Y", "N"], weights=[45, 55])[0],
                "build_date": rand_date(datetime(2023, 9, 1), datetime(2026, 8, 31)),
                "campus_id": cid,
                "geom": point_wkt(px, py),
            })
            next_id += 1
            need -= 1
        if need > 0:
            raise RuntimeError(f"校区 {cid} 停车点生成不足，剩余 {need}")
    db.insert_many("spot", rows)
    return rows


def build_bike_rows(db, bikes, all_spots):
    """补充单车"""
    start_id = max(b["bike_id"] for b in bikes) + 1
    rows = []
    for bid in range(start_id, start_id + TARGET["bike"] - len(bikes)):
        spot = random.choice(all_spots)
        px, py = parse_point(spot["geom"])
        bx, by = near_point(px, py)
        bike_type = random.choices(["普通", "电助力"], weights=[65, 35])[0]
        status = random.choices(["可用", "骑行中", "维修"], weights=[84, 13, 3])[0]
        battery = random.randint(25, 100) if bike_type == "电助力" else None
        rows.append({
            "bike_id": bid,
            "bike_no": f"BK-{bid - 3000:04d}",
            "bike_type": bike_type,
            "status": status,
            "battery": battery,
            "purchase_date": rand_date(datetime(2024, 9, 1), datetime(2026, 9, 30)),
            "spot_id": spot["spot_id"],
            "geom": point_wkt(bx, by),
        })
    db.insert_many("bike", rows)
    return rows


def build_user_rows(db, users):
    """补充用户"""
    start_id = max(u["user_id"] for u in users) + 1
    rows = []
    names = {u["user_name"] for u in users}
    for uid in range(start_id, start_id + TARGET["app_user"] - len(users)):
        while True:
            nm = random.choice(SURNAMES) + random.choice(GIVEN)
            if nm not in names:
                names.add(nm)
                break
        px, py = rand_point(random.choice([1001, 1002]))
        rows.append({
            "user_id": uid,
            "user_name": nm,
            "phone": f"1{random.choice('3578')}{random.randint(0, 9)}{random.randint(10000000, 99999999)}",
            "reg_date": rand_date(datetime(2024, 9, 1), datetime(2026, 12, 20)),
            "credit": random.choices([100, 98, 95, 90, 85, 80], weights=[35, 20, 15, 12, 10, 8])[0],
            "geom": point_wkt(px, py),
        })
    db.insert_many("app_user", rows)
    return rows


def build_auth_rows(db, auths, all_users):
    """补充实名认证：与用户一对一，留少量新注册用户未认证"""
    verified = {a["user_id"] for a in auths}
    candidates = [u for u in all_users if u["user_id"] not in verified]
    need = TARGET["realname_auth"] - len(auths)
    picked = candidates[:need]
    rows = []
    seq = 1000
    for u in picked:
        reg = datetime.strptime(u["reg_date"], "%Y-%m-%d")
        vt = reg + timedelta(days=random.randint(0, 5))
        if vt > datetime(2026, 12, 27):
            vt = datetime(2026, 12, 26)
        seq += random.randint(1, 7)
        birth = reg - timedelta(days=random.randint(6800, 7900))
        id_card = f"420111{birth.strftime('%Y%m%d')}{seq % 10000:04d}"
        rows.append({
            "id_card": id_card,
            "real_name": u["user_name"],
            "verify_time": vt.strftime("%Y-%m-%d"),
            "verify_status": random.choices(["已认证", "审核中"], weights=[96, 4])[0],
            "user_id": u["user_id"],
        })
    db.insert_many("realname_auth", rows)
    return rows


def build_order_rows(db, orders, all_users, all_bikes, all_spots):
    """补充骑行订单：起点终点均为真实停车点，距离与轨迹一致"""
    spot_xy = {s["spot_id"]: parse_point(s["geom"]) for s in all_spots}
    start_id = max(o["order_id"] for o in orders) + 1
    need = TARGET["ride_order"] - len(orders)
    ongoing = 5  # 末尾保留几单进行中的
    rows = []
    for oid in range(start_id, start_id + need):
        if oid >= start_id + need - ongoing:
            u = random.choice(all_users)
            b = random.choice([x for x in all_bikes if x["status"] != "维修"] or all_bikes)
            s = random.choice(all_spots)
            st = datetime(2026, 12, 27, random.randint(8, 11), random.choice([0, 10, 15, 20, 25, 30, 40, 45, 50]))
            rows.append({
                "order_id": oid, "user_id": u["user_id"], "bike_id": b["bike_id"],
                "start_spot_id": s["spot_id"], "end_spot_id": None,
                "start_time": st.strftime("%Y-%m-%d %H:%M:%S"), "end_time": None,
                "distance": None, "fee": None, "track": None,
            })
            continue

        s1, s2 = random.sample(all_spots, 2)
        p1, p2 = spot_xy[s1["spot_id"]], spot_xy[s2["spot_id"]]
        minutes = random.choices([5, 8, 10, 12, 15, 18, 20, 25, 30, 38], weights=[10, 14, 16, 16, 14, 10, 8, 6, 4, 2])[0]
        day = rand_date(datetime(2026, 9, 1), datetime(2026, 12, 26))
        hour = random.choices([7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 18, 19, 20, 21],
                              weights=[10, 14, 9, 6, 8, 12, 9, 6, 6, 12, 14, 8, 5, 3])[0]
        st = datetime.strptime(day, "%Y-%m-%d").replace(hour=hour, minute=random.randint(0, 59))
        et = st + timedelta(minutes=minutes)
        dist = round(haversine_km(p1[0], p1[1], p2[0], p2[1]) * random.uniform(1.05, 1.25), 1)
        fee = round(1.0 + 0.5 * math.ceil(max(0, minutes - 10) / 10), 1)
        u = random.choice(all_users)
        # 少量历史订单落在现已报修的车子上，便于演示"骑过之后才进维修"的业务过程
        b = random.choice(all_bikes) if random.random() < 0.08 else random.choice(
            [x for x in all_bikes if x["status"] != "维修"] or all_bikes)
        rows.append({
            "order_id": oid, "user_id": u["user_id"], "bike_id": b["bike_id"],
            "start_spot_id": s1["spot_id"], "end_spot_id": s2["spot_id"],
            "start_time": st.strftime("%Y-%m-%d %H:%M:%S"),
            "end_time": et.strftime("%Y-%m-%d %H:%M:%S"),
            "distance": dist, "fee": fee, "track": build_track(p1, p2),
        })
    db.insert_many("ride_order", rows)
    return rows


def build_staff_rows(db, staffs):
    start_id = max(s["staff_id"] for s in staffs) + 1
    names = {s["staff_name"] for s in staffs}
    posts = ["调度员", "维修工", "巡检员"]
    rows = []
    for sid in range(start_id, start_id + TARGET["staff"] - len(staffs)):
        while True:
            nm = random.choice(SURNAMES) + "师傅"
            if nm not in names:
                names.add(nm)
                break
        rows.append({
            "staff_id": sid,
            "staff_name": nm,
            "phone": f"139{random.randint(10000000, 99999999)}",
            "post": random.choices(posts, weights=[40, 35, 25])[0],
            "on_job": random.choices(["Y", "N"], weights=[93, 7])[0],
        })
    db.insert_many("staff", rows)
    return rows


def build_charge_rows(db, charges, all_staff, campuses):
    pairs = {(c["staff_id"], c["campus_id"]) for c in charges}
    start_id = max(c["charge_id"] for c in charges) + 1
    need = TARGET["charge"] - len(charges)
    rows = []
    cid = start_id
    attempts = 0
    while len(rows) < need and attempts < 500:
        attempts += 1
        st = random.choice(all_staff)
        cp = random.choice(campuses)
        key = (st["staff_id"], cp["campus_id"])
        if key in pairs:
            continue
        pairs.add(key)
        rows.append({
            "charge_id": cid,
            "staff_id": st["staff_id"],
            "campus_id": cp["campus_id"],
            "start_date": rand_date(datetime(2025, 9, 1), datetime(2026, 6, 30)),
        })
        cid += 1
    db.insert_many("charge", rows)
    return rows


def build_favorite_rows(db, favs, all_users, all_spots):
    pairs = {(f["user_id"], f["spot_id"]) for f in favs}
    start_id = max(f["fav_id"] for f in favs) + 1
    need = TARGET["favorite"] - len(favs)
    rows = []
    fid = start_id
    attempts = 0
    while len(rows) < need and attempts < 8000:
        attempts += 1
        u = random.choice(all_users)
        s = random.choice(all_spots)
        key = (u["user_id"], s["spot_id"])
        if key in pairs:
            continue
        pairs.add(key)
        rows.append({"fav_id": fid, "user_id": u["user_id"], "spot_id": s["spot_id"],
                     "fav_time": rand_date(datetime(2025, 9, 5), datetime(2026, 12, 25))})
        fid += 1
    db.insert_many("favorite", rows)
    return rows


def build_maintenance_rows(db, maints, all_staff, all_bikes):
    repair_staff = [s for s in all_staff if s["post"] == "维修工"] or all_staff
    start_id = max(m["maint_id"] for m in maints) + 1
    need = TARGET["maintenance"] - len(maints)
    rows = []
    mid = start_id
    # 先给处于"维修"状态的车各补一条记录
    in_repair = [b for b in all_bikes if b["status"] == "维修"]
    random.shuffle(in_repair)
    for b in in_repair:
        if len(rows) >= need:
            break
        rows.append({
            "maint_id": mid,
            "staff_id": random.choice(repair_staff)["staff_id"],
            "bike_id": b["bike_id"],
            "m_date": rand_date(datetime(2026, 9, 1), datetime(2026, 12, 26)),
            "m_type": random.choice(MAINT_TYPES),
            "cost": round(random.choice([10, 15, 25, 35, 45, 60, 80, 95, 120, 160]) + random.uniform(0, 5), 1),
        })
        mid += 1
    while len(rows) < need:
        rows.append({
            "maint_id": mid,
            "staff_id": random.choice(repair_staff)["staff_id"],
            "bike_id": random.choice(all_bikes)["bike_id"],
            "m_date": rand_date(datetime(2026, 1, 5), datetime(2026, 12, 26)),
            "m_type": random.choice(MAINT_TYPES),
            "cost": round(random.choice([10, 15, 25, 35, 45, 60, 80, 95, 120, 160]) + random.uniform(0, 5), 1),
        })
        mid += 1
    db.insert_many("maintenance", rows)
    return rows


# ---------------------------------------------------------------- 一致性自检
def check(db):
    counts = {t: len(db.select_all(t)) for t in db.tables}
    users = {u["user_id"] for u in db.select_all("app_user")}
    bikes = {b["bike_id"] for b in db.select_all("bike")}
    spots = {s["spot_id"]: s for s in db.select_all("spot")}
    campuses = {c["campus_id"]: c for c in db.select_all("campus")}
    staffs = {s["staff_id"] for s in db.select_all("staff")}

    problems = []
    for s in spots.values():
        if s["campus_id"] not in campuses:
            problems.append(f"spot {s['spot_id']} 校区外键失效")
        x0, y0, x1, y1 = CAMPUS_BOUNDS.get(s["campus_id"], (0, 0, 0, 0))
        px, py = parse_point(s["geom"])
        if not (x0 <= px <= x1 and y0 <= py <= y1):
            problems.append(f"spot {s['spot_id']} 坐标落在校区面外")
    for b in db.select_all("bike"):
        if b["spot_id"] not in spots:
            problems.append(f"bike {b['bike_id']} 停车点外键失效")
        if b["bike_type"] == "普通" and b["battery"] is not None:
            problems.append(f"bike {b['bike_id']} 普通车不应有电量")
    for o in db.select_all("ride_order"):
        if o["user_id"] not in users or o["bike_id"] not in bikes:
            problems.append(f"order {o['order_id']} 用户/车辆外键失效")
        if o["start_spot_id"] not in spots:
            problems.append(f"order {o['order_id']} 起点外键失效")
        if o["end_spot_id"] is not None and o["end_spot_id"] not in spots:
            problems.append(f"order {o['order_id']} 终点外键失效")
    for a in db.select_all("realname_auth"):
        if a["user_id"] not in users:
            problems.append(f"auth {a['id_card']} 用户外键失效")
    for c in db.select_all("charge"):
        if c["staff_id"] not in staffs or c["campus_id"] not in campuses:
            problems.append(f"charge {c['charge_id']} 外键失效")
    for m in db.select_all("maintenance"):
        if m["staff_id"] not in staffs or m["bike_id"] not in bikes:
            problems.append(f"maintenance {m['maint_id']} 外键失效")
    for f in db.select_all("favorite"):
        if f["user_id"] not in users or f["spot_id"] not in spots:
            problems.append(f"favorite {f['fav_id']} 外键失效")

    auth_users = [a["user_id"] for a in db.select_all("realname_auth")]
    if len(auth_users) != len(set(auth_users)):
        problems.append("realname_auth 存在一个用户多条认证记录（违反 1:1）")
    for t, pk in (("app_user", "user_id"), ("bike", "bike_id"), ("spot", "spot_id"),
                  ("ride_order", "order_id"), ("realname_auth", "id_card"),
                  ("staff", "staff_id"), ("favorite", "fav_id"),
                  ("maintenance", "maint_id"), ("charge", "charge_id"), ("campus", "campus_id")):
        vals = [r[pk] for r in db.select_all(t)]
        if len(vals) != len(set(vals)):
            problems.append(f"{t} 主键重复")

    total = sum(counts.values())
    return counts, total, problems


def main():
    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")
    if len(db.select_all("bike")) >= TARGET["bike"]:
        print("数据库已完成扩容，无需重复追加。")
    else:
        spots = db.select_all("spot")
        campuses = db.select_all("campus")
        bikes = db.select_all("bike")
        users = db.select_all("app_user")
        auths = db.select_all("realname_auth")
        orders = db.select_all("ride_order")
        staffs = db.select_all("staff")
        favs = db.select_all("favorite")
        maints = db.select_all("maintenance")
        charges = db.select_all("charge")

        print("正在追加数据……")
        build_spot_rows(db, spots, campuses)
        all_spots = db.select_all("spot")
        build_bike_rows(db, bikes, all_spots)
        all_bikes = db.select_all("bike")
        build_user_rows(db, users)
        all_users = db.select_all("app_user")
        build_auth_rows(db, auths, all_users)
        build_staff_rows(db, staffs)
        all_staff = db.select_all("staff")
        build_order_rows(db, orders, all_users, all_bikes, all_spots)
        build_favorite_rows(db, favs, all_users, all_spots)
        build_maintenance_rows(db, maints, all_staff, all_bikes)
        build_charge_rows(db, charges, all_staff, campuses)

    counts, total, problems = check(db)
    print("\n=== 各表记录数 ===")
    for name, value in counts.items():
        print(f"  {name:<16}{value:>6}")
    print(f"  {'合计':<15}{total:>6}")
    print("\n=== 一致性自检 ===")
    print("  通过：主键唯一、外键均有效、校区面内、1:1 与 1:N 关系正常" if not problems else "\n".join("  × " + p for p in problems))
    if not 1000 <= total <= 1500:
        print(f"  ! 总量 {total} 超出 1000-1500 目标区间")


if __name__ == "__main__":
    main()

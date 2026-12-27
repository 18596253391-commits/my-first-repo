"""
check_bike_data.py —— 扩容数据集一致性自检

不新增任何表与字段，只在已生成的 bike_data 上做完整性校验，输出一张检查表：
1. 每张表主键是否唯一；
2. 外键是否都能在主表中找到（spot→campus、bike→spot、订单/收藏/维修→用户·单车·停车点·人员）；
3. realname_auth 与 app_user 是否严格 1:1；
4. 空间合理性：停车点是否落在所属校区面内、单车坐标是否落在某个校区内；
5. 业务状态：骑行中单车与未结束订单是否一一对应，已完成订单的里程/费用/轨迹是否齐全。

用法：python bike_app/check_bike_data.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from init_bike_data import DATA_DIR  # noqa: E402  （同时完成 minidb 路径挂载）

from minidb import Database  # noqa: E402
from minidb.spatial import Geometry  # noqa: E402

PASS, FAIL = "通过", "不通过"
results = []


def add(name, ok, detail=""):
    results.append((name, PASS if ok else FAIL, detail))


def unique(rows, key):
    values = [r.get(key) for r in rows]
    return len(values) == len(set(values))


def main():
    db = Database(DATA_DIR)
    campus = db.select_all("campus")
    spot = db.select_all("spot")
    bike = db.select_all("bike")
    user = db.select_all("app_user")
    auth = db.select_all("realname_auth")
    order = db.select_all("ride_order")
    staff = db.select_all("staff")
    fav = db.select_all("favorite")
    maint = db.select_all("maintenance")
    charge = db.select_all("charge")

    tables = {
        "campus": (campus, "campus_id"), "spot": (spot, "spot_id"), "bike": (bike, "bike_id"),
        "app_user": (user, "user_id"), "realname_auth": (auth, "id_card"), "ride_order": (order, "order_id"),
        "staff": (staff, "staff_id"), "favorite": (fav, "fav_id"), "maintenance": (maint, "maint_id"),
        "charge": (charge, "charge_id"),
    }
    for name, (rows, pk) in tables.items():
        add(f"{name} 主键唯一", unique(rows, pk), f"{len(rows)} 条 / 主键 {pk}")

    campus_ids = {c["campus_id"] for c in campus}
    spot_ids = {s["spot_id"] for s in spot}
    bike_ids = {b["bike_id"] for b in bike}
    user_ids = {u["user_id"] for u in user}
    staff_ids = {s["staff_id"] for s in staff}

    add("spot.campus_id → campus", all(s["campus_id"] in campus_ids for s in spot))
    add("bike.spot_id → spot（可为空）", all(b["spot_id"] is None or b["spot_id"] in spot_ids for b in bike))
    add("ride_order.user_id → app_user", all(o["user_id"] in user_ids for o in order))
    add("ride_order.bike_id → bike", all(o["bike_id"] in bike_ids for o in order))
    add("ride_order 停车点 → spot",
        all(o["start_spot_id"] in spot_ids and (o["end_spot_id"] is None or o["end_spot_id"] in spot_ids) for o in order))
    add("favorite → app_user / spot",
        all(f["user_id"] in user_ids and f["spot_id"] in spot_ids for f in fav))
    add("maintenance → staff / bike",
        all(m["staff_id"] in staff_ids and m["bike_id"] in bike_ids for m in maint))
    add("charge → staff / campus",
        all(c["staff_id"] in staff_ids and c["campus_id"] in campus_ids for c in charge))

    auth_users = [a["user_id"] for a in auth]
    add("realname_auth 与 app_user 严格 1:1",
        len(auth_users) == len(set(auth_users)) and set(auth_users) <= user_ids,
        f"已实名 {len(auth_users)} / 用户 {len(user_ids)}")

    # 空间合理性：停车点在所属校区面内，单车坐标落在某个校区面内
    polygons = {c["campus_id"]: Geometry.from_wkt(c["geom"]).coords for c in campus}
    bad_spot = [s["spot_id"] for s in spot
                if not db.spatial_engine.point_in_polygon(Geometry.from_wkt(s["geom"]).coords[0],
                                                          polygons[s["campus_id"]])]
    add("停车点位于所属校区面内", not bad_spot, f"越界 {len(bad_spot)} 个")

    bad_bike = [b["bike_id"] for b in bike
                if not any(db.spatial_engine.point_in_polygon(Geometry.from_wkt(b["geom"]).coords[0], poly)
                           for poly in polygons.values())]
    add("单车坐标位于校区范围内", not bad_bike, f"越界 {len(bad_bike)} 辆")

    # 业务状态：骑行中 ↔ 未结束订单 一一对应
    riding_ids = {b["bike_id"] for b in bike if b["status"] == "骑行中"}
    open_orders = [o for o in order if o["end_time"] is None]
    add("骑行中单车 = 未结束订单", {o["bike_id"] for o in open_orders} == riding_ids,
        f"骑行中 {len(riding_ids)} 辆 / 未结束订单 {len(open_orders)} 条")
    add("未结束订单里程费用为空",
        all(o["distance"] is None and o["fee"] is None and o["track"] is None for o in open_orders))

    closed = [o for o in order if o["end_time"] is not None]
    add("已完成订单里程 0.3~8 km", all(0.3 <= o["distance"] <= 8 for o in closed),
        f"{len(closed)} 条，最长 {max(o['distance'] for o in closed)} km")
    add("已完成订单费用 ≥ 1 元", all(o["fee"] >= 1.0 for o in closed))
    add("已完成订单含轨迹", all(o["track"] and o["track"].startswith("LINESTRING") for o in closed))
    add("订单时间先后正确", all(o["end_time"] > o["start_time"] for o in closed))

    # 状态分布与视图
    dist = {s: sum(1 for b in bike if b["status"] == s) for s in ("可用", "骑行中", "维修")}
    add("单车状态分布", True, f"可用 {dist['可用']} / 骑行中 {dist['骑行中']} / 维修 {dist['维修']}")
    add("视图 v_available_bikes", len(db.query_view("v_available_bikes")) == dist["可用"])
    high = [b for b in bike if b["battery"] is not None and b["battery"] >= 70]
    add("视图 v_high_battery_ebikes", len(db.query_view("v_high_battery_ebikes")) == len(high),
        f"{len(high)} 辆高电量电助力车")

    width = max(len(r[0]) for r in results)
    print(f"{'检查项'.ljust(width)}  结果    说明")
    print("-" * (width + 30))
    for name, ok, detail in results:
        print(f"{name.ljust(width)}  {ok}    {detail}")

    failed = [r[0] for r in results if r[1] == FAIL]
    print("-" * (width + 30))
    if failed:
        print(f"❌ 共 {len(failed)} 项未通过：{'、'.join(failed)}")
        return 1
    print(f"✅ 全部 {len(results)} 项检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

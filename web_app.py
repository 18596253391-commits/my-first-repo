r"""
web_app.py —— MiniDB 现代网页版空间数据库管理系统（Flask）

运行方式：
    cd C:\Users\86185\.gemini\antigravity\scratch\minidb_project
    python web_app.py

然后在浏览器打开：http://127.0.0.1:5000
（支持左上角一键切换 4 位同学的独立系统，也可通过 ?app=logistics / bike / lake / park 直接进入指定系统）
"""

import os
import time
from typing import Any, Dict

import matplotlib
matplotlib.use("Agg")

from flask import Flask, jsonify, render_template, request, send_file

from bike_app.init_bike_data import DATA_DIR as BIKE_DIR, init_bike_db, render_bike_map
from lake_app.init_lake_data import DATA_DIR as LAKE_DIR, init_lake_db, render_lake_map
from logistics_app.init_logistics_data import DATA_DIR as LOGISTICS_DIR, init_logistics_db, render_combined_map
from minidb import Database
from minidb.arcgis_tools import run_arcgis_tool
from minidb.beautify_data import beautify_system
from minidb.enrich_data import enrich_system
from minidb.spatial import Geometry, SpatialEngine
from minidb.sql_parser import execute_sql
from park_app.init_park_data import DATA_DIR as PARK_DIR, init_park_db, render_park_map
from scenic_app.init_scenic_data import DATA_DIR as SCENIC_DIR, init_scenic_db, render_scenic_map

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

# 四个业务系统的统一配置（“头和尾不一样，中间共用同一个 minidb”）
SYSTEMS: Dict[str, Dict[str, Any]] = {
    "logistics": {
        "name": "城市物流网点与配送路径空间管理系统",
        "short": "城市物流",
        "accent": "#4f46e5",
        "data_dir": LOGISTICS_DIR,
        "init_fn": init_logistics_db,
        "map_fn": render_combined_map,
        "map_file": "logistics_map.png",
        "default_table": "orders",
        "index_demo": {"table": "orders", "key1": "1003", "key2": "1006"},
        "spatial_demo": {"table": "orders", "x": 120.125, "y": 30.262, "r": 2500, "is_meters": True, "poly_table": "zones", "poly_pk": 1, "poly_label": "城西高新片区内订单"},
        "presets": [
            {"id": "join_hash", "label": "订单与网点分布"},
            {"id": "join_nl", "label": "配送员与车辆匹配"},
            {"id": "subquery", "label": "重货(≥10kg)承接网点"},
            {"id": "view", "label": "大件订单专题"},
        ],
    },
    "bike": {
        "name": "校园共享单车空间管理系统",
        "short": "共享单车",
        "accent": "#059669",
        "data_dir": BIKE_DIR,
        "init_fn": init_bike_db,
        "map_fn": render_bike_map,
        "map_file": "bike_map.png",
        "default_table": "bike",
        "index_demo": {"table": "bike", "key1": "3003", "key2": "3008"},
        "spatial_demo": {"table": "bike", "x": 114.3620, "y": 30.5270, "r": 500, "is_meters": True, "poly_table": "campus", "poly_pk": 1001, "poly_label": "主校区内所有停车点"},
        "presets": [
            {"id": "join_hash", "label": "单车与停车点分布"},
            {"id": "join_nl", "label": "骑行订单与用户明细"},
            {"id": "subquery", "label": "含电助力车的停车点"},
            {"id": "view", "label": "当前可用单车"},
        ],
    },
    "lake": {
        "name": "湖泊水环境监测信息管理系统",
        "short": "湖泊监测",
        "accent": "#0284c7",
        "data_dir": LAKE_DIR,
        "init_fn": init_lake_db,
        "map_fn": render_lake_map,
        "map_file": "lake_map.png",
        "default_table": "Lake",
        "index_demo": {"table": "WaterRecord", "key1": "WR0010", "key2": "WR0018"},
        "spatial_demo": {"table": "Station", "x": 114.385, "y": 30.555, "r": 8000, "is_meters": True, "poly_table": "Lake", "poly_pk": "L001", "poly_label": "东湖水域内监测站"},
        "presets": [
            {"id": "join_hash", "label": "监测站与湖泊分布"},
            {"id": "join_nl", "label": "监测报告与任务明细"},
            {"id": "subquery", "label": "水质异常监测站点"},
            {"id": "view", "label": "需关注水质记录"},
        ],
    },
    "park": {
        "name": "公园绿地管理信息系统",
        "short": "公园绿地",
        "accent": "#16a34a",
        "data_dir": PARK_DIR,
        "init_fn": init_park_db,
        "map_fn": render_park_map,
        "map_file": "park_map.png",
        "default_table": "green_plot",
        "index_demo": {"table": "green_plot", "key1": "G02", "key2": "G06"},
        "spatial_demo": {"table": "green_plot", "x": 114.3065, "y": 30.5065, "r": 600, "is_meters": True, "poly_table": "bbox", "poly_pk": "", "poly_label": "洪山公园范围拉框查绿地"},
        "presets": [
            {"id": "join_hash", "label": "绿地与所属公园"},
            {"id": "join_nl", "label": "养护记录与负责人"},
            {"id": "subquery", "label": "存在缺水植物的绿地"},
            {"id": "view", "label": "乔木林专题"},
        ],
    },
    "scenic": {
        "name": "景区智慧导览信息系统",
        "short": "景区导览",
        "accent": "#d97706",
        "data_dir": SCENIC_DIR,
        "init_fn": init_scenic_db,
        "map_fn": render_scenic_map,
        "map_file": "scenic_map.png",
        "default_table": "Spot",
        "index_demo": {"table": "Spot", "key1": "S002", "key2": "S006"},
        "spatial_demo": {"table": "Spot", "x": 114.3850, "y": 30.5600, "r": 3000, "is_meters": True, "poly_table": "ScenicArea", "poly_pk": "A01", "poly_label": "东湖风景区内景点"},
        "presets": [
            {"id": "join_hash", "label": "景点与所属景区"},
            {"id": "join_nl", "label": "景区与管理员信息"},
            {"id": "subquery", "label": "高分(≥4.8)推荐景点"},
            {"id": "view", "label": "开放中服务设施"},
        ],
    },
}


DB_CACHE: Dict[str, Database] = {}


def get_db(sys_key: str) -> Database:
    if sys_key in DB_CACHE:
        return DB_CACHE[sys_key]
    cfg = SYSTEMS[sys_key]
    data_dir = cfg["data_dir"]
    if not os.path.exists(data_dir) or not any(f.endswith(".schema.json") for f in os.listdir(data_dir)):
        db = cfg["init_fn"](reset=True)
    else:
        db = Database(data_dir, sort_type="quick", locate_type="binary")
    DB_CACHE[sys_key] = db
    return db


def parse_value(raw: Any):
    if not isinstance(raw, str):
        return raw
    s = raw.strip()
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/systems")
def api_systems():
    out = {}
    for k, v in SYSTEMS.items():
        out[k] = {
            "name": v["name"],
            "short": v["short"],
            "accent": v["accent"],
            "default_table": v["default_table"],
            "index_demo": v["index_demo"],
            "spatial_demo": v["spatial_demo"],
            "presets": v["presets"],
        }
    return jsonify(out)


@app.route("/api/<sys_key>/meta")
def api_meta(sys_key: str):
    db = get_db(sys_key)
    tables_meta = []
    total_rows = 0
    spatial_tables = 0
    for tname, st in db.tables.items():
        cnt = len(st.scan_all())
        total_rows += cnt
        if st.geom_col:
            spatial_tables += 1
        tables_meta.append(
            {
                "name": tname,
                "primary_key": st.primary_key,
                "columns": st.columns,
                "geom_col": st.geom_col,
                "count": cnt,
            }
        )
    return jsonify(
        {
            "table_count": len(tables_meta),
            "total_rows": total_rows,
            "spatial_tables": spatial_tables,
            "tables": tables_meta,
        }
    )


@app.route("/api/<sys_key>/table/<table_name>")
def api_table_rows(sys_key: str, table_name: str):
    db = get_db(sys_key)
    t0 = time.perf_counter()
    rows = db.select_all(table_name)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    st = db.tables[table_name]
    return jsonify(
        {
            "columns": st.columns,
            "primary_key": st.primary_key,
            "rows": rows[:300],
            "total": len(rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/table/<table_name>/query", methods=["POST"])
def api_table_unified_query(sys_key: str, table_name: str):
    """
    统一查询接口（融合数据表浏览、关键字过滤、主键等值/区间索引查询与 EXPLAIN 执行计划）
    支持输入格式：
    - 空字符串          -> 全表浏览
    - "1003..1006"      -> 自动识别为主键区间查询（走 .idx 二分范围定位）
    - 主键值 / strategy=hash|ordered -> 主键等值查询（默认走 .hidx O(1)）
    - 普通文本关键字    -> 全表关键字过滤（Seq Scan）
    """
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    q = str(body.get("q") or "").strip()
    strategy = body.get("strategy", "auto")

    pk_exact = None
    pk_range = None
    keyword = None

    if q:
        if ".." in q:
            parts = [p.strip() for p in q.split("..", 1)]
            if parts[0] and parts[1]:
                pk_range = (parse_value(parts[0]), parse_value(parts[1]))
            else:
                keyword = q
        elif strategy in ("hash", "ordered"):
            pk_exact = parse_value(q)
        else:
            # auto 或 seq 模式：若输入刚好匹配某条主键（或以 pk: 开头），走主键精准索引通道
            raw_pk = q[3:].strip() if q.lower().startswith("pk:") else q
            parsed = parse_value(raw_pk)
            if q.lower().startswith("pk:") or db._has_pk_fast(table_name, parsed):
                pk_exact = parsed
            else:
                keyword = q

    res = db.query_table(
        table_name,
        pk_exact=pk_exact,
        pk_range=pk_range,
        keyword=keyword,
        strategy=strategy,
    )
    pk_col = res["primary_key"]
    if pk_range is not None:
        v1, v2 = pk_range
        q1 = f"'{v1}'" if isinstance(v1, str) else str(v1)
        q2 = f"'{v2}'" if isinstance(v2, str) else str(v2)
        res["sql"] = f"SELECT * FROM {table_name} WHERE {pk_col} BETWEEN {q1} AND {q2};"
    elif pk_exact is not None:
        qv = f"'{pk_exact}'" if isinstance(pk_exact, str) else str(pk_exact)
        res["sql"] = f"SELECT * FROM {table_name} WHERE {pk_col} = {qv};"
    elif keyword:
        res["sql"] = f"SELECT * FROM {table_name} WHERE * LIKE '%{keyword}%';"
    else:
        res["sql"] = f"SELECT * FROM {table_name};"
    return jsonify(res)


@app.route("/api/<sys_key>/table/<table_name>/insert", methods=["POST"])
def api_insert(sys_key: str, table_name: str):
    db = get_db(sys_key)
    payload = request.get_json(force=True) or {}
    rec = {k: parse_value(v) for k, v in payload.items()}
    t0 = time.perf_counter()
    offset = db.insert(table_name, rec, auto_rebuild_index=True)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    cols_str = ", ".join(rec.keys())
    vals_str = ", ".join(f"'{v}'" if isinstance(v, str) else ("NULL" if v is None else str(v)) for v in rec.values())
    return jsonify(
        {
            "ok": True,
            "offset": offset,
            "cost_ms": cost_ms,
            "sql": f"INSERT INTO {table_name} ({cols_str}) VALUES ({vals_str});",
            "message": f"新增成功，已写入 {table_name}",
        }
    )


@app.route("/api/<sys_key>/table/<table_name>/delete", methods=["POST"])
def api_delete(sys_key: str, table_name: str):
    db = get_db(sys_key)
    payload = request.get_json(force=True) or {}
    pk_val = parse_value(payload.get("pk"))
    pk_col = db.tables[table_name].primary_key
    t0 = time.perf_counter()
    ok = db.delete(table_name, pk_val)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    qv = f"'{pk_val}'" if isinstance(pk_val, str) else str(pk_val)
    return jsonify(
        {
            "ok": ok,
            "cost_ms": cost_ms,
            "sql": f"DELETE FROM {table_name} WHERE {pk_col} = {qv};",
            "message": "已删除记录" if ok else "未找到该记录",
        }
    )


@app.route("/api/<sys_key>/table/<table_name>/update", methods=["POST"])
def api_update(sys_key: str, table_name: str):
    db = get_db(sys_key)
    payload = request.get_json(force=True) or {}
    pk_val = parse_value(payload.get("pk"))
    pk_col = db.tables[table_name].primary_key
    updates_raw = payload.get("updates") or {}
    updates = {k: parse_value(v) for k, v in updates_raw.items()}
    t0 = time.perf_counter()
    ok = db.update(table_name, pk_val, updates)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    set_str = ", ".join(
        f"{k} = " + (f"'{v}'" if isinstance(v, str) else ("NULL" if v is None else str(v)))
        for k, v in updates.items()
    )
    qv = f"'{pk_val}'" if isinstance(pk_val, str) else str(pk_val)
    return jsonify(
        {
            "ok": ok,
            "cost_ms": cost_ms,
            "sql": f"UPDATE {table_name} SET {set_str} WHERE {pk_col} = {qv};",
            "message": "已更新记录" if ok else "未找到该记录",
        }
    )


@app.route("/api/<sys_key>/tables/create", methods=["POST"])
def api_create_table(sys_key: str):
    """类 ArcGIS 目录树新建数据表/空间要素类"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = str(body.get("table_name") or "").strip()
    pk = str(body.get("primary_key") or "id").strip()
    geom_col = str(body.get("geom_col") or "").strip() or None
    raw_cols = body.get("columns") or []
    if isinstance(raw_cols, str):
        cols = [c.strip() for c in raw_cols.replace("，", ",").split(",") if c.strip()]
    else:
        cols = [str(c).strip() for c in raw_cols if str(c).strip()]
    if not tname:
        return jsonify({"error": "表名不能为空"}), 400
    if tname in db.tables:
        return jsonify({"error": f"数据表 '{tname}' 已存在"}), 400
    if pk not in cols:
        cols = [pk] + cols
    if geom_col and geom_col not in cols:
        cols.append(geom_col)

    t0 = time.perf_counter()
    db.create_table(tname, pk, cols, geom_col=geom_col)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    col_defs = ", ".join(
        f"{c} PRIMARY KEY" if c == pk else (f"{c} GEOMETRY" if c == geom_col else f"{c} TEXT")
        for c in cols
    )
    return jsonify(
        {
            "ok": True,
            "table_name": tname,
            "cost_ms": cost_ms,
            "sql": f"CREATE TABLE {tname} ({col_defs});",
            "message": f"已新建数据表 {tname}",
        }
    )


@app.route("/api/<sys_key>/tables/<table_name>/drop", methods=["POST"])
def api_drop_table(sys_key: str, table_name: str):
    """类 ArcGIS 目录树删除整张数据表"""
    db = get_db(sys_key)
    if len(db.tables) <= 1:
        return jsonify({"error": "当前数据库至少需保留 1 张数据表"}), 400
    t0 = time.perf_counter()
    db.drop_table(table_name)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "ok": True,
            "cost_ms": cost_ms,
            "sql": f"DROP TABLE {table_name};",
            "message": f"已删除数据表 {table_name}",
        }
    )


@app.route("/api/<sys_key>/tables/<table_name>/columns/add", methods=["POST"])
def api_add_column(sys_key: str, table_name: str):
    """类 ArcGIS 属性表新增字段"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    col_name = str(body.get("col_name") or "").strip()
    default_val = parse_value(body.get("default_val"))
    t0 = time.perf_counter()
    db.add_column(table_name, col_name, default_val=default_val)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    def_sql = "" if default_val is None else f" DEFAULT '{default_val}'" if isinstance(default_val, str) else f" DEFAULT {default_val}"
    return jsonify(
        {
            "ok": True,
            "cost_ms": cost_ms,
            "sql": f"ALTER TABLE {table_name} ADD COLUMN {col_name}{def_sql};",
            "message": f"已在 {table_name} 新增字段 {col_name}",
        }
    )


@app.route("/api/<sys_key>/tables/<table_name>/columns/drop", methods=["POST"])
def api_drop_column(sys_key: str, table_name: str):
    """类 ArcGIS 属性表删除字段"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    col_name = str(body.get("col_name") or "").strip()
    t0 = time.perf_counter()
    db.drop_column(table_name, col_name)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "ok": True,
            "cost_ms": cost_ms,
            "sql": f"ALTER TABLE {table_name} DROP COLUMN {col_name};",
            "message": f"已从 {table_name} 删除字段 {col_name}",
        }
    )


@app.route("/api/<sys_key>/reset", methods=["POST"])
def api_reset(sys_key: str):
    cfg = SYSTEMS[sys_key]
    db = cfg["init_fn"](reset=True)
    if sys_key == "logistics":
        enrich_system(sys_key, db)
    if sys_key in ("logistics", "bike", "park"):
        beautify_system(sys_key, db)
    DB_CACHE[sys_key] = db
    cfg["map_fn"](db, os.path.join(cfg["data_dir"], cfg["map_file"]))
    return jsonify({"ok": True, "message": "演示数据与索引已重置"})


@app.route("/api/<sys_key>/index_query", methods=["POST"])
def api_index_query(sys_key: str):
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    mode = body["mode"]  # ordered_single / ordered_range / hash
    k1 = parse_value(body.get("key1"))
    k2 = parse_value(body.get("key2"))

    t0 = time.perf_counter()
    if mode == "ordered_single":
        rec = db.find_by_pk_ordered(tname, k1)
        rows = [rec] if rec else []
        algo = "有序索引 · 二分查找 O(log n) + seek 读盘"
    elif mode == "ordered_range":
        rows = db.find_by_pk_range(tname, k1, k2)
        algo = "有序索引 · 双二分边界定位 O(log n) + 逐条 seek"
    elif mode == "hash":
        rows = db.find_by_pk_hash(tname, k1)
        algo = "散列索引 · 哈希分桶定位 O(1) + seek 读盘"
    else:
        return jsonify({"error": "未知模式"}), 400
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify({"rows": rows, "count": len(rows), "cost_ms": cost_ms, "algo": algo})


@app.route("/api/<sys_key>/table/<table_name>/distinct/<col_name>")
def api_distinct_values(sys_key: str, table_name: str, col_name: str):
    """返回指定字段的去重候选值（供跨表筛选输入框智能联想）"""
    db = get_db(sys_key)
    rows = db.select_all(table_name)
    seen = []
    seen_set = set()
    for r in rows:
        v = r.get(col_name)
        if v is None or v == "":
            continue
        s = str(v)
        if s not in seen_set:
            seen_set.add(s)
            seen.append(s)
            if len(seen) >= 40:
                break
    return jsonify({"values": seen})


@app.route("/api/<sys_key>/query/join", methods=["POST"])
def api_custom_join(sys_key: str):
    """自定义多表连接：支持用户自由选择两张表、连接字段及算法（Hash Join / Nested Loop Join）"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    t_a = body["table_a"]
    t_b = body["table_b"]
    c_a = body["col_a"]
    c_b = body["col_b"]
    method = body.get("method", "hash")
    if method not in ("hash", "nested_loop"):
        method = "hash"

    t0 = time.perf_counter()
    rows = db.join(t_a, t_b, c_a, c_b, method=method)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    method_tag = "HASH JOIN" if method == "hash" else "NESTED LOOP JOIN"
    sql = f"SELECT * FROM {t_a} JOIN {t_b} ON {t_a}.{c_a} = {t_b}.{c_b}; /* {method_tag} */"
    return jsonify({"rows": rows[:200], "count": len(rows), "cost_ms": cost_ms, "sql": sql, "method": method_tag})


@app.route("/api/<sys_key>/query/subquery", methods=["POST"])
def api_custom_subquery(sys_key: str):
    """自定义 IN / NOT IN 嵌套子查询：支持自由选择主表、子表、匹配列与过滤条件"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    outer_t = body["outer_table"]
    outer_c = body["outer_col"]
    inner_t = body["inner_table"]
    inner_c = body["inner_col"]
    where_c = str(body.get("where_col") or "").strip()
    where_op = str(body.get("where_op") or "=").strip()
    where_v_raw = str(body.get("where_val") or "").strip()
    negate = str(body.get("mode", "in")).lower() == "not_in"

    inner_where = None
    where_sql = ""
    if where_c and where_v_raw != "":
        val_cmp = parse_value(where_v_raw)

        def _pred(r):
            v = r.get(where_c)
            if v is None:
                return False
            if where_op == "CONTAINS":
                return where_v_raw.lower() in str(v).lower()
            if where_op == "=":
                return v == val_cmp or str(v) == where_v_raw
            if where_op == "!=":
                return v != val_cmp and str(v) != where_v_raw
            try:
                fv, fc = float(v), float(val_cmp)
                return (
                    (fv > fc) if where_op == ">" else
                    (fv >= fc) if where_op == ">=" else
                    (fv < fc) if where_op == "<" else
                    (fv <= fc)
                )
            except (ValueError, TypeError):
                return False

        inner_where = _pred
        op_sql = "LIKE" if where_op == "CONTAINS" else where_op
        val_sql = f"'%{where_v_raw}%'" if where_op == "CONTAINS" else (f"'{where_v_raw}'" if isinstance(val_cmp, str) else str(val_cmp))
        where_sql = f" WHERE {where_c} {op_sql} {val_sql}"

    t0 = time.perf_counter()
    rows = db.subquery_in(outer_t, outer_c, inner_t, inner_c, inner_where=inner_where, negate=negate)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    kw = "NOT IN" if negate else "IN"
    sql = f"SELECT * FROM {outer_t} WHERE {outer_c} {kw} (SELECT {inner_c} FROM {inner_t}{where_sql});"
    return jsonify({"rows": rows[:200], "count": len(rows), "cost_ms": cost_ms, "sql": sql})


@app.route("/api/<sys_key>/preset/<preset_id>")
def api_preset(sys_key: str, preset_id: str):
    db = get_db(sys_key)
    t0 = time.perf_counter()
    rows = []
    desc = ""

    if sys_key == "logistics":
        if preset_id == "join_hash":
            rows = db.join("orders", "stations", "station_id", "station_id", method="hash")
            desc = "SELECT * FROM orders JOIN stations ON orders.station_id = stations.station_id;"
        elif preset_id == "join_nl":
            rows = db.join("couriers", "vehicles", "courier_id", "courier_id", method="nested_loop")
            desc = "SELECT * FROM couriers JOIN vehicles ON couriers.courier_id = vehicles.courier_id;"
        elif preset_id == "subquery":
            rows = db.subquery_in("stations", "station_id", "orders", "station_id", inner_where=lambda r: r["weight_kg"] >= 10.0)
            desc = "SELECT * FROM stations WHERE station_id IN (SELECT station_id FROM orders WHERE weight_kg >= 10);"
        elif preset_id == "view":
            rows = db.query_view("v_heavy_orders")
            desc = "SELECT * FROM v_heavy_orders;"
    elif sys_key == "bike":
        if preset_id == "join_hash":
            rows = db.join("bike", "spot", "spot_id", "spot_id", method="hash")
            desc = "SELECT * FROM bike JOIN spot ON bike.spot_id = spot.spot_id;"
        elif preset_id == "join_nl":
            rows = db.join("ride_order", "app_user", "user_id", "user_id", method="nested_loop")
            desc = "SELECT * FROM ride_order JOIN app_user ON ride_order.user_id = app_user.user_id;"
        elif preset_id == "subquery":
            rows = db.subquery_in("spot", "spot_id", "bike", "spot_id", inner_where=lambda b: b["bike_type"] == "电助力")
            desc = "SELECT * FROM spot WHERE spot_id IN (SELECT spot_id FROM bike WHERE bike_type = '电助力');"
        elif preset_id == "view":
            rows = db.query_view("v_available_bikes")
            desc = "SELECT * FROM v_available_bikes;"
    elif sys_key == "lake":
        if preset_id == "join_hash":
            rows = db.join("Station", "Lake", "Lake_ID", "Lake_ID", method="hash")
            desc = "SELECT * FROM Station JOIN Lake ON Station.Lake_ID = Lake.Lake_ID;"
        elif preset_id == "join_nl":
            rows = db.join("Report", "Task", "Task_ID", "Task_ID", method="nested_loop")
            desc = "SELECT * FROM Report JOIN Task ON Report.Task_ID = Task.Task_ID;"
        elif preset_id == "subquery":
            rows = db.subquery_in("Station", "Station_ID", "WaterRecord", "Station_ID", inner_where=lambda r: r["Water_Quality_Status"] == "需关注")
            desc = "SELECT * FROM Station WHERE Station_ID IN (SELECT Station_ID FROM WaterRecord WHERE Water_Quality_Status = '需关注');"
        elif preset_id == "view":
            rows = db.query_view("v_alert_water_records")
            desc = "SELECT * FROM v_alert_water_records;"
    elif sys_key == "park":
        if preset_id == "join_hash":
            rows = db.join("green_plot", "park", "park_id", "park_id", method="hash")
            desc = "SELECT * FROM green_plot JOIN park ON green_plot.park_id = park.park_id;"
        elif preset_id == "join_nl":
            rows = db.join("maintenance", "staff", "staff_id", "staff_id", method="nested_loop")
            desc = "SELECT * FROM maintenance JOIN staff ON maintenance.staff_id = staff.staff_id;"
        elif preset_id == "subquery":
            rows = db.subquery_in("green_plot", "plot_id", "plant_record", "plot_id", inner_where=lambda r: r["status"] == "缺水")
            desc = "SELECT * FROM green_plot WHERE plot_id IN (SELECT plot_id FROM plant_record WHERE status = '缺水');"
        elif preset_id == "view":
            rows = db.query_view("arbor_view")
            desc = "SELECT * FROM arbor_view;"
    elif sys_key == "scenic":
        if preset_id == "join_hash":
            rows = db.join("Spot", "ScenicArea", "area_id", "area_id", method="hash")
            desc = "SELECT * FROM Spot JOIN ScenicArea ON Spot.area_id = ScenicArea.area_id;"
        elif preset_id == "join_nl":
            rows = db.join("Manager", "ScenicArea", "area_id", "area_id", method="nested_loop")
            desc = "SELECT * FROM Manager JOIN ScenicArea ON Manager.area_id = ScenicArea.area_id;"
        elif preset_id == "subquery":
            rows = db.subquery_in("Spot", "spot_id", "Review", "spot_id", inner_where=lambda r: float(r["score"]) >= 4.8)
            desc = "SELECT * FROM Spot WHERE spot_id IN (SELECT spot_id FROM Review WHERE score >= 4.8);"
        elif preset_id == "view":
            rows = db.query_view("v_open_facilities")
            desc = "SELECT * FROM v_open_facilities;"

    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify({"rows": rows[:200], "count": len(rows), "cost_ms": cost_ms, "sql": desc, "desc": desc})


@app.route("/api/<sys_key>/spatial", methods=["POST"])
def api_spatial(sys_key: str):
    db = get_db(sys_key)
    cfg = SYSTEMS[sys_key]["spatial_demo"]
    body = request.get_json(force=True) or {}
    mode = body.get("mode", "distance")

    t0 = time.perf_counter()
    if mode == "distance":
        x = float(body["x"])
        y = float(body["y"])
        r = float(body["r"])
        rows = db.spatial_within_distance(cfg["table"], x, y, r)
        desc = f"距离缓冲区查询：({x}, {y}) 半径 {r} 内"
    else:
        if sys_key == "park":
            rows = db.spatial_bbox("green_plot", 114.300, 30.500, 114.313, 30.513)
            desc = "MBR 矩形窗口查询：洪山公园周边绿地"
        elif sys_key == "bike":
            poly = db.find_by_pk_ordered("campus", 1001)["geom"]
            rows = db.spatial_in_polygon("spot", poly)
            desc = "射线法点在面内查询：主校区多边形内停车点"
        else:
            poly = db.find_by_pk_ordered(cfg["poly_table"], cfg["poly_pk"])["geom"]
            rows = db.spatial_in_polygon(cfg["table"], poly)
            desc = f"射线法点在面内查询：{cfg['poly_label']}"

    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify({"rows": rows, "count": len(rows), "cost_ms": cost_ms, "desc": desc})


@app.route("/api/<sys_key>/map.png")
def api_map_png(sys_key: str):
    cfg = SYSTEMS[sys_key]
    db = get_db(sys_key)
    out_path = os.path.join(cfg["data_dir"], cfg["map_file"])
    cfg["map_fn"](db, out_path)
    return send_file(out_path, mimetype="image/png")


# ===================== ArcGIS Online 风格 WebGIS 图层与空间算法 API =====================
LAYER_PALETTE = [
    "#2563eb",
    "#059669",
    "#d97706",
    "#dc2626",
    "#7c3aed",
    "#0891b2",
    "#db2777",
]


@app.route("/api/<sys_key>/layers")
def api_layers(sys_key: str):
    """导出当前数据库所有空间表为 GeoJSON 图层集合（供 Leaflet 交互式地图渲染）"""
    db = get_db(sys_key)
    layers = []
    all_xs, all_ys = [], []
    is_geo = False
    color_idx = 0

    for tname, st in db.tables.items():
        if not st.geom_col:
            continue
        rows = st.scan_all()
        features = []
        geom_types = set()
        for r in rows:
            wkt = r.get(st.geom_col)
            if not wkt:
                continue
            try:
                g = Geometry.from_wkt(wkt)
            except Exception:
                continue
            geom_types.add(g.geom_type)
            if g.is_geographic():
                is_geo = True
            for x, y in g.coords:
                all_xs.append(x)
                all_ys.append(y)
            props = {k: v for k, v in r.items() if k != st.geom_col}
            props["_pk"] = r.get(st.primary_key)
            props["_table"] = tname
            props["_geom_type"] = g.geom_type
            features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": props})

        layers.append(
            {
                "table": tname,
                "primary_key": st.primary_key,
                "geom_col": st.geom_col,
                "columns": [c for c in st.columns if c != st.geom_col],
                "geom_types": sorted(geom_types),
                "count": len(features),
                "color": LAYER_PALETTE[color_idx % len(LAYER_PALETTE)],
                "geojson": {"type": "FeatureCollection", "features": features},
            }
        )
        color_idx += 1

    bounds = (
        [[min(all_ys), min(all_xs)], [max(all_ys), max(all_xs)]]
        if all_xs and all_ys
        else [[0, 0], [100, 100]]
    )
    center = [
        round((min(all_xs) + max(all_xs)) / 2, 6) if all_xs else 0,
        round((min(all_ys) + max(all_ys)) / 2, 6) if all_ys else 0,
    ]
    return jsonify(
        {
            "sys_key": sys_key,
            "coord_mode": "geo" if is_geo else "cartesian",
            "bounds": bounds,
            "center": center,
            "layers": layers,
        }
    )


@app.route("/api/<sys_key>/gis/buffer", methods=["POST"])
def api_gis_buffer(sys_key: str):
    """ArcGIS Buffer：支持米制测地线缓冲区（经纬度自动换算）与平面缓冲区"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    x = float(body["x"])
    y = float(body["y"])
    r = float(body["r"])
    is_meters = bool(body.get("is_meters", SYSTEMS[sys_key]["spatial_demo"].get("is_meters", False)))

    t0 = time.perf_counter()
    rows = db.spatial_within_distance(tname, x, y, r, is_meters=is_meters)
    buf_geom = SpatialEngine.generate_buffer_polygon(x, y, r, is_meters=is_meters)
    st = db.tables[tname]
    matched_features = []
    clean_rows = []
    for row in rows:
        wkt = row.get(st.geom_col)
        item = {k: v for k, v in row.items() if k != st.geom_col}
        if wkt:
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            item["_fly"] = [round(cx, 6), round(cy, 6)]
            matched_features.append(
                {
                    "type": "Feature",
                    "geometry": g.to_geojson(),
                    "properties": {k: v for k, v in item.items() if k != "_fly"},
                }
            )
        clean_rows.append(item)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    unit_s = f"{r}m" if is_meters else str(r)
    return jsonify(
        {
            "algo": f"SELECT * FROM {tname} WHERE ST_DWithin(geom::geography, ST_MakePoint({x}, {y}), {unit_s});",
            "buffer_geojson": {"type": "Feature", "geometry": buf_geom.to_geojson(), "properties": {"radius": unit_s}},
            "matched_geojson": {"type": "FeatureCollection", "features": matched_features},
            "rows": clean_rows,
            "count": len(clean_rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/heatmap", methods=["POST"])
def api_gis_heatmap(sys_key: str):
    """ArcGIS Kernel Density：空间核密度热力网格分析"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    grid_size = max(4, min(16, int(body.get("grid_size", 8))))

    t0 = time.perf_counter()
    res = db.spatial_density_grid(tname, grid_size=grid_size)
    features = []
    rows = []
    for c in res["cells"]:
        features.append(
            {
                "type": "Feature",
                "geometry": c["geometry"],
                "properties": {
                    "grid_id": c["grid_id"],
                    "count": c["count"],
                    "density_score": c["density_score"],
                    "intensity": c["intensity"],
                },
            }
        )
        rows.append(
            {
                "网格编号": c["grid_id"],
                "落入要素数": c["count"],
                "核密度得分": c["density_score"],
                "相对热度": f"{round(c['intensity'] * 100, 1)}%",
                "_fly": c["center"],
            }
        )
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT grid_id, COUNT(*), ST_KernelDensity(geom, {grid_size}) FROM {tname} GROUP BY grid_id;",
            "grid_geojson": {"type": "FeatureCollection", "features": features},
            "rows": rows,
            "count": len(rows),
            "max_density": res["max_density"],
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/bbox", methods=["POST"])
def api_gis_bbox(sys_key: str):
    """ArcGIS Select by Rectangle：拉框空间范围检索（MBR 粗过滤）"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    min_x, min_y = float(body["min_x"]), float(body["min_y"])
    max_x, max_y = float(body["max_x"]), float(body["max_y"])
    if min_x > max_x:
        min_x, max_x = max_x, min_x
    if min_y > max_y:
        min_y, max_y = max_y, min_y

    t0 = time.perf_counter()
    rows = db.spatial_bbox(tname, min_x, min_y, max_x, max_y)
    st = db.tables[tname]
    box_geom = Geometry("POLYGON", [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y), (min_x, min_y)])
    matched_features = []
    clean_rows = []
    for row in rows:
        wkt = row.get(st.geom_col)
        item = {k: v for k, v in row.items() if k != st.geom_col}
        if wkt:
            g = Geometry.from_wkt(wkt)
            cx, cy = g.centroid()
            item["_fly"] = [round(cx, 6), round(cy, 6)]
            matched_features.append({"type": "Feature", "geometry": g.to_geojson(), "properties": {k: v for k, v in item.items() if k != "_fly"}})
        clean_rows.append(item)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT * FROM {tname} WHERE geom && ST_MakeEnvelope({min_x:.4f}, {min_y:.4f}, {max_x:.4f}, {max_y:.4f});",
            "box_geojson": {"type": "Feature", "geometry": box_geom.to_geojson(), "properties": {}},
            "matched_geojson": {"type": "FeatureCollection", "features": matched_features},
            "rows": clean_rows,
            "count": len(clean_rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/nearest", methods=["POST"])
def api_gis_nearest(sys_key: str):
    """ArcGIS Near / KNN：查找距离指定点最近的 K 个要素并生成连线"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    x = float(body["x"])
    y = float(body["y"])
    k = int(body.get("k", 5))

    t0 = time.perf_counter()
    rows = db.spatial_nearest_k(tname, x, y, k)
    st = db.tables[tname]
    lines = []
    matched = []
    clean_rows = []
    for row in rows:
        cx, cy = row["_centroid"]
        lines.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[x, y], [cx, cy]]},
                "properties": {"distance": row["_distance"], "pk": row.get(st.primary_key)},
            }
        )
        wkt = row.get(st.geom_col)
        if wkt:
            matched.append(
                {
                    "type": "Feature",
                    "geometry": Geometry.from_wkt(wkt).to_geojson(),
                    "properties": {k_: v_ for k_, v_ in row.items() if k_ not in (st.geom_col, "_centroid")},
                }
            )
        clean_rows.append({k_: v_ for k_, v_ in row.items() if k_ not in (st.geom_col, "_centroid")})
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT * FROM {tname} ORDER BY ST_Distance(geom, ST_MakePoint({x}, {y})) LIMIT {k};",
            "origin": [x, y],
            "lines_geojson": {"type": "FeatureCollection", "features": lines},
            "matched_geojson": {"type": "FeatureCollection", "features": matched},
            "rows": clean_rows,
            "count": len(clean_rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/convex_hull", methods=["POST"])
def api_gis_convex_hull(sys_key: str):
    """ArcGIS Minimum Bounding Geometry (Convex Hull)：计算图层最小外接凸包"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]

    t0 = time.perf_counter()
    res = db.spatial_convex_hull(tname)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    if not res:
        return jsonify({"error": f"表 {tname} 有效空间点数不足 3 个，无法构建凸包"}), 400
    return jsonify(
        {
            "algo": f"SELECT ST_ConvexHull(ST_Collect(geom)) FROM {tname};",
            "hull_geojson": {
                "type": "Feature",
                "geometry": res["geometry"],
                "properties": {
                    "table": tname,
                    "area": res["area"],
                    "perimeter": res["perimeter"],
                    "unit": res["unit"],
                },
            },
            "rows": [
                {
                    "图层": tname,
                    "输入顶点数": res["input_points"],
                    "凸包顶点数": res["vertex_count"],
                    "凸包面积": res["area"],
                    "凸包周长": res["perimeter"],
                    "单位": res["unit"],
                }
            ],
            "count": 1,
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/cluster", methods=["POST"])
def api_gis_cluster(sys_key: str):
    """ArcGIS Spatial Clustering：空间 K-Means 聚类与簇凸包"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    k = int(body.get("k", 3))

    t0 = time.perf_counter()
    res = db.spatial_kmeans(tname, k)
    st = db.tables[tname]
    features = []
    clean_rows = []
    for f in res["features"]:
        geom = f.pop("_geojson")
        props = {k_: v_ for k_, v_ in f.items() if k_ != st.geom_col}
        features.append({"type": "Feature", "geometry": geom, "properties": props})
        clean_rows.append(props)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT *, ST_ClusterKMeans(geom, {k}) OVER () AS cluster_id FROM {tname};",
            "clusters": res["clusters"],
            "features_geojson": {"type": "FeatureCollection", "features": features},
            "rows": clean_rows,
            "count": len(clean_rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/summarize_within", methods=["POST"])
def api_gis_summarize_within(sys_key: str):
    """ArcGIS Summarize Within：面图层区域内要素统计"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    poly_table = body["poly_table"]
    target_table = body["target_table"]

    t0 = time.perf_counter()
    res = db.spatial_summarize_within(poly_table, target_table)
    features = []
    clean_rows = []
    for r in res:
        geom = r.pop("_geojson")
        features.append({"type": "Feature", "geometry": geom, "properties": r})
        clean_rows.append(r)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT p.*, COUNT(t.*) FROM {poly_table} p LEFT JOIN {target_table} t ON ST_Intersects(p.geom, t.geom) GROUP BY p.{db.tables[poly_table].primary_key};",
            "polygons_geojson": {"type": "FeatureCollection", "features": features},
            "rows": clean_rows,
            "count": len(clean_rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/intersect", methods=["POST"])
def api_gis_intersect(sys_key: str):
    """ArcGIS Intersect：双图层空间叠加相交检测（MBR 粗过滤 + 跨立实验/射线法）"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    table_a = body["table_a"]
    table_b = body["table_b"]

    t0 = time.perf_counter()
    pairs = db.spatial_intersect(table_a, table_b)
    hl_features = []
    clean_rows = []
    for p in pairs:
        hl_features.append(
            {
                "type": "Feature",
                "geometry": p["geojson_a"],
                "properties": {"source": table_a, "pk": p["layer_a_pk"]},
            }
        )
        hl_features.append(
            {
                "type": "Feature",
                "geometry": p["geojson_b"],
                "properties": {"source": table_b, "pk": p["layer_b_pk"]},
            }
        )
        clean_rows.append(
            {
                f"{table_a} 主键": p["layer_a_pk"],
                f"{table_a} 类型": p["geom_type_a"],
                f"{table_b} 主键": p["layer_b_pk"],
                f"{table_b} 类型": p["geom_type_b"],
                "拓扑关系": "相交 / 包含 (INTERSECT)",
            }
        )
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT a.*, b.* FROM {table_a} a JOIN {table_b} b ON ST_Intersects(a.geom, b.geom);",
            "highlight_geojson": {"type": "FeatureCollection", "features": hl_features},
            "rows": clean_rows,
            "count": len(clean_rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/shortest_path", methods=["POST"])
def api_gis_shortest_path(sys_key: str):
    """ArcGIS Network Analyst：Dijkstra 空间网络最短路径分析"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]
    start_pk = body["start_pk"]
    end_pk = body["end_pk"]
    k_neighbors = int(body.get("k_neighbors", 3))

    t0 = time.perf_counter()
    res = db.spatial_shortest_path(tname, start_pk, end_pk, k_neighbors)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    if not res:
        return jsonify({"error": f"未能在表 {tname} 中找到从 {start_pk} 到 {end_pk} 的可达路径"}), 400
    return jsonify(
        {
            "algo": f"SELECT * FROM pgr_dijkstra('{tname}', '{start_pk}', '{end_pk}');",
            "path_geojson": {
                "type": "Feature",
                "geometry": res["geometry"],
                "properties": {
                    "total_distance": res["total_distance"],
                    "unit": res["unit"],
                    "hops": res["hop_count"],
                },
            },
            "nodes": res["nodes"],
            "rows": [
                {
                    "途经序号": idx + 1,
                    "节点主键": n["pk"],
                    "坐标 X": round(n["coord"][0], 5),
                    "坐标 Y": round(n["coord"][1], 5),
                }
                for idx, n in enumerate(res["nodes"])
            ],
            "total_distance": res["total_distance"],
            "unit": res["unit"],
            "count": len(res["nodes"]),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/metrics", methods=["POST"])
def api_gis_metrics(sys_key: str):
    """ArcGIS Calculate Geometry Attributes：批量量算面积、长度/周长、质心与 MBR"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    tname = body["table"]

    t0 = time.perf_counter()
    rows = db.spatial_metrics(tname)
    cost_ms = round((time.perf_counter() - t0) * 1000, 3)
    return jsonify(
        {
            "algo": f"SELECT {db.tables[tname].primary_key}, ST_Area(geom), ST_Length(geom), ST_Centroid(geom) FROM {tname};",
            "rows": rows,
            "count": len(rows),
            "cost_ms": cost_ms,
        }
    )


@app.route("/api/<sys_key>/gis/tool/<tool_id>", methods=["POST"])
def api_gis_arcgis_tool(sys_key: str, tool_id: str):
    """统一分发 26 项 ArcGIS 空间处理工具（配合 buffer/intersect/convex_hull/summarize_within 组成完整 30 项工具箱）"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    res = run_arcgis_tool(db, tool_id, body)
    return jsonify(res)


@app.route("/api/<sys_key>/sql", methods=["POST"])
def api_sql(sys_key: str):
    """纯 Python SQL 控制台：直接解析 SQL 并路由至 MiniDB 散列/有序索引、Hash Join、嵌套查询与视图引擎"""
    db = get_db(sys_key)
    body = request.get_json(force=True) or {}
    sql = str(body.get("sql") or "")
    res = execute_sql(db, sql)
    return jsonify(res)


@app.errorhandler(Exception)
def handle_exception(e):
    return jsonify({"error": str(e)}), 400


if __name__ == "__main__":
    print("=" * 60)
    print("🚀 MiniDB 现代网页管理系统已启动！")
    print("👉 请在浏览器打开：http://127.0.0.1:5000")
    print("=" * 60)
    app.run(host="127.0.0.1", port=5000, debug=False)

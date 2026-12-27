"""
sql_parser.py —— 轻量级纯 Python SQL 解析与执行引擎（直连 MiniDB 内核，不使用 sqlite3）

支持的 SQL 语法（自动调度底层散列索引、有序二分索引、Hash Join、IN 嵌套子查询、视图消解法）：
1. SHOW TABLES / SHOW VIEWS
2. SELECT <cols|*> FROM <table_or_view>
3. SELECT <cols|*> FROM <table> WHERE <pk> = <val>                  -> 自动走散列索引 O(1)
4. SELECT <cols|*> FROM <table> WHERE <pk> BETWEEN <v1> AND <v2>    -> 自动走有序二分索引 O(log n)
5. SELECT <cols|*> FROM <table> WHERE <col> <op> <val>              -> 条件过滤 (=, !=, >, >=, <, <=)
6. SELECT <cols|*> FROM <t1> JOIN <t2> ON <t1.c1> = <t2.c2>         -> Hash Join
7. SELECT <cols|*> FROM <t1> WHERE <c1> [NOT] IN (SELECT <c2> FROM <t2> [WHERE ...]) -> 嵌套子查询
8. UPDATE <table> SET <col> = <val> WHERE <pk> = <val>              -> 散列定位更新
9. DELETE FROM <table> WHERE <pk> = <val>                           -> 散列定位删除
"""

import re
import time
from typing import Any, Dict, List, Optional, Tuple


def _parse_literal(token: str) -> Any:
    s = token.strip()
    if (s.startswith("'") and s.endswith("'")) or (s.startswith('"') and s.endswith('"')):
        return s[1:-1]
    if s.lower() == "null":
        return None
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


def _eval_cmp(a: Any, op: str, b: Any) -> bool:
    if a is None:
        return False
    if op in ("=", "=="):
        return a == b
    if op in ("!=", "<>"):
        return a != b
    if op == ">":
        return a > b
    if op == ">=":
        return a >= b
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    raise ValueError(f"不支持的比较运算符：{op}")


def _project(rows: List[Dict], cols_expr: str) -> Tuple[List[str], List[Dict]]:
    cols_expr = cols_expr.strip()
    if cols_expr == "*" or not rows:
        cols = list(rows[0].keys()) if rows else []
        return cols, rows
    cols = [c.strip() for c in cols_expr.split(",") if c.strip()]
    projected = [{c: r.get(c) for c in cols} for r in rows]
    return cols, projected


def execute_sql(db, sql: str) -> Dict[str, Any]:
    """解析并执行单条 SQL 语句，返回结果集、执行计划 EXPLAIN 与耗时"""
    raw = sql.strip().rstrip(";").strip()
    if not raw:
        raise ValueError("请输入 SQL 语句")

    t0 = time.perf_counter()
    upper = raw.upper()

    # 1. SHOW TABLES
    if upper == "SHOW TABLES":
        rows = [
            {
                "table_name": tname,
                "primary_key": st.primary_key,
                "geom_col": st.geom_col or "-",
                "rows": len(st.scan_all()),
            }
            for tname, st in db.tables.items()
        ]
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "columns": ["table_name", "primary_key", "geom_col", "rows"],
            "rows": rows,
            "count": len(rows),
            "explain": "Catalog Metadata Scan · 读取全部 .schema.json 表定义",
            "cost_ms": cost_ms,
        }

    # 2. SHOW VIEWS
    if upper == "SHOW VIEWS":
        views = db.query_engine._load_views()
        rows = [
            {
                "view_name": vname,
                "base_table": vdef.get("base_table"),
                "columns": ", ".join(vdef.get("columns") or ["*"]),
                "filter_rule": str(vdef.get("filter_rule") or "-"),
            }
            for vname, vdef in views.items()
        ]
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "columns": ["view_name", "base_table", "columns", "filter_rule"],
            "rows": rows,
            "count": len(rows),
            "explain": "View Catalog Scan · 读取 views.json 视图定义",
            "cost_ms": cost_ms,
        }

    # 3. DELETE FROM <table> WHERE <pk> = <val>
    m_del = re.match(
        r"^DELETE\s+FROM\s+(\w+)\s+WHERE\s+(\w+)\s*=\s*(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_del:
        tname, col, val_s = m_del.group(1), m_del.group(2), m_del.group(3)
        st = db._get_table(tname)
        if col != st.primary_key:
            raise ValueError(f"当前 DELETE 仅支持按主键列 '{st.primary_key}' 删除")
        pk_val = _parse_literal(val_s)
        ok = db.delete(tname, pk_val)
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "columns": ["status", "affected_rows"],
            "rows": [{"status": "已删除并同步索引" if ok else "未找到该主键", "affected_rows": 1 if ok else 0}],
            "count": 1 if ok else 0,
            "explain": f"Hash Index 定位 PK={pk_val} O(1) → DELETE .dat → 刷新 .idx/.hidx",
            "cost_ms": cost_ms,
        }

    # 4. UPDATE <table> SET <col> = <val> WHERE <pk> = <val>
    m_upd = re.match(
        r"^UPDATE\s+(\w+)\s+SET\s+(\w+)\s*=\s*(.+?)\s+WHERE\s+(\w+)\s*=\s*(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_upd:
        tname, set_col, set_val_s, where_col, pk_s = m_upd.groups()
        st = db._get_table(tname)
        if where_col != st.primary_key:
            raise ValueError(f"当前 UPDATE 仅支持按主键列 '{st.primary_key}' 更新")
        pk_val = _parse_literal(pk_s)
        set_val = _parse_literal(set_val_s)
        ok = db.update(tname, pk_val, {set_col: set_val})
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "columns": ["status", "affected_rows"],
            "rows": [{"status": "已更新并同步索引" if ok else "未找到该主键", "affected_rows": 1 if ok else 0}],
            "count": 1 if ok else 0,
            "explain": f"Hash Index 定位 PK={pk_val} O(1) → UPDATE {set_col} → 刷新 .idx/.hidx",
            "cost_ms": cost_ms,
        }

    # 5. SELECT ... JOIN ... ON ...
    m_join = re.match(
        r"^SELECT\s+(.+?)\s+FROM\s+(\w+)\s+(?:INNER\s+)?JOIN\s+(\w+)\s+ON\s+(?:\w+\.)?(\w+)\s*=\s*(?:\w+\.)?(\w+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_join:
        cols_expr, t1, t2, c1, c2 = m_join.groups()
        rows = db.join(t1, t2, c1, c2, method="hash")
        cols, projected = _project(rows, cols_expr)
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "columns": cols,
            "rows": projected[:300],
            "count": len(projected),
            "explain": f"Hash Join O(M + N) · {t1} ⋈ {t2} ON {c1} = {c2}",
            "cost_ms": cost_ms,
        }

    # 6. SELECT ... WHERE <col> [NOT] IN (SELECT <c2> FROM <t2> [WHERE ...])
    m_sub = re.match(
        r"^SELECT\s+(.+?)\s+FROM\s+(\w+)\s+WHERE\s+(\w+)\s+(NOT\s+)?IN\s*\(\s*SELECT\s+(\w+)\s+FROM\s+(\w+)(?:\s+WHERE\s+(\w+)\s*(=|!=|<>|>=|<=|>|<)\s*(.+?))?\s*\)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_sub:
        cols_expr, outer_t, outer_c, not_kw, inner_c, inner_t, w_col, w_op, w_val_s = m_sub.groups()
        negate = bool(not_kw)
        inner_where = None
        if w_col and w_op and w_val_s is not None:
            w_val = _parse_literal(w_val_s)
            inner_where = lambda r, _c=w_col, _o=w_op, _v=w_val: _eval_cmp(r.get(_c), _o, _v)
        rows = db.subquery_in(outer_t, outer_c, inner_t, inner_c, inner_where=inner_where, negate=negate)
        cols, projected = _project(rows, cols_expr)
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        kw = "NOT IN" if negate else "IN"
        return {
            "columns": cols,
            "rows": projected[:300],
            "count": len(projected),
            "explain": f"Nested Subquery ({kw}) · 内层扫描 {inner_t} 构建集合 → 过滤外层 {outer_t}",
            "cost_ms": cost_ms,
        }

    # 7. SELECT ... FROM <table_or_view> [WHERE ...]
    m_sel = re.match(
        r"^SELECT\s+(.+?)\s+FROM\s+(\w+)(?:\s+WHERE\s+(.+))?$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_sel:
        cols_expr, target, where_clause = m_sel.groups()

        # 若目标是已定义的视图，自动走视图消解法
        views = db.query_engine._load_views()
        if target in views and target not in db.tables:
            extra_where = None
            if where_clause:
                m_w = re.match(r"^(\w+)\s*(=|!=|<>|>=|<=|>|<)\s*(.+)$", where_clause.strip())
                if not m_w:
                    raise ValueError(f"无法解析 WHERE 条件：{where_clause}")
                wc, wo, wv = m_w.group(1), m_w.group(2), _parse_literal(m_w.group(3))
                extra_where = lambda r, _c=wc, _o=wo, _v=wv: _eval_cmp(r.get(_c), _o, _v)
            rows = db.query_view(target, extra_where=extra_where)
            cols, projected = _project(rows, cols_expr)
            cost_ms = round((time.perf_counter() - t0) * 1000, 3)
            return {
                "columns": cols,
                "rows": projected[:300],
                "count": len(projected),
                "explain": f"View Resolution (视图消解法) · 展开视图 {target} → 基表 {views[target]['base_table']}",
                "cost_ms": cost_ms,
            }

        st = db._get_table(target)
        if not where_clause:
            rows = db.select_all(target)
            explain = f"Seq Scan (.dat) · 全表扫描 {target} ({len(rows)} 行)"
        else:
            wc_str = where_clause.strip()
            # 7a. WHERE <pk> BETWEEN <v1> AND <v2>
            m_btw = re.match(r"^(\w+)\s+BETWEEN\s+(.+?)\s+AND\s+(.+)$", wc_str, flags=re.IGNORECASE)
            if m_btw:
                col, v1_s, v2_s = m_btw.groups()
                v1, v2 = _parse_literal(v1_s), _parse_literal(v2_s)
                if col == st.primary_key:
                    qres = db.query_table(target, pk_range=(v1, v2), strategy="ordered")
                    rows, explain = qres["rows"], qres["explain"]
                else:
                    all_rows = db.select_all(target)
                    rows = [r for r in all_rows if r.get(col) is not None and v1 <= r.get(col) <= v2]
                    explain = f"Seq Scan (.dat) · 非主键区间过滤 {col} BETWEEN {v1} AND {v2}"
            else:
                # 7b. WHERE <col> <op> <val>
                m_cmp = re.match(r"^(\w+)\s*(=|!=|<>|>=|<=|>|<)\s*(.+)$", wc_str)
                if not m_cmp:
                    raise ValueError(f"暂不支持的 WHERE 语法：{wc_str}")
                col, op, val_s = m_cmp.groups()
                val = _parse_literal(val_s)
                if col == st.primary_key and op == "=":
                    qres = db.query_table(target, pk_exact=val, strategy="hash")
                    rows, explain = qres["rows"], qres["explain"]
                else:
                    all_rows = db.select_all(target)
                    rows = [r for r in all_rows if _eval_cmp(r.get(col), op, val)]
                    explain = f"Seq Scan (.dat) · 过滤条件 {col} {op} {val}"

        cols, projected = _project(rows, cols_expr)
        cost_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "columns": cols,
            "rows": projected[:300],
            "count": len(projected),
            "explain": explain,
            "cost_ms": cost_ms,
        }

    raise ValueError("不支持的 SQL 语句，请使用 SELECT / UPDATE / DELETE / SHOW TABLES / SHOW VIEWS")

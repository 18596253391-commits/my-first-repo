"""
query.py —— 复杂查询引擎（对应方案二第 4、5、6 条）

包含三大核心功能：
1. 多表连接（Join）：
   - nested_loop_join：嵌套循环连接 O(M * N)，原理直观
   - hash_join       ：哈希连接 O(M + N)，大表连接性能远优于嵌套循环
2. 嵌套查询（Subquery）：
   - 先执行内层子查询拿到目标字段值集合（或标量），再对外层表执行 IN / NOT IN / 比较过滤
3. 视图（View）：
   - 将视图定义（基表名、筛选条件、投影列）持久化到 views.json
   - 查询视图时采用【视图消解法】：实时合并视图定义与用户查询条件，从底层基表动态取数
"""

import json
import os
from typing import Any, Callable, Dict, List, Optional


class QueryEngine:
    """无状态的复杂查询算子 + 视图管理器"""

    def __init__(self, db_dir: str):
        self.db_dir = db_dir
        self.views_path = os.path.join(db_dir, "views.json")

    # ===================== 通用过滤与投影 =====================
    @staticmethod
    def filter_rows(rows: List[Dict], where: Optional[Callable[[Dict], bool]] = None) -> List[Dict]:
        if where is None:
            return list(rows)
        return [r for r in rows if where(r)]

    @staticmethod
    def project_rows(rows: List[Dict], columns: Optional[List[str]] = None) -> List[Dict]:
        if not columns:
            return rows
        return [{col: r.get(col) for col in columns} for r in rows]

    # ===================== 1. 多表连接（方案二第 4 条） =====================
    @staticmethod
    def _merge_row(left_name: str, left_row: Dict, right_name: str, right_row: Dict) -> Dict:
        """合并两张表的记录，自动加表名前缀防止同名字段（如 id, name）冲突"""
        merged: Dict[str, Any] = {}
        for k, v in left_row.items():
            merged[f"{left_name}.{k}"] = v
        for k, v in right_row.items():
            merged[f"{right_name}.{k}"] = v
        return merged

    def nested_loop_join(
        self,
        left_name: str,
        left_rows: List[Dict],
        right_name: str,
        right_rows: List[Dict],
        left_on: str,
        right_on: str,
    ) -> List[Dict]:
        """嵌套循环等值连接（Nested Loop Join）：时间复杂度 O(M * N)"""
        result: List[Dict] = []
        for lr in left_rows:
            lv = lr.get(left_on)
            for rr in right_rows:
                if lv is not None and lv == rr.get(right_on):
                    result.append(self._merge_row(left_name, lr, right_name, rr))
        return result

    def hash_join(
        self,
        left_name: str,
        left_rows: List[Dict],
        right_name: str,
        right_rows: List[Dict],
        left_on: str,
        right_on: str,
    ) -> List[Dict]:
        """哈希等值连接（Hash Join）：Build 阶段建哈希表 + Probe 阶段探测，时间复杂度 O(M + N)"""
        hash_table: Dict[Any, List[Dict]] = {}
        for rr in right_rows:
            rk = rr.get(right_on)
            if rk is not None:
                hash_table.setdefault(rk, []).append(rr)

        result: List[Dict] = []
        for lr in left_rows:
            lk = lr.get(left_on)
            if lk in hash_table:
                for rr in hash_table[lk]:
                    result.append(self._merge_row(left_name, lr, right_name, rr))
        return result

    # ===================== 2. 嵌套查询（方案二第 5 条） =====================
    def subquery_in(
        self,
        outer_rows: List[Dict],
        outer_col: str,
        inner_rows: List[Dict],
        inner_col: str,
        negate: bool = False,
    ) -> List[Dict]:
        """
        IN / NOT IN 嵌套查询：
        等价于 SQL: SELECT * FROM outer WHERE outer_col [NOT] IN (SELECT inner_col FROM inner ...)
        """
        inner_values = {r.get(inner_col) for r in inner_rows if r.get(inner_col) is not None}
        if negate:
            return [r for r in outer_rows if r.get(outer_col) not in inner_values]
        return [r for r in outer_rows if r.get(outer_col) in inner_values]

    def subquery_scalar(
        self,
        outer_rows: List[Dict],
        outer_col: str,
        op: str,
        scalar_value: Any,
    ) -> List[Dict]:
        """
        标量嵌套查询：
        例如 SELECT * FROM buildings WHERE floors > (SELECT AVG(floors) FROM buildings)
        op 支持: ">", ">=", "<", "<=", "==", "!="
        """
        ops = {
            ">": lambda a, b: a > b,
            ">=": lambda a, b: a >= b,
            "<": lambda a, b: a < b,
            "<=": lambda a, b: a <= b,
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
        }
        if op not in ops:
            raise ValueError(f"不支持的比较运算符：{op}")
        cmp_fn = ops[op]
        return [r for r in outer_rows if r.get(outer_col) is not None and cmp_fn(r[outer_col], scalar_value)]

    # ===================== 3. 视图管理（方案二第 6 条：视图消解法） =====================
    def _load_views(self) -> Dict[str, Dict]:
        if not os.path.exists(self.views_path):
            return {}
        with open(self.views_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_views(self, views: Dict[str, Dict]):
        os.makedirs(self.db_dir, exist_ok=True)
        with open(self.views_path, "w", encoding="utf-8") as f:
            json.dump(views, f, ensure_ascii=False, indent=2)

    def create_view(
        self,
        view_name: str,
        base_table: str,
        columns: Optional[List[str]] = None,
        filter_rule: Optional[Dict[str, Any]] = None,
    ):
        """
        创建视图并持久化定义（不冗余存数据，真正查询时动态消解）
        filter_rule 示例：{"col": "floors", "op": ">=", "value": 5}
        """
        views = self._load_views()
        views[view_name] = {
            "base_table": base_table,
            "columns": columns,
            "filter_rule": filter_rule,
        }
        self._save_views(views)

    def get_view_definition(self, view_name: str) -> Dict:
        views = self._load_views()
        if view_name not in views:
            raise KeyError(f"视图 '{view_name}' 不存在")
        return views[view_name]

    def resolve_view_rows(
        self,
        view_def: Dict,
        base_rows: List[Dict],
        extra_where: Optional[Callable[[Dict], bool]] = None,
    ) -> List[Dict]:
        """
        视图消解法：
        1. 先应用视图自身保存的筛选规则 filter_rule
        2. 再叠加本次用户查询的 extra_where 条件
        3. 最后按视图定义的 columns 做列投影
        """
        rows = list(base_rows)
        rule = view_def.get("filter_rule")
        if rule:
            rows = self.subquery_scalar(rows, rule["col"], rule["op"], rule["value"])
        if extra_where:
            rows = self.filter_rows(rows, extra_where)
        return self.project_rows(rows, view_def.get("columns"))

"""
database.py —— 数据库统一门面层（Facade + 工厂装配）

全组 5 个人各自的业务系统只需要：
    from minidb import Database
    db = Database("./my_data")

就能直接使用：
- 建表、插入、删除、更新（自动维护有序索引与散列索引）
- 有序索引单值/区间查询（可选冒泡/快排、二分/分块）
- 散列索引精确查询
- 多表连接（嵌套循环 / 哈希连接）
- 嵌套查询（IN / NOT IN / 标量比较）
- 视图创建与消解查询
- 空间范围查询、距离查询、点在面内查询与 GIS 绘图
"""

import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .index import IndexManager
from .query import QueryEngine
from .spatial import SpatialEngine
from .storage import TableStorage


class Database:
    """MiniDB 统一操作入口（内置线程锁、索引内存缓存、主键查重与轻量查询优化器）"""

    def __init__(self, db_dir: str, sort_type: str = "quick", locate_type: str = "binary"):
        self.db_dir = db_dir
        self.sort_type = sort_type
        self.locate_type = locate_type
        self._lock = threading.RLock()
        os.makedirs(self.db_dir, exist_ok=True)

        self.tables: Dict[str, TableStorage] = {}
        self.indexes: Dict[str, IndexManager] = {}
        self.query_engine = QueryEngine(self.db_dir)
        self.spatial_engine = SpatialEngine()

        self._load_existing_tables()

    def _load_existing_tables(self):
        """启动时自动扫描目录下已有的 .schema.json 表定义"""
        for fname in os.listdir(self.db_dir):
            if fname.endswith(".schema.json"):
                tname = fname[: -len(".schema.json")]
                storage = TableStorage.load(self.db_dir, tname)
                self.tables[tname] = storage
                self.indexes[tname] = IndexManager(
                    self.db_dir, tname, storage.primary_key, self.sort_type, self.locate_type
                )

    def _get_table(self, table_name: str) -> TableStorage:
        if table_name not in self.tables:
            raise KeyError(f"表 '{table_name}' 不存在，请先调用 create_table()")
        return self.tables[table_name]

    # ===================== 1. 表定义与基础 CRUD =====================
    def create_table(
        self,
        table_name: str,
        primary_key: str,
        columns: List[str],
        geom_col: Optional[str] = None,
    ):
        """创建新表（若已存在则覆盖结构定义）"""
        with self._lock:
            if primary_key not in columns:
                raise ValueError(f"主键 '{primary_key}' 必须包含在 columns 中")
            if geom_col and geom_col not in columns:
                columns = list(columns) + [geom_col]
            storage = TableStorage(self.db_dir, table_name, primary_key, list(columns), geom_col)
            storage.save_schema()
            if not os.path.exists(storage.data_path):
                with open(storage.data_path, "wb"):
                    pass
            self.tables[table_name] = storage
            self.indexes[table_name] = IndexManager(
                self.db_dir, table_name, primary_key, self.sort_type, self.locate_type
            )
            self.rebuild_indexes(table_name)

    def drop_table(self, table_name: str) -> None:
        """删除整张数据表及其磁盘上的 .schema.json / .dat / .idx / .hidx 文件"""
        with self._lock:
            storage = self._get_table(table_name)
            idx_mgr = self.indexes.get(table_name)
            paths = [storage.schema_path, storage.data_path]
            if idx_mgr:
                paths.extend([idx_mgr.ordered_idx_path, idx_mgr.hash_idx_path])
            for p in paths:
                if p and os.path.exists(p):
                    os.remove(p)
            self.tables.pop(table_name, None)
            self.indexes.pop(table_name, None)

    def add_column(self, table_name: str, col_name: str, default_val: Any = None) -> None:
        """类 ArcGIS 属性表新增字段：更新 schema 并为已有记录补齐默认值"""
        with self._lock:
            storage = self._get_table(table_name)
            col_name = col_name.strip()
            if not col_name:
                raise ValueError("字段名不能为空")
            if col_name in storage.columns:
                raise ValueError(f"字段 '{col_name}' 已存在于表 '{table_name}' 中")
            rows = storage.scan_all()
            storage.columns.append(col_name)
            storage.save_schema()
            with open(storage.data_path, "wb"):
                pass
            for r in rows:
                r[col_name] = default_val
                storage.insert_record(r)
            self.rebuild_indexes(table_name)

    def drop_column(self, table_name: str, col_name: str) -> None:
        """类 ArcGIS 属性表删除字段（禁止删除主键与空间几何列）"""
        with self._lock:
            storage = self._get_table(table_name)
            if col_name not in storage.columns:
                raise ValueError(f"字段 '{col_name}' 不存在于表 '{table_name}' 中")
            if col_name == storage.primary_key:
                raise ValueError(f"禁止删除主键字段 '{col_name}'")
            if storage.geom_col and col_name == storage.geom_col:
                raise ValueError(f"禁止删除空间几何字段 '{col_name}'")
            rows = storage.scan_all()
            storage.columns = [c for c in storage.columns if c != col_name]
            storage.save_schema()
            with open(storage.data_path, "wb"):
                pass
            for r in rows:
                r.pop(col_name, None)
                storage.insert_record(r)
            self.rebuild_indexes(table_name)

    def _has_pk_fast(self, table_name: str, pk_value: Any) -> bool:
        """优先通过散列索引 O(1) 判定主键是否存在；若索引尚未构建则回退扫描"""
        idx_mgr = self.indexes[table_name]
        if os.path.exists(idx_mgr.hash_idx_path):
            return len(idx_mgr.search_single_hash(pk_value)) > 0
        storage = self._get_table(table_name)
        return any(r.get(storage.primary_key) == pk_value for r in storage.scan_all())

    def insert(self, table_name: str, record: Dict, auto_rebuild_index: bool = False) -> int:
        """插入一条记录：先走散列索引 O(1) 校验主键唯一性，再落盘并按需同步索引"""
        with self._lock:
            storage = self._get_table(table_name)
            pk_val = record.get(storage.primary_key)
            if pk_val is None or pk_val == "":
                raise ValueError(f"插入失败：主键 '{storage.primary_key}' 不能为空")
            if self._has_pk_fast(table_name, pk_val):
                raise ValueError(f"主键冲突：表 '{table_name}' 中已存在主键 {pk_val}")
            offset = storage.insert_record(record)
            if auto_rebuild_index:
                self.rebuild_indexes(table_name)
            return offset

    def insert_many(self, table_name: str, records: List[Dict], rebuild_index: bool = True):
        """批量插入记录，插入完毕后统一建一次索引（效率更高）"""
        with self._lock:
            storage = self._get_table(table_name)
            for rec in records:
                storage.insert_record(rec)
            if rebuild_index:
                self.rebuild_indexes(table_name)

    def delete(self, table_name: str, pk_value: Any) -> bool:
        """按主键删除记录：先走散列索引 O(1) 校验存在性，命中后删除并同步索引"""
        with self._lock:
            storage = self._get_table(table_name)
            if not self._has_pk_fast(table_name, pk_value):
                return False
            ok = storage.delete_by_pk(pk_value)
            if ok:
                self.rebuild_indexes(table_name)
            return ok

    def update(self, table_name: str, pk_value: Any, updates: Dict) -> bool:
        """按主键更新记录：先走散列索引 O(1) 校验存在性，命中后更新并同步索引"""
        with self._lock:
            storage = self._get_table(table_name)
            if not self._has_pk_fast(table_name, pk_value):
                return False
            ok = storage.update_by_pk(pk_value, updates)
            if ok:
                self.rebuild_indexes(table_name)
            return ok

    def query_table(
        self,
        table_name: str,
        pk_exact: Any = None,
        pk_range: Optional[Tuple[Any, Any]] = None,
        keyword: Optional[str] = None,
        strategy: str = "auto",
    ) -> Dict[str, Any]:
        """
        统一查询入口 + 轻量查询优化器（Query Planner）：
        将 CRUD 浏览、关键字过滤、主键等值/区间查询与底层 .idx/.hidx 索引融为一体，
        自动选择最优执行路径并返回 EXPLAIN 执行计划。
        strategy: 'auto' | 'hash' | 'ordered' | 'seq'
        """
        with self._lock:
            storage = self._get_table(table_name)
            idx_mgr = self.indexes[table_name]
            t0 = time.perf_counter()
            rows: List[Dict] = []
            offsets: List[int] = []
            plan_type = "seq"
            explain = ""

            if pk_range is not None:
                low, high = pk_range
                if strategy == "seq":
                    all_rows = storage.scan_all()
                    rows = [
                        r for r in all_rows
                        if r.get(storage.primary_key) is not None and low <= r.get(storage.primary_key) <= high
                    ]
                    plan_type = "seq"
                    explain = f"Seq Scan (.dat) [强制全表] · 扫描 {len(all_rows)} 行过滤区间 [{low}, {high}]"
                else:
                    offsets = idx_mgr.search_range_ordered(low, high)
                    for off in offsets:
                        rec = storage.read_by_offset(off)
                        if rec is not None:
                            rows.append(rec)
                    plan_type = "ordered_range"
                    explain = f"Ordered Binary Range Scan (.idx) O(log n) → {len(offsets)} 次 seek(.dat) · 区间 [{low}, {high}]"

            elif pk_exact is not None:
                use_mode = strategy
                if use_mode == "auto":
                    use_mode = "hash" if os.path.exists(idx_mgr.hash_idx_path) else "ordered"

                if use_mode == "hash":
                    offsets = idx_mgr.search_single_hash(pk_exact)
                    for off in offsets:
                        rec = storage.read_by_offset(off)
                        if rec is not None:
                            rows.append(rec)
                    plan_type = "hash"
                    off_str = f"offset={offsets[0]}" if offsets else "未命中"
                    explain = f"Hash Index Scan (.hidx) O(1) → seek({off_str})"
                elif use_mode == "ordered":
                    off = idx_mgr.search_single_ordered(pk_exact)
                    if off is not None:
                        offsets = [off]
                        rec = storage.read_by_offset(off)
                        if rec is not None:
                            rows.append(rec)
                    plan_type = "ordered_single"
                    off_str = f"offset={offsets[0]}" if offsets else "未命中"
                    explain = f"Ordered Binary Scan (.idx) O(log n) → seek({off_str})"
                else:
                    all_rows = storage.scan_all()
                    rows = [r for r in all_rows if r.get(storage.primary_key) == pk_exact]
                    plan_type = "seq"
                    explain = f"Seq Scan (.dat) [强制全表] O(n) · 扫描 {len(all_rows)} 行"

            else:
                all_rows = storage.scan_all()
                if keyword:
                    kw = str(keyword).strip().lower()
                    rows = [r for r in all_rows if any(kw in str(v or "").lower() for v in r.values())]
                    explain = f"Seq Scan (.dat) O(n) · 全表扫描 {len(all_rows)} 行，关键字 '{keyword}' 命中 {len(rows)} 行"
                else:
                    rows = all_rows
                    explain = f"Seq Scan (.dat) · 读取表 {table_name} 全部有效记录 ({len(rows)} 行)"
                plan_type = "seq"

            cost_ms = round((time.perf_counter() - t0) * 1000, 3)
            return {
                "columns": storage.columns,
                "primary_key": storage.primary_key,
                "rows": rows[:300],
                "total": len(rows),
                "plan_type": plan_type,
                "explain": explain,
                "offsets": offsets[:10],
                "cost_ms": cost_ms,
            }

    def select_all(self, table_name: str, where: Optional[Callable[[Dict], bool]] = None) -> List[Dict]:
        """全表扫描查询（支持传入 lambda 条件过滤）"""
        rows = self._get_table(table_name).scan_all()
        return self.query_engine.filter_rows(rows, where)

    # ===================== 2. 索引构建与基于索引的查询 =====================
    def rebuild_indexes(self, table_name: str):
        """同时构建该表的有序索引 (.idx) 与 散列索引 (.hidx)"""
        storage = self._get_table(table_name)
        idx_mgr = self.indexes[table_name]
        offset_records = storage.scan_all_with_offsets()
        idx_mgr.build_ordered_index(offset_records)
        idx_mgr.build_hash_index(offset_records)

    def find_by_pk_ordered(self, table_name: str, pk_value: Any) -> Optional[Dict]:
        """使用有序索引（二分/分块）定位 offset，再 seek 读数据文件"""
        storage = self._get_table(table_name)
        offset = self.indexes[table_name].search_single_ordered(pk_value)
        return storage.read_by_offset(offset) if offset is not None else None

    def find_by_pk_range(self, table_name: str, low: Any, high: Any) -> List[Dict]:
        """使用有序索引执行主键区间查询 [low, high]"""
        storage = self._get_table(table_name)
        offsets = self.indexes[table_name].search_range_ordered(low, high)
        results = []
        for off in offsets:
            rec = storage.read_by_offset(off)
            if rec is not None:
                results.append(rec)
        return results

    def find_by_pk_hash(self, table_name: str, pk_value: Any) -> List[Dict]:
        """使用散列索引（Hash Index）O(1) 定位 offset，再 seek 读数据文件"""
        storage = self._get_table(table_name)
        offsets = self.indexes[table_name].search_single_hash(pk_value)
        results = []
        for off in offsets:
            rec = storage.read_by_offset(off)
            if rec is not None:
                results.append(rec)
        return results

    # ===================== 3. 连接、嵌套查询、视图 =====================
    def join(
        self,
        left_table: str,
        right_table: str,
        left_on: str,
        right_on: str,
        method: str = "hash",
    ) -> List[Dict]:
        """多表等值连接：method 可选 'hash'（哈希连接）或 'nested_loop'（嵌套循环连接）"""
        l_rows = self.select_all(left_table)
        r_rows = self.select_all(right_table)
        if method == "hash":
            return self.query_engine.hash_join(left_table, l_rows, right_table, r_rows, left_on, right_on)
        if method == "nested_loop":
            return self.query_engine.nested_loop_join(left_table, l_rows, right_table, r_rows, left_on, right_on)
        raise ValueError("method 仅支持 'hash' 或 'nested_loop'")

    def subquery_in(
        self,
        outer_table: str,
        outer_col: str,
        inner_table: str,
        inner_col: str,
        inner_where: Optional[Callable[[Dict], bool]] = None,
        negate: bool = False,
    ) -> List[Dict]:
        """IN / NOT IN 嵌套查询"""
        outer_rows = self.select_all(outer_table)
        inner_rows = self.select_all(inner_table, where=inner_where)
        return self.query_engine.subquery_in(outer_rows, outer_col, inner_rows, inner_col, negate=negate)

    def create_view(
        self,
        view_name: str,
        base_table: str,
        columns: Optional[List[str]] = None,
        filter_rule: Optional[Dict[str, Any]] = None,
    ):
        """创建视图（持久化定义到 views.json）"""
        self._get_table(base_table)
        self.query_engine.create_view(view_name, base_table, columns, filter_rule)

    def query_view(self, view_name: str, extra_where: Optional[Callable[[Dict], bool]] = None) -> List[Dict]:
        """通过视图消解法查询视图"""
        view_def = self.query_engine.get_view_definition(view_name)
        base_rows = self.select_all(view_def["base_table"])
        return self.query_engine.resolve_view_rows(view_def, base_rows, extra_where=extra_where)

    # ===================== 4. 空间查询与可视化 =====================
    def spatial_bbox(
        self, table_name: str, min_x: float, min_y: float, max_x: float, max_y: float
    ) -> List[Dict]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.query_bbox(storage.scan_all(), storage.geom_col, min_x, min_y, max_x, max_y)

    def spatial_within_distance(
        self, table_name: str, center_x: float, center_y: float, radius: float, is_meters: bool = False
    ) -> List[Dict]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        if is_meters:
            return self.spatial_engine.query_within_distance_auto(
                storage.scan_all(), storage.geom_col, center_x, center_y, radius, is_meters=True
            )
        return self.spatial_engine.query_within_distance(
            storage.scan_all(), storage.geom_col, center_x, center_y, radius
        )

    def spatial_density_grid(self, table_name: str, grid_size: int = 8) -> Dict[str, Any]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.compute_density_grid(storage.scan_all(), storage.geom_col, grid_size=grid_size)

    def spatial_in_polygon(self, table_name: str, polygon_wkt: str) -> List[Dict]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.query_points_in_polygon(storage.scan_all(), storage.geom_col, polygon_wkt)

    def spatial_nearest_k(self, table_name: str, center_x: float, center_y: float, k: int = 5) -> List[Dict]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.query_nearest_k(storage.scan_all(), storage.geom_col, center_x, center_y, k)

    def spatial_convex_hull(self, table_name: str) -> Optional[Dict[str, Any]]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.compute_convex_hull(storage.scan_all(), storage.geom_col)

    def spatial_kmeans(self, table_name: str, k: int = 3) -> Dict[str, Any]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.spatial_kmeans_cluster(storage.scan_all(), storage.geom_col, k)

    def spatial_summarize_within(self, poly_table: str, target_table: str) -> List[Dict]:
        st_p = self._get_table(poly_table)
        st_t = self._get_table(target_table)
        if not st_p.geom_col or not st_t.geom_col:
            raise ValueError("参与区域内汇总的两张表都必须包含空间几何列")
        return self.spatial_engine.summarize_within(
            st_p.scan_all(), st_p.geom_col, st_p.primary_key, st_t.scan_all(), st_t.geom_col
        )

    def spatial_intersect(self, table_a: str, table_b: str) -> List[Dict]:
        st_a = self._get_table(table_a)
        st_b = self._get_table(table_b)
        if not st_a.geom_col or not st_b.geom_col:
            raise ValueError("参与空间相交的两张表都必须包含空间几何列")
        return self.spatial_engine.spatial_intersect_layers(
            st_a.scan_all(), st_a.geom_col, st_a.primary_key, st_b.scan_all(), st_b.geom_col, st_b.primary_key
        )

    def spatial_shortest_path(
        self, table_name: str, start_pk: Any, end_pk: Any, k_neighbors: int = 3
    ) -> Optional[Dict[str, Any]]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.shortest_path_dijkstra(
            storage.scan_all(), storage.geom_col, storage.primary_key, start_pk, end_pk, k_neighbors
        )

    def spatial_metrics(self, table_name: str) -> List[Dict]:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.compute_layer_metrics(storage.scan_all(), storage.geom_col, storage.primary_key)

    def visualize_table(
        self,
        table_name: str,
        label_col: Optional[str] = None,
        title: Optional[str] = None,
        save_path: Optional[str] = None,
    ) -> bool:
        storage = self._get_table(table_name)
        if not storage.geom_col:
            raise ValueError(f"表 '{table_name}' 未指定空间列 geom_col")
        return self.spatial_engine.visualize(
            storage.scan_all(),
            geom_col=storage.geom_col,
            label_col=label_col,
            title=title or f"Spatial View: {table_name}",
            save_path=save_path,
        )

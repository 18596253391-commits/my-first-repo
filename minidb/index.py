"""
index.py —— 索引层（对应方案二第 2、3 条：有序索引 + 散列索引）

完整保留了 interface2.py 的 OOP 教学架构：
1. 抽象策略接口（ABC + @abstractmethod）：
   - SortStrategy        ：排序策略（BubbleSortStrategy / QuickSortStrategy）
   - LocateStrategy      ：有序索引定位策略（BinaryLocateStrategy / BlockJumpLocateStrategy）
   - IndexFormatStrategy ：有序索引磁盘渲染策略（ReadableTableFormat）
2. 新增方案二第 3 条：
   - HashIndex           ：散列索引（分桶哈希表，支持磁盘持久化 .hidx 与 O(1) 精确查找）
3. IndexManager          ：统一管理单张表的有序索引与散列索引（构建、加载、查询、维护）
"""

from abc import ABC, abstractmethod
import json
import os
from typing import Any, Dict, List, Optional, Tuple


# ===================== 1. 排序策略接口与实现 =====================
class SortStrategy(ABC):
    @abstractmethod
    def sort(self, index_list: List[Dict]) -> List[Dict]:
        pass


class BubbleSortStrategy(SortStrategy):
    """冒泡排序 O(n^2)"""
    def sort(self, index_list: List[Dict]) -> List[Dict]:
        arr = index_list.copy()
        n = len(arr)
        for i in range(n):
            swapped = False
            for j in range(0, n - 1 - i):
                if arr[j]["key"] > arr[j + 1]["key"]:
                    arr[j], arr[j + 1] = arr[j + 1], arr[j]
                    swapped = True
            if not swapped:
                break
        return arr


class QuickSortStrategy(SortStrategy):
    """快速排序 O(n log n)"""
    def sort(self, index_list: List[Dict]) -> List[Dict]:
        arr = index_list.copy()

        def _qsub(sub: List[Dict]) -> List[Dict]:
            if len(sub) <= 1:
                return sub
            pivot = sub[len(sub) // 2]["key"]
            left = [x for x in sub if x["key"] < pivot]
            mid = [x for x in sub if x["key"] == pivot]
            right = [x for x in sub if x["key"] > pivot]
            return _qsub(left) + mid + _qsub(right)

        return _qsub(arr)


# ===================== 2. 有序索引定位策略接口与实现 =====================
class LocateStrategy(ABC):
    @abstractmethod
    def locate_single(self, index_list: List[Dict], search_key: Any) -> int:
        pass

    @abstractmethod
    def locate_range(self, index_list: List[Dict], low: Any, high: Any) -> Tuple[int, int]:
        pass


class BinaryLocateStrategy(LocateStrategy):
    """二分查找 O(log n)"""
    def locate_single(self, index_list: List[Dict], search_key: Any) -> int:
        left, right = 0, len(index_list) - 1
        res = len(index_list)
        while left <= right:
            mid = (left + right) // 2
            if index_list[mid]["key"] >= search_key:
                res = mid
                right = mid - 1
            else:
                left = mid + 1
        if res < len(index_list) and index_list[res]["key"] == search_key:
            return res
        return -1

    def locate_range(self, index_list: List[Dict], low: Any, high: Any) -> Tuple[int, int]:
        left, right, lpos = 0, len(index_list) - 1, len(index_list)
        while left <= right:
            mid = (left + right) // 2
            if index_list[mid]["key"] >= low:
                lpos = mid
                right = mid - 1
            else:
                left = mid + 1

        left, right, rpos = 0, len(index_list) - 1, -1
        while left <= right:
            mid = (left + right) // 2
            if index_list[mid]["key"] <= high:
                rpos = mid
                left = mid + 1
            else:
                right = mid - 1
        return lpos, rpos


class BlockJumpLocateStrategy(LocateStrategy):
    """分块跳跃查找 O(sqrt(n))"""
    BLOCK = 2

    def locate_single(self, index_list: List[Dict], search_key: Any) -> int:
        idx, total = 0, len(index_list)
        while idx < total and index_list[idx]["key"] < search_key:
            idx += self.BLOCK
        start = max(0, idx - self.BLOCK)
        for pos in range(start, min(idx + 1, total)):
            if index_list[pos]["key"] == search_key:
                return pos
        return -1

    def locate_range(self, index_list: List[Dict], low: Any, high: Any) -> Tuple[int, int]:
        return BinaryLocateStrategy().locate_range(index_list, low, high)


# ===================== 3. 索引格式化策略 =====================
class IndexFormatStrategy(ABC):
    @abstractmethod
    def render(self, index_list: List[Dict]) -> str:
        pass


class ReadableTableFormat(IndexFormatStrategy):
    """与 interface2.py 保持一致的可读表格格式，方便打开 .idx 直接查看"""
    def render(self, index_list: List[Dict]) -> str:
        lines = [
            "========== Index File ==========",
            f"{'No.':<6}{'Key':<12}{'Offset(bytes)':<14}",
            "-" * 36,
        ]
        for i, item in enumerate(index_list):
            lines.append(f"{i:<6}{str(item['key']):<12}{item['offset']:<14}")
        lines.append("=" * 36)
        return "\n".join(lines)


# ===================== 4. 散列索引（方案二第 3 条） =====================
class HashIndex:
    """
    基于拉链法分桶的散列索引（持久化到 <table_name>_<col>.hidx）
    原理：
    - 桶号 bucket_id = _hash(key) % bucket_count
    - 每个桶是一个列表：[{"key": k, "offset": off}, ...]（用拉链法解决哈希冲突）
    - 查询时先算桶号，只需在单个桶内查找，平均时间复杂度 O(1)
    """

    def __init__(self, index_path: str, bucket_count: int = 16):
        self.index_path = index_path
        self.bucket_count = bucket_count
        self.buckets: Dict[str, List[Dict]] = {str(i): [] for i in range(bucket_count)}
        self._loaded: bool = False

    def _bucket_id(self, key: Any) -> str:
        # 使用稳定哈希算法（不依赖 Python 每次进程随机的内置 hash 种子）
        s = str(key)
        h = 0
        for ch in s:
            h = (h * 131 + ord(ch)) & 0xFFFFFFFF
        return str(h % self.bucket_count)

    def build(self, entries: List[Dict]):
        """根据 [{"key": k, "offset": off}, ...] 构建并写入磁盘 .hidx"""
        self.buckets = {str(i): [] for i in range(self.bucket_count)}
        for item in entries:
            bid = self._bucket_id(item["key"])
            self.buckets[bid].append({"key": item["key"], "offset": item["offset"]})
        self.save()
        self._loaded = True

    def save(self):
        payload = {"bucket_count": self.bucket_count, "buckets": self.buckets}
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def load(self, force: bool = False):
        if self._loaded and not force:
            return
        if not os.path.exists(self.index_path):
            raise FileNotFoundError(f"散列索引文件不存在：{self.index_path}")
        with open(self.index_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        self.bucket_count = payload["bucket_count"]
        self.buckets = payload["buckets"]
        self._loaded = True

    def search_offsets(self, key: Any) -> List[int]:
        """精确查找：优先命中内存桶缓存，返回所有匹配 key 的磁盘 offset 列表"""
        self.load()
        bid = self._bucket_id(key)
        return [item["offset"] for item in self.buckets.get(bid, []) if item["key"] == key]


# ===================== 5. 统一索引管理器 =====================
class IndexManager:
    """
    管理某张表的索引（支持有序索引 .idx 与 散列索引 .hidx）
    通过依赖抽象策略接口实现动态联编，新增排序/查找算法无需改动本类。
    """

    SORT_MAP = {"bubble": BubbleSortStrategy, "quick": QuickSortStrategy}
    LOCATE_MAP = {"binary": BinaryLocateStrategy, "block": BlockJumpLocateStrategy}

    def __init__(
        self,
        db_dir: str,
        table_name: str,
        key_col: str,
        sort_type: str = "quick",
        locate_type: str = "binary",
        bucket_count: int = 16,
    ):
        self.db_dir = db_dir
        self.table_name = table_name
        self.key_col = key_col

        self.sort_strategy: SortStrategy = self.SORT_MAP[sort_type]()
        self.locate_strategy: LocateStrategy = self.LOCATE_MAP[locate_type]()
        self.format_strategy: IndexFormatStrategy = ReadableTableFormat()

        self.ordered_idx_path = os.path.join(db_dir, f"{table_name}_{key_col}.idx")
        self.hash_idx_path = os.path.join(db_dir, f"{table_name}_{key_col}.hidx")
        self.hash_index = HashIndex(self.hash_idx_path, bucket_count=bucket_count)
        self._ordered_cache: Optional[List[Dict]] = None

    def _parse_key(self, raw_str: str) -> Any:
        try:
            return int(raw_str)
        except ValueError:
            try:
                return float(raw_str)
            except ValueError:
                return raw_str

    def build_ordered_index(self, offset_records: List[Tuple[int, Dict]]) -> List[Dict]:
        """构建有序索引并持久化到 .idx，同时更新内存缓存"""
        entries = []
        for offset, rec in offset_records:
            key = rec.get(self.key_col)
            if key is not None:
                entries.append({"key": key, "offset": offset})
        sorted_entries = self.sort_strategy.sort(entries)
        text = self.format_strategy.render(sorted_entries)
        with open(self.ordered_idx_path, "w", encoding="utf-8") as f:
            f.write(text)
        self._ordered_cache = sorted_entries
        return sorted_entries

    def load_ordered_index(self, force: bool = False) -> List[Dict]:
        """加载有序索引（优先命中内存缓存，避免每次查询重复读盘）"""
        if self._ordered_cache is not None and not force:
            return self._ordered_cache
        if not os.path.exists(self.ordered_idx_path):
            raise FileNotFoundError(f"有序索引文件不存在：{self.ordered_idx_path}，请先构建索引！")
        entries: List[Dict] = []
        with open(self.ordered_idx_path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("=") or s.startswith("-") or "No." in s or "Index File" in s:
                    continue
                cols = s.split()
                if len(cols) >= 3:
                    entries.append({"key": self._parse_key(cols[1]), "offset": int(cols[2])})
        self._ordered_cache = entries
        return entries

    def build_hash_index(self, offset_records: List[Tuple[int, Dict]]):
        """构建散列索引并持久化到 .hidx"""
        entries = []
        for offset, rec in offset_records:
            key = rec.get(self.key_col)
            if key is not None:
                entries.append({"key": key, "offset": offset})
        self.hash_index.build(entries)

    def search_single_ordered(self, target_key: Any) -> Optional[int]:
        """有序索引单值查找，返回 offset（未命中返回 None）"""
        index_list = self.load_ordered_index()
        pos = self.locate_strategy.locate_single(index_list, target_key)
        return index_list[pos]["offset"] if pos != -1 else None

    def search_range_ordered(self, low: Any, high: Any) -> List[int]:
        """有序索引区间查找，返回命中的所有 offset 列表"""
        index_list = self.load_ordered_index()
        lpos, rpos = self.locate_strategy.locate_range(index_list, low, high)
        if lpos <= rpos:
            return [index_list[i]["offset"] for i in range(lpos, rpos + 1)]
        return []

    def search_single_hash(self, target_key: Any) -> List[int]:
        """散列索引精确查找，返回命中的所有 offset 列表"""
        return self.hash_index.search_offsets(target_key)

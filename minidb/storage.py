"""
storage.py —— 存储层（对应方案二第 1 条：基于文件系统的通用多列表与增删改查）

设计思路：
1. 每张表对应两个文件：
   - <table_name>.schema.json ：存表结构（表名、主键列、所有列名、空间列等）
   - <table_name>.dat         ：存变长记录（每行一条 JSON，UTF-8 编码，自带 "_deleted" 墓碑删除标记）
2. 为什么每行用 JSON？
   - 初学者最容易看懂，直接用记事本打开就能检查数据；
   - 天然支持任意字段名、任意列数、变长文本以及空间 WKT 字符串；
   - 保留了 interface2.py 的核心灵魂：二进制模式 "rb" + tell() 拿字节偏移 offset + seek(offset) 随机读！
3. 增删改查（CRUD）如何与磁盘配合：
   - INSERT：以追加模式 "ab" 写到文件末尾，返回新记录的 offset；
   - SELECT（按 offset）：直接 seek(offset) + readline()，O(1) 精准读取；
   - DELETE：采用“墓碑标记”或重写/压缩整理（compact），避免每次删一条就重写整个大文件；
   - UPDATE：追加写入新版本，旧版本标记删除，同步通知索引更新。
"""

import json
import os
from typing import Dict, List, Optional, Tuple


class TableStorage:
    """单张表的磁盘存储管理器"""

    def __init__(self, db_dir: str, table_name: str, primary_key: str, columns: List[str], geom_col: Optional[str] = None):
        self.db_dir = db_dir
        self.table_name = table_name
        self.primary_key = primary_key
        self.columns = columns
        self.geom_col = geom_col

        os.makedirs(self.db_dir, exist_ok=True)
        self.schema_path = os.path.join(self.db_dir, f"{table_name}.schema.json")
        self.data_path = os.path.join(self.db_dir, f"{table_name}.dat")

    def save_schema(self):
        """将表结构元数据持久化到磁盘"""
        schema = {
            "table_name": self.table_name,
            "primary_key": self.primary_key,
            "columns": self.columns,
            "geom_col": self.geom_col,
        }
        with open(self.schema_path, "w", encoding="utf-8") as f:
            json.dump(schema, f, ensure_ascii=False, indent=2)
        if not os.path.exists(self.data_path):
            open(self.data_path, "wb").close()

    @classmethod
    def load(cls, db_dir: str, table_name: str) -> "TableStorage":
        """从磁盘加载已有表的元数据"""
        schema_path = os.path.join(db_dir, f"{table_name}.schema.json")
        if not os.path.exists(schema_path):
            raise FileNotFoundError(f"表 '{table_name}' 不存在（未找到 {schema_path}）")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
        return cls(
            db_dir=db_dir,
            table_name=schema["table_name"],
            primary_key=schema["primary_key"],
            columns=schema["columns"],
            geom_col=schema.get("geom_col"),
        )

    def _encode_record(self, record: Dict, deleted: bool = False) -> bytes:
        payload = {"_deleted": deleted, "data": record}
        return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")

    def _decode_line(self, raw_line: bytes) -> Optional[Tuple[bool, Dict]]:
        text = raw_line.decode("utf-8").strip()
        if not text:
            return None
        obj = json.loads(text)
        return obj.get("_deleted", False), obj.get("data", {})

    def insert_record(self, record: Dict) -> int:
        """
        追加写入一条记录，返回该记录在 .dat 文件中的起始字节偏移 offset
        """
        if self.primary_key not in record:
            raise ValueError(f"插入失败：缺少主键列 '{self.primary_key}'")
        # 补齐未传入的列为 None
        normalized = {col: record.get(col) for col in self.columns}
        raw = self._encode_record(normalized, deleted=False)
        with open(self.data_path, "ab") as f:
            offset = f.tell()
            f.write(raw)
        return offset

    def read_by_offset(self, offset: int) -> Optional[Dict]:
        """
        核心：根据字节偏移 offset，使用 seek() 直接随机读取一条记录（不扫描全表）
        """
        with open(self.data_path, "rb") as f:
            f.seek(offset)
            raw_line = f.readline()
            if not raw_line:
                return None
            decoded = self._decode_line(raw_line)
            if not decoded:
                return None
            deleted, data = decoded
            return None if deleted else data

    def scan_all_with_offsets(self) -> List[Tuple[int, Dict]]:
        """
        全表顺序扫描（仅在构建索引、无索引查询或整理表时使用）
        返回 [(offset, record_dict), ...]
        """
        results: List[Tuple[int, Dict]] = []
        if not os.path.exists(self.data_path):
            return results
        with open(self.data_path, "rb") as f:
            while True:
                offset = f.tell()
                raw_line = f.readline()
                if not raw_line:
                    break
                decoded = self._decode_line(raw_line)
                if not decoded:
                    continue
                deleted, data = decoded
                if not deleted:
                    results.append((offset, data))
        return results

    def scan_all(self) -> List[Dict]:
        """返回表内所有有效记录"""
        return [rec for _, rec in self.scan_all_with_offsets()]

    def rewrite_all(self, records: List[Dict]) -> List[Tuple[int, Dict]]:
        """
        重写数据文件（用于清理已删除记录的垃圾空间，或更新/删除后的紧凑持久化）
        返回重写后每条记录的新 (offset, record)
        """
        new_entries: List[Tuple[int, Dict]] = []
        tmp_path = self.data_path + ".tmp"
        with open(tmp_path, "wb") as f:
            for rec in records:
                offset = f.tell()
                f.write(self._encode_record(rec, deleted=False))
                new_entries.append((offset, rec))
        os.replace(tmp_path, self.data_path)
        return new_entries

    def delete_by_pk(self, pk_value) -> bool:
        """
        按主键删除记录：过滤掉目标记录并紧凑重写数据文件
        （小规模教学数据库用紧凑重写最干净，避免磁盘碎片导致旧 offset 失效；
         调用方 Database 会在删除后自动同步重建/更新索引）
        """
        rows = self.scan_all()
        kept = [r for r in rows if r.get(self.primary_key) != pk_value]
        if len(kept) == len(rows):
            return False
        self.rewrite_all(kept)
        return True

    def update_by_pk(self, pk_value, updates: Dict) -> bool:
        """
        按主键更新记录字段，返回是否找到并更新成功
        """
        rows = self.scan_all()
        updated = False
        for r in rows:
            if r.get(self.primary_key) == pk_value:
                for k, v in updates.items():
                    if k in self.columns:
                        r[k] = v
                updated = True
                break
        if updated:
            self.rewrite_all(rows)
        return updated

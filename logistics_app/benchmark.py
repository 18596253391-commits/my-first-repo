"""
benchmark.py —— 索引性能对比压测脚本（全组报告通用加分素材）

测试内容：
向测试表写入 N 条变长订单记录，随机抽取 Q 个主键，对比 3 种查找方式的耗时：
1. 无索引全表顺序扫描（O(n)）
2. 有序索引二分查找 + seek 读盘（O(log n)）
3. 散列索引分桶查找 + seek 读盘（O(1)）

并自动保存对比柱状图 benchmark_chart.png，方便直接插入实验报告！
"""

import os
import random
import shutil
import sys
import time

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database


def run_benchmark(num_records: int = 1500, num_queries: int = 100):
    bench_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench_data")
    if os.path.exists(bench_dir):
        shutil.rmtree(bench_dir)

    db = Database(bench_dir, sort_type="quick", locate_type="binary")
    db.create_table(
        "bench_orders",
        primary_key="order_id",
        columns=["order_id", "receiver", "weight_kg", "geom"],
        geom_col="geom",
    )

    ids = list(range(1, num_records + 1))
    random.shuffle(ids)
    records = [
        {
            "order_id": oid,
            "receiver": f"客户_{oid}",
            "weight_kg": round(random.uniform(0.5, 20.0), 2),
            "geom": f"POINT({random.uniform(0, 100):.1f} {random.uniform(0, 100):.1f})",
        }
        for oid in ids
    ]

    t0 = time.perf_counter()
    db.insert_many("bench_orders", records, rebuild_index=True)
    build_ms = (time.perf_counter() - t0) * 1000

    query_keys = random.sample(ids, num_queries)

    # 1. 无索引全表扫描
    t0 = time.perf_counter()
    for k in query_keys:
        _ = db.select_all("bench_orders", where=lambda r, target=k: r["order_id"] == target)
    scan_ms = (time.perf_counter() - t0) * 1000

    # 2. 有序索引（二分 + seek）
    t0 = time.perf_counter()
    for k in query_keys:
        _ = db.find_by_pk_ordered("bench_orders", k)
    ordered_ms = (time.perf_counter() - t0) * 1000

    # 3. 散列索引（分桶 + seek）
    t0 = time.perf_counter()
    for k in query_keys:
        _ = db.find_by_pk_hash("bench_orders", k)
    hash_ms = (time.perf_counter() - t0) * 1000

    print(f"=== MiniDB 索引性能压测（数据量: {num_records} 条，查询次数: {num_queries} 次）===")
    print(f"建表 + 建双索引耗时     : {build_ms:8.2f} ms")
    print(f"1. 无索引全表扫描 O(n)  : {scan_ms:8.2f} ms")
    print(f"2. 有序二分索引 O(logn) : {ordered_ms:8.2f} ms  (提速 {scan_ms / max(ordered_ms, 0.01):.1f}x)")
    print(f"3. 散列索引 O(1)        : {hash_ms:8.2f} ms  (提速 {scan_ms / max(hash_ms, 0.01):.1f}x)")

    # 生成柱状图
    try:
        import matplotlib.pyplot as plt

        plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

        labels = ["无索引全表扫描\nO(n)", "有序二分索引\nO(log n)", "散列索引\nO(1)"]
        values = [scan_ms, ordered_ms, hash_ms]
        colors = ["#ef4444", "#3b82f6", "#10b981"]

        fig, ax = plt.subplots(figsize=(6.5, 4.5))
        bars = ax.bar(labels, values, color=colors, width=0.5)
        for bar, val in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, val + max(values) * 0.02, f"{val:.1f} ms", ha="center", fontsize=10)

        ax.set_ylabel("总查询耗时 (ms)")
        ax.set_title(f"MiniDB 查询性能对比（{num_records} 条记录 × {num_queries} 次查询）")
        ax.grid(axis="y", linestyle="--", alpha=0.4)

        chart_path = os.path.join(bench_dir, "benchmark_chart.png")
        plt.savefig(chart_path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"[Chart] 性能对比图已保存至：{chart_path}")
    except ImportError:
        print("⚠️ 未安装 matplotlib，跳过绘图")


if __name__ == "__main__":
    run_benchmark()

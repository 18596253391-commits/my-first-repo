"""
app_gui.py —— 公园绿地管理信息系统（基于小组共用 MiniDB 引擎）

运行方式：
    python park_app/app_gui.py
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database
from park_app.init_park_data import DATA_DIR, init_park_db, render_park_map

APP_TITLE = "公园绿地管理信息系统 (基于 MiniDB)"


class ParkApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1000x660")

        if not os.path.exists(os.path.join(DATA_DIR, "park.schema.json")):
            self.db = init_park_db(reset=True)
        else:
            self.db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

        self._build_ui()
        self._refresh_table_view()

    def _build_ui(self):
        notebook = ttk.Notebook(self)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.tab_crud = ttk.Frame(notebook)
        self.tab_index = ttk.Frame(notebook)
        self.tab_adv = ttk.Frame(notebook)
        self.tab_spatial = ttk.Frame(notebook)

        notebook.add(self.tab_crud, text="1. 数据表浏览与增删改")
        notebook.add(self.tab_index, text="2. 有序索引与散列索引查询")
        notebook.add(self.tab_adv, text="3. 多表连接 / 嵌套查询 / 视图")
        notebook.add(self.tab_spatial, text="4. 空间查询与 GIS 地图")

        self._build_crud_tab()
        self._build_index_tab()
        self._build_adv_tab()
        self._build_spatial_tab()

    @staticmethod
    def _populate_tree(tree: ttk.Treeview, rows: list):
        tree.delete(*tree.get_children())
        if not rows:
            tree["columns"] = ("info",)
            tree.heading("info", text="提示")
            tree.insert("", tk.END, values=("无匹配记录",))
            return
        cols = list(rows[0].keys())
        tree["columns"] = cols
        for c in cols:
            tree.heading(c, text=c)
            tree.column(c, width=110, anchor="center")
        for r in rows:
            tree.insert("", tk.END, values=[r.get(c, "") for c in cols])

    # ===================== Tab 1: CRUD =====================
    def _build_crud_tab(self):
        top = ttk.Frame(self.tab_crud)
        top.pack(fill=tk.X, pady=6)

        ttk.Label(top, text="选择数据表：").pack(side=tk.LEFT, padx=4)
        self.table_var = tk.StringVar(value="green_plot")
        ttk.Combobox(
            top, textvariable=self.table_var, values=list(self.db.tables.keys()), state="readonly", width=18
        ).pack(side=tk.LEFT, padx=4)
        self.table_var.trace_add("write", lambda *_: self._refresh_table_view())

        ttk.Button(top, text="刷新表", command=self._refresh_table_view).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="删除选中行", command=self._delete_selected_row).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="重置演示数据", command=self._reset_demo_data).pack(side=tk.RIGHT, padx=4)

        self.crud_tree = ttk.Treeview(self.tab_crud, show="headings", height=22)
        self.crud_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _refresh_table_view(self):
        tname = self.table_var.get()
        if tname in self.db.tables:
            self._populate_tree(self.crud_tree, self.db.select_all(tname))

    def _delete_selected_row(self):
        sel = self.crud_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选中一行记录")
            return
        tname = self.table_var.get()
        pk_col = self.db.tables[tname].primary_key
        cols = self.crud_tree["columns"]
        vals = self.crud_tree.item(sel[0], "values")
        pk_val = vals[cols.index(pk_col)]
        if self.db.delete(tname, pk_val):
            messagebox.showinfo("成功", f"已删除 {tname}.{pk_col}={pk_val}，并自动刷新索引！")
            self._refresh_table_view()

    def _reset_demo_data(self):
        self.db = init_park_db(reset=True)
        self._refresh_table_view()
        messagebox.showinfo("提示", "已重置为初始 17 张表与索引数据！")

    # ===================== Tab 2: 索引查询 =====================
    def _build_index_tab(self):
        bar = ttk.Frame(self.tab_index)
        bar.pack(fill=tk.X, pady=8)

        ttk.Label(bar, text="表：").pack(side=tk.LEFT, padx=4)
        self.idx_table_var = tk.StringVar(value="green_plot")
        ttk.Combobox(
            bar, textvariable=self.idx_table_var, values=list(self.db.tables.keys()), state="readonly", width=14
        ).pack(side=tk.LEFT, padx=4)

        ttk.Label(bar, text="主键单值 / 下界：").pack(side=tk.LEFT, padx=4)
        self.idx_key1 = ttk.Entry(bar, width=10)
        self.idx_key1.insert(0, "G002")
        self.idx_key1.pack(side=tk.LEFT, padx=4)

        ttk.Label(bar, text="区间上界：").pack(side=tk.LEFT, padx=4)
        self.idx_key2 = ttk.Entry(bar, width=10)
        self.idx_key2.insert(0, "G006")
        self.idx_key2.pack(side=tk.LEFT, padx=4)

        ttk.Button(bar, text="有序索引单值查", command=self._run_ordered_single).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="有序索引区间查", command=self._run_ordered_range).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="散列索引精确查", command=self._run_hash_single).pack(side=tk.LEFT, padx=4)

        self.idx_tree = ttk.Treeview(self.tab_index, show="headings", height=20)
        self.idx_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _run_ordered_single(self):
        res = self.db.find_by_pk_ordered(self.idx_table_var.get(), self.idx_key1.get().strip())
        self._populate_tree(self.idx_tree, [res] if res else [])

    def _run_ordered_range(self):
        res = self.db.find_by_pk_range(self.idx_table_var.get(), self.idx_key1.get().strip(), self.idx_key2.get().strip())
        self._populate_tree(self.idx_tree, res)

    def _run_hash_single(self):
        res = self.db.find_by_pk_hash(self.idx_table_var.get(), self.idx_key1.get().strip())
        self._populate_tree(self.idx_tree, res)

    # ===================== Tab 3: 高级查询与视图 =====================
    def _build_adv_tab(self):
        bar = ttk.Frame(self.tab_adv)
        bar.pack(fill=tk.X, pady=8)

        ttk.Button(
            bar,
            text="哈希连接：绿地 JOIN 公园",
            command=lambda: self._populate_tree(
                self.adv_tree, self.db.join("green_plot", "park", "park_id", "park_id", method="hash")
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="嵌套循环连接：养护记录 JOIN 员工",
            command=lambda: self._populate_tree(
                self.adv_tree, self.db.join("maintenance", "staff", "staff_id", "staff_id", method="nested_loop")
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="嵌套查询：有缺水植物的绿地",
            command=lambda: self._populate_tree(
                self.adv_tree,
                self.db.subquery_in(
                    "green_plot", "plot_id", "plant_record", "plot_id", inner_where=lambda r: r["status"] == "缺水"
                ),
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="查询视图：乔木林视图(arbor_view)",
            command=lambda: self._populate_tree(self.adv_tree, self.db.query_view("arbor_view")),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="查询视图：完好设施视图(intact_facility_view)",
            command=lambda: self._populate_tree(self.adv_tree, self.db.query_view("intact_facility_view")),
        ).pack(side=tk.LEFT, padx=4)

        self.adv_tree = ttk.Treeview(self.tab_adv, show="headings", height=20)
        self.adv_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    # ===================== Tab 4: 空间查询与地图 =====================
    def _build_spatial_tab(self):
        bar = ttk.Frame(self.tab_spatial)
        bar.pack(fill=tk.X, pady=8)

        ttk.Label(bar, text="经度:").pack(side=tk.LEFT, padx=3)
        self.sp_x = ttk.Entry(bar, width=9)
        self.sp_x.insert(0, "114.3035")
        self.sp_x.pack(side=tk.LEFT, padx=3)

        ttk.Label(bar, text="纬度:").pack(side=tk.LEFT, padx=3)
        self.sp_y = ttk.Entry(bar, width=9)
        self.sp_y.insert(0, "30.5065")
        self.sp_y.pack(side=tk.LEFT, padx=3)

        ttk.Label(bar, text="半径(度):").pack(side=tk.LEFT, padx=3)
        self.sp_r = ttk.Entry(bar, width=7)
        self.sp_r.insert(0, "0.010")
        self.sp_r.pack(side=tk.LEFT, padx=3)

        ttk.Button(bar, text="查洪山公园附近绿地", command=self._run_spatial_dist).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="矩形拉框查绿地", command=self._run_spatial_bbox).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="生成公园绿地 GIS 地图", command=self._run_draw_map).pack(side=tk.RIGHT, padx=4)

        self.sp_tree = ttk.Treeview(self.tab_spatial, show="headings", height=20)
        self.sp_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _run_spatial_dist(self):
        x = float(self.sp_x.get().strip())
        y = float(self.sp_y.get().strip())
        r = float(self.sp_r.get().strip())
        self._populate_tree(self.sp_tree, self.db.spatial_within_distance("green_plot", x, y, r))

    def _run_spatial_bbox(self):
        rows = self.db.spatial_bbox("green_plot", 114.300, 30.500, 114.313, 30.513)
        self._populate_tree(self.sp_tree, rows)

    def _run_draw_map(self):
        out_png = os.path.join(DATA_DIR, "park_map.png")
        if render_park_map(self.db, out_png):
            messagebox.showinfo("地图已生成", f"已保存至：\n{out_png}")
            os.startfile(out_png)


if __name__ == "__main__":
    app = ParkApp()
    app.mainloop()

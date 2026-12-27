"""
app_gui.py —— 校园共享单车空间管理系统（基于小组共用 MiniDB 引擎）

运行方式：
    python bike_app/app_gui.py
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from bike_app.init_bike_data import DATA_DIR, init_bike_db, render_bike_map
from minidb import Database

APP_TITLE = "校园共享单车空间管理系统 (基于 MiniDB)"


class BikeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1000x660")

        if not os.path.exists(os.path.join(DATA_DIR, "bike.schema.json")):
            self.db = init_bike_db(reset=True)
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
        self.table_var = tk.StringVar(value="bike")
        self.table_combo = ttk.Combobox(
            top, textvariable=self.table_var, values=list(self.db.tables.keys()), state="readonly", width=18
        )
        self.table_combo.pack(side=tk.LEFT, padx=4)
        self.table_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_table_view())

        ttk.Button(top, text="刷新表", command=self._refresh_table_view).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="新增单车", command=self._open_add_bike_dialog).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="删除选中行", command=self._delete_selected_row).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="重置演示数据", command=self._reset_demo_data).pack(side=tk.RIGHT, padx=4)

        self.crud_tree = ttk.Treeview(self.tab_crud, show="headings", height=22)
        self.crud_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _refresh_table_view(self):
        rows = self.db.select_all(self.table_var.get())
        self._populate_tree(self.crud_tree, rows)

    def _delete_selected_row(self):
        sel = self.crud_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选中一行记录")
            return
        tname = self.table_var.get()
        pk_col = self.db.tables[tname].primary_key
        cols = self.crud_tree["columns"]
        vals = self.crud_tree.item(sel[0], "values")
        pk_raw = vals[cols.index(pk_col)]
        try:
            pk_val = int(pk_raw)
        except ValueError:
            pk_val = pk_raw
        if self.db.delete(tname, pk_val):
            messagebox.showinfo("成功", f"已删除 {tname}.{pk_col}={pk_val}，并自动同步刷新索引！")
            self._refresh_table_view()

    def _open_add_bike_dialog(self):
        win = tk.Toplevel(self)
        win.title("新增共享单车（自动刷新索引）")
        win.geometry("380x320")

        fields = [
            ("bike_id (主键整数)", "3099"),
            ("bike_no (车牌号)", "BK-0099"),
            ("bike_type (普通/电助力)", "电助力"),
            ("status (可用/骑行中/维修)", "可用"),
            ("battery (电量0-100)", "90"),
            ("spot_id (停车点ID)", "2001"),
            ("geom (WKT经纬度点)", "POINT(114.3605 30.5282)"),
        ]
        entries = {}
        for i, (label, default) in enumerate(fields):
            ttk.Label(win, text=label).grid(row=i, column=0, padx=8, pady=5, sticky="e")
            ent = ttk.Entry(win, width=24)
            ent.insert(0, default)
            ent.grid(row=i, column=1, padx=8, pady=5)
            entries[label.split()[0]] = ent

        def submit():
            try:
                bat_str = entries["battery"].get().strip()
                rec = {
                    "bike_id": int(entries["bike_id"].get().strip()),
                    "bike_no": entries["bike_no"].get().strip(),
                    "bike_type": entries["bike_type"].get().strip(),
                    "status": entries["status"].get().strip(),
                    "battery": int(bat_str) if bat_str else None,
                    "purchase_date": "2026-12-20",
                    "spot_id": int(entries["spot_id"].get().strip()),
                    "geom": entries["geom"].get().strip(),
                }
                self.db.insert("bike", rec, auto_rebuild_index=True)
                self.table_var.set("bike")
                self._refresh_table_view()
                win.destroy()
                messagebox.showinfo("成功", "单车已写入并同步刷新有序/散列索引！")
            except Exception as exc:
                messagebox.showerror("错误", str(exc))

        ttk.Button(win, text="确定写入", command=submit).grid(row=len(fields), column=0, columnspan=2, pady=12)

    def _reset_demo_data(self):
        self.db = init_bike_db(reset=True)
        self._refresh_table_view()
        messagebox.showinfo("提示", "已重置为初始 10 张表与索引数据！")

    # ===================== Tab 2: 索引查询 =====================
    def _build_index_tab(self):
        bar = ttk.Frame(self.tab_index)
        bar.pack(fill=tk.X, pady=8)

        ttk.Label(bar, text="表：").pack(side=tk.LEFT, padx=4)
        self.idx_table_var = tk.StringVar(value="bike")
        ttk.Combobox(
            bar, textvariable=self.idx_table_var, values=list(self.db.tables.keys()), state="readonly", width=14
        ).pack(side=tk.LEFT, padx=4)

        ttk.Label(bar, text="主键单值 / 下界：").pack(side=tk.LEFT, padx=4)
        self.idx_key1 = ttk.Entry(bar, width=10)
        self.idx_key1.insert(0, "3003")
        self.idx_key1.pack(side=tk.LEFT, padx=4)

        ttk.Label(bar, text="区间上界：").pack(side=tk.LEFT, padx=4)
        self.idx_key2 = ttk.Entry(bar, width=10)
        self.idx_key2.insert(0, "3008")
        self.idx_key2.pack(side=tk.LEFT, padx=4)

        ttk.Button(bar, text="有序索引单值查", command=self._run_ordered_single).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="有序索引区间查", command=self._run_ordered_range).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="散列索引精确查", command=self._run_hash_single).pack(side=tk.LEFT, padx=4)

        self.idx_tree = ttk.Treeview(self.tab_index, show="headings", height=20)
        self.idx_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _run_ordered_single(self):
        try:
            k = int(self.idx_key1.get().strip())
            res = self.db.find_by_pk_ordered(self.idx_table_var.get(), k)
            self._populate_tree(self.idx_tree, [res] if res else [])
        except Exception as exc:
            messagebox.showerror("错误", str(exc))

    def _run_ordered_range(self):
        try:
            low = int(self.idx_key1.get().strip())
            high = int(self.idx_key2.get().strip())
            res = self.db.find_by_pk_range(self.idx_table_var.get(), low, high)
            self._populate_tree(self.idx_tree, res)
        except Exception as exc:
            messagebox.showerror("错误", str(exc))

    def _run_hash_single(self):
        try:
            k = int(self.idx_key1.get().strip())
            res = self.db.find_by_pk_hash(self.idx_table_var.get(), k)
            self._populate_tree(self.idx_tree, res)
        except Exception as exc:
            messagebox.showerror("错误", str(exc))

    # ===================== Tab 3: 高级查询与视图 =====================
    def _build_adv_tab(self):
        bar = ttk.Frame(self.tab_adv)
        bar.pack(fill=tk.X, pady=8)

        ttk.Button(
            bar,
            text="哈希连接：单车 JOIN 停车点",
            command=lambda: self._populate_tree(
                self.adv_tree, self.db.join("bike", "spot", "spot_id", "spot_id", method="hash")
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="嵌套循环连接：订单 JOIN 用户",
            command=lambda: self._populate_tree(
                self.adv_tree, self.db.join("ride_order", "app_user", "user_id", "user_id", method="nested_loop")
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="嵌套查询：含电助力车的停车点",
            command=lambda: self._populate_tree(
                self.adv_tree,
                self.db.subquery_in(
                    "spot", "spot_id", "bike", "spot_id", inner_where=lambda b: b["bike_type"] == "电助力"
                ),
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="查询视图：可用单车(v_available_bikes)",
            command=lambda: self._populate_tree(self.adv_tree, self.db.query_view("v_available_bikes")),
        ).pack(side=tk.LEFT, padx=4)

        self.adv_tree = ttk.Treeview(self.tab_adv, show="headings", height=20)
        self.adv_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    # ===================== Tab 4: 空间查询与地图 =====================
    def _build_spatial_tab(self):
        bar = ttk.Frame(self.tab_spatial)
        bar.pack(fill=tk.X, pady=8)

        ttk.Label(bar, text="经度:").pack(side=tk.LEFT, padx=3)
        self.sp_x = ttk.Entry(bar, width=9)
        self.sp_x.insert(0, "114.3600")
        self.sp_x.pack(side=tk.LEFT, padx=3)

        ttk.Label(bar, text="纬度:").pack(side=tk.LEFT, padx=3)
        self.sp_y = ttk.Entry(bar, width=9)
        self.sp_y.insert(0, "30.5280")
        self.sp_y.pack(side=tk.LEFT, padx=3)

        ttk.Label(bar, text="半径(度, 0.005≈500m):").pack(side=tk.LEFT, padx=3)
        self.sp_r = ttk.Entry(bar, width=7)
        self.sp_r.insert(0, "0.006")
        self.sp_r.pack(side=tk.LEFT, padx=3)

        ttk.Button(bar, text="查附近单车", command=self._run_spatial_dist).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="查主校区内所有停车点", command=self._run_spatial_poly).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="生成校园单车 GIS 地图", command=self._run_draw_map).pack(side=tk.RIGHT, padx=4)

        self.sp_tree = ttk.Treeview(self.tab_spatial, show="headings", height=20)
        self.sp_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _run_spatial_dist(self):
        try:
            x = float(self.sp_x.get().strip())
            y = float(self.sp_y.get().strip())
            r = float(self.sp_r.get().strip())
            rows = self.db.spatial_within_distance("bike", x, y, r)
            self._populate_tree(self.sp_tree, rows)
        except Exception as exc:
            messagebox.showerror("错误", str(exc))

    def _run_spatial_poly(self):
        campuses = self.db.select_all("campus", where=lambda c: c["campus_id"] == 1001)
        if campuses:
            rows = self.db.spatial_in_polygon("spot", campuses[0]["geom"])
            self._populate_tree(self.sp_tree, rows)

    def _run_draw_map(self):
        out_png = os.path.join(DATA_DIR, "bike_map.png")
        if render_bike_map(self.db, out_png):
            messagebox.showinfo("地图已生成", f"已保存至：\n{out_png}")
            os.startfile(out_png)


if __name__ == "__main__":
    app = BikeApp()
    app.mainloop()

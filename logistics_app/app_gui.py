"""
app_gui.py —— 城市物流网点与配送路径空间管理系统（Tkinter 桌面图形界面）

运行方式：
    python logistics_app/app_gui.py

其他 4 位组员如果想复用这套界面做自己的系统，只需要修改本文件顶部的 APP_TITLE、DATA_DIR 以及对应的默认表名和业务按钮即可！
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from logistics_app.init_logistics_data import DATA_DIR, init_logistics_db, render_combined_map
from minidb import Database

APP_TITLE = "城市物流网点与配送路径空间管理系统 (基于 MiniDB)"


class LogisticsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("980x660")

        # 若尚未初始化数据则自动初始化
        if not os.path.exists(os.path.join(DATA_DIR, "orders.schema.json")):
            self.db = init_logistics_db(reset=True)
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

    # ===================== 通用结果表格辅助 =====================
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

    # ===================== Tab 1: 浏览与增删改 =====================
    def _build_crud_tab(self):
        top = ttk.Frame(self.tab_crud)
        top.pack(fill=tk.X, pady=6)

        ttk.Label(top, text="选择数据表：").pack(side=tk.LEFT, padx=4)
        self.table_var = tk.StringVar(value="orders")
        self.table_combo = ttk.Combobox(
            top, textvariable=self.table_var, values=list(self.db.tables.keys()), state="readonly", width=18
        )
        self.table_combo.pack(side=tk.LEFT, padx=4)
        self.table_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_table_view())

        ttk.Button(top, text="刷新表", command=self._refresh_table_view).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="新增订单示例", command=self._open_add_order_dialog).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="删除选中行", command=self._delete_selected_row).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="重置演示数据", command=self._reset_demo_data).pack(side=tk.RIGHT, padx=4)

        self.crud_tree = ttk.Treeview(self.tab_crud, show="headings", height=22)
        self.crud_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _refresh_table_view(self):
        tname = self.table_var.get()
        rows = self.db.select_all(tname)
        self._populate_tree(self.crud_tree, rows)

    def _delete_selected_row(self):
        sel = self.crud_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在表格中选中一行记录")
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
            messagebox.showinfo("成功", f"已删除 {tname}.{pk_col}={pk_val}，并自动同步更新索引！")
            self._refresh_table_view()

    def _open_add_order_dialog(self):
        win = tk.Toplevel(self)
        win.title("新增快递订单（自动更新有序与散列索引）")
        win.geometry("360x280")

        fields = [
            ("order_id (整数主键)", "1099"),
            ("receiver (收件人)", "新客户"),
            ("weight_kg (重量kg)", "4.5"),
            ("status (状态)", "待派送"),
            ("station_id (网点ID)", "101"),
            ("geom (WKT点坐标)", "POINT(30 30)"),
        ]
        entries = {}
        for i, (label, default) in enumerate(fields):
            ttk.Label(win, text=label).grid(row=i, column=0, padx=8, pady=5, sticky="e")
            ent = ttk.Entry(win, width=22)
            ent.insert(0, default)
            ent.grid(row=i, column=1, padx=8, pady=5)
            entries[label.split()[0]] = ent

        def submit():
            try:
                rec = {
                    "order_id": int(entries["order_id"].get().strip()),
                    "receiver": entries["receiver"].get().strip(),
                    "weight_kg": float(entries["weight_kg"].get().strip()),
                    "status": entries["status"].get().strip(),
                    "station_id": int(entries["station_id"].get().strip()),
                    "geom": entries["geom"].get().strip(),
                }
                self.db.insert("orders", rec, auto_rebuild_index=True)
                self.table_var.set("orders")
                self._refresh_table_view()
                win.destroy()
                messagebox.showinfo("成功", "订单已写入磁盘并同步刷新索引！")
            except Exception as exc:
                messagebox.showerror("错误", str(exc))

        ttk.Button(win, text="确定写入", command=submit).grid(row=len(fields), column=0, columnspan=2, pady=12)

    def _reset_demo_data(self):
        self.db = init_logistics_db(reset=True)
        self._refresh_table_view()
        messagebox.showinfo("提示", "已重置为初始 7 张表与索引数据！")

    # ===================== Tab 2: 索引查询 =====================
    def _build_index_tab(self):
        bar = ttk.Frame(self.tab_index)
        bar.pack(fill=tk.X, pady=8)

        ttk.Label(bar, text="表：").pack(side=tk.LEFT, padx=4)
        self.idx_table_var = tk.StringVar(value="orders")
        ttk.Combobox(
            bar, textvariable=self.idx_table_var, values=list(self.db.tables.keys()), state="readonly", width=14
        ).pack(side=tk.LEFT, padx=4)

        ttk.Label(bar, text="主键单值 / 下界：").pack(side=tk.LEFT, padx=4)
        self.idx_key1 = ttk.Entry(bar, width=10)
        self.idx_key1.insert(0, "1003")
        self.idx_key1.pack(side=tk.LEFT, padx=4)

        ttk.Label(bar, text="区间上界：").pack(side=tk.LEFT, padx=4)
        self.idx_key2 = ttk.Entry(bar, width=10)
        self.idx_key2.insert(0, "1006")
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

    # ===================== Tab 3: 多表连接 / 嵌套 / 视图 =====================
    def _build_adv_tab(self):
        bar = ttk.Frame(self.tab_adv)
        bar.pack(fill=tk.X, pady=8)

        ttk.Button(
            bar,
            text="哈希连接：订单 JOIN 网点",
            command=lambda: self._populate_tree(
                self.adv_tree, self.db.join("orders", "stations", "station_id", "station_id", method="hash")
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="嵌套循环连接：配送员 JOIN 车辆",
            command=lambda: self._populate_tree(
                self.adv_tree, self.db.join("couriers", "vehicles", "courier_id", "courier_id", method="nested_loop")
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="嵌套查询：含重货(>=10kg)的网点",
            command=lambda: self._populate_tree(
                self.adv_tree,
                self.db.subquery_in(
                    "stations", "station_id", "orders", "station_id", inner_where=lambda r: r["weight_kg"] >= 10.0
                ),
            ),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            bar,
            text="查询视图：大件订单(v_heavy_orders)",
            command=lambda: self._populate_tree(self.adv_tree, self.db.query_view("v_heavy_orders")),
        ).pack(side=tk.LEFT, padx=4)

        self.adv_tree = ttk.Treeview(self.tab_adv, show="headings", height=20)
        self.adv_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    # ===================== Tab 4: 空间查询与可视化 =====================
    def _build_spatial_tab(self):
        bar = ttk.Frame(self.tab_spatial)
        bar.pack(fill=tk.X, pady=8)

        ttk.Label(bar, text="中心 X:").pack(side=tk.LEFT, padx=3)
        self.sp_x = ttk.Entry(bar, width=6)
        self.sp_x.insert(0, "25")
        self.sp_x.pack(side=tk.LEFT, padx=3)

        ttk.Label(bar, text="中心 Y:").pack(side=tk.LEFT, padx=3)
        self.sp_y = ttk.Entry(bar, width=6)
        self.sp_y.insert(0, "25")
        self.sp_y.pack(side=tk.LEFT, padx=3)

        ttk.Label(bar, text="半径(km):").pack(side=tk.LEFT, padx=3)
        self.sp_r = ttk.Entry(bar, width=6)
        self.sp_r.insert(0, "30")
        self.sp_r.pack(side=tk.LEFT, padx=3)

        ttk.Button(bar, text="查附近订单", command=self._run_spatial_dist).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="查城西片区内订单", command=self._run_spatial_poly).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="生成综合 GIS 地图", command=self._run_draw_map).pack(side=tk.RIGHT, padx=4)

        self.sp_tree = ttk.Treeview(self.tab_spatial, show="headings", height=20)
        self.sp_tree.pack(fill=tk.BOTH, expand=True, pady=6)

    def _run_spatial_dist(self):
        try:
            x = float(self.sp_x.get().strip())
            y = float(self.sp_y.get().strip())
            r = float(self.sp_r.get().strip())
            rows = self.db.spatial_within_distance("orders", x, y, r)
            self._populate_tree(self.sp_tree, rows)
        except Exception as exc:
            messagebox.showerror("错误", str(exc))

    def _run_spatial_poly(self):
        zones = self.db.select_all("zones", where=lambda z: z["zone_id"] == 1)
        if zones:
            rows = self.db.spatial_in_polygon("orders", zones[0]["geom"])
            self._populate_tree(self.sp_tree, rows)

    def _run_draw_map(self):
        out_png = os.path.join(DATA_DIR, "logistics_map.png")
        if render_combined_map(self.db, out_png):
            messagebox.showinfo("地图已生成", f"已保存至：\n{out_png}")
            os.startfile(out_png)


if __name__ == "__main__":
    app = LogisticsApp()
    app.mainloop()

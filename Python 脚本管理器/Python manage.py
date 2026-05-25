"""
Python 脚本管理器 - 集中管理和运行 Python 脚本
功能：导入、管理、删除、运行、打包、重命名、批量分类修改
"""

import os
import sys
import json
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext, simpledialog
from datetime import datetime


# ======================== 配置管理 ========================
class ConfigManager:
    """管理脚本配置的持久化存储"""

    def __init__(self, config_path="config.json"):
        self.config_path = config_path
        self.data = {
            "scripts": [],
            "categories": ["默认", "工具", "数据处理", "爬虫", "自动化"]
        }
        self.load()

    def load(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        self._normalize_data()

    def _normalize_data(self):
        self.data.setdefault("scripts", [])
        self.data.setdefault("categories", ["默认"])
        for s in self.data["scripts"]:
            s.setdefault("favorite", False)
            s.setdefault("last_run", "")
            s.setdefault("run_count", 0)
            s.setdefault("fail_count", 0)
            s.setdefault("note", "")
            s.setdefault("last_status", "")

    def save(self):
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def add_script(self, script_info: dict):
        for s in self.data["scripts"]:
            if s["path"] == script_info["path"]:
                return False
        self.data["scripts"].append(script_info)
        self.save()
        return True

    def remove_script(self, path: str):
        self.data["scripts"] = [s for s in self.data["scripts"] if s["path"] != path]
        self.save()

    def get_scripts(self):
        return self.data["scripts"]

    def get_categories(self):
        return self.data.get("categories", ["默认"])

    def add_category(self, category: str):
        if category not in self.data["categories"]:
            self.data["categories"].append(category)
            self.save()

    def rename_category(self, old_category: str, new_category: str):
        if old_category == new_category:
            return True
        if old_category not in self.data["categories"]:
            return False
        if new_category not in self.data["categories"]:
            self.data["categories"].append(new_category)
        for s in self.data["scripts"]:
            if s.get("category", "默认") == old_category:
                s["category"] = new_category
        self.data["categories"] = [
            c for c in self.data["categories"] if c != old_category
        ]
        self.save()
        return True

    def remove_category(self, category: str, fallback: str = "默认"):
        if category not in self.data["categories"]:
            return False
        if fallback not in self.data["categories"]:
            self.data["categories"].append(fallback)
        for s in self.data["scripts"]:
            if s.get("category", "默认") == category:
                s["category"] = fallback
        self.data["categories"] = [
            c for c in self.data["categories"] if c != category
        ]
        self.save()
        return True

    def update_script(self, path: str, updates: dict):
        for s in self.data["scripts"]:
            if s["path"] == path:
                s.update(updates)
                self.save()
                return True
        return False

    def find_script(self, path: str):
        for s in self.data["scripts"]:
            if s["path"] == path:
                return s
        return None


# ======================== 主界面 ========================
class PyManager(tk.Tk):
    """Python 脚本管理器主窗口"""

    def __init__(self):
        super().__init__()

        self.title("🐍 Python 脚本管理器")
        self.geometry("1200x750")
        self.minsize(1000, 600)
        self.configure(bg="#f4f7f6")

        self.config_mgr = ConfigManager()
        self.running_processes = {}
        self.search_var = tk.StringVar()
        self.filter_category = tk.StringVar(value="全部")
        self.quick_filter = tk.StringVar(value="全部")
        self.selected_path = None
        self.sort_reverse = False

        self._setup_styles()
        self._build_ui()
        self._refresh_list()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # -------------------- 样式 --------------------
    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(".", font=("微软雅黑", 9), background="#f4f7f6")
        style.configure("TFrame", background="#f4f7f6")
        style.configure("TLabelframe", background="#f4f7f6", bordercolor="#d8e1df")
        style.configure("TLabelframe.Label", background="#f4f7f6",
                        foreground="#26413d", font=("微软雅黑", 9, "bold"))

        style.configure("Primary.TButton", foreground="white", background="#2563eb",
                         font=("微软雅黑", 10, "bold"), padding=(12, 6))
        style.map("Primary.TButton", background=[("active", "#1d4ed8")])

        style.configure("Danger.TButton", foreground="white", background="#dc2626",
                         font=("微软雅黑", 9, "bold"))
        style.map("Danger.TButton", background=[("active", "#b91c1c")])

        style.configure("Soft.TButton", font=("微软雅黑", 9), padding=(8, 4),
                        background="#eef4f2", foreground="#26413d")
        style.map("Soft.TButton", background=[("active", "#dde9e6")])
        style.configure("Sidebar.TRadiobutton", font=("微软雅黑", 9), padding=(6, 5))
        style.configure("Header.TLabel", font=("微软雅黑", 17, "bold"), foreground="#16332f")
        style.configure("Status.TLabel", font=("微软雅黑", 9), foreground="#5f7470")
        style.configure("Info.TLabel", font=("微软雅黑", 10), foreground="#1f2f2d")
        style.configure("Meta.TLabel", font=("微软雅黑", 9), foreground="#5f7470")

        style.configure("Custom.Treeview", font=("微软雅黑", 10), rowheight=34,
                        borderwidth=0, background="#fbfcfb", fieldbackground="#fbfcfb",
                        foreground="#1f2f2d")
        style.configure("Custom.Treeview.Heading", font=("微软雅黑", 10, "bold"),
                         background="#e9f0ee", foreground="#16332f")
        style.map("Custom.Treeview.Heading", background=[("active", "#dbe7e4")])

    # -------------------- 构建界面 --------------------
    def _build_ui(self):
        # ===== 顶部任务区 =====
        hero = tk.Frame(self, bg="#e9f4f1", padx=18, pady=14,
                        highlightthickness=1, highlightbackground="#cfe0dc")
        hero.pack(fill=tk.X, padx=14, pady=(12, 10))

        title_row = tk.Frame(hero, bg="#e9f4f1")
        title_row.pack(fill=tk.X)
        copy_box = tk.Frame(title_row, bg="#e9f4f1")
        copy_box.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(copy_box, text="Python 脚本管理器", bg="#e9f4f1", fg="#16332f",
                 font=("微软雅黑", 20, "bold")).pack(anchor=tk.W)
        tk.Label(copy_box, text="集中导入、筛选、运行和打包本地 Python 脚本",
                 bg="#e9f4f1", fg="#526d68", font=("微软雅黑", 10)).pack(anchor=tk.W, pady=(3, 0))

        self.stats_label = tk.Label(title_row, text="", bg="#d8ebe6", fg="#24423d",
                                    font=("微软雅黑", 9), padx=12, pady=6)
        self.stats_label.pack(side=tk.RIGHT, anchor=tk.NE)

        command_row = tk.Frame(hero, bg="#e9f4f1")
        command_row.pack(fill=tk.X, pady=(14, 0))

        self._hero_button(command_row, "运行选中", self._run_selected,
                          bg="#176b5d", fg="#f8fbfa").pack(side=tk.LEFT, padx=(0, 8))
        self._hero_button(command_row, "停止", self._stop_selected,
                          bg="#dfe9e6", fg="#26413d").pack(side=tk.LEFT, padx=(0, 8))
        self._hero_button(command_row, "导入文件", self._import_files,
                          bg="#eef7f4", fg="#176b5d").pack(side=tk.LEFT, padx=(0, 8))
        self._hero_button(command_row, "导入文件夹", self._import_folder,
                          bg="#eef7f4", fg="#176b5d").pack(side=tk.LEFT, padx=(0, 8))

        more_btn = ttk.Menubutton(command_row, text="更多", style="Soft.TButton")
        self.more_menu = tk.Menu(more_btn, tearoff=0)
        self.more_menu.add_command(label="导入文件", command=self._import_files)
        self.more_menu.add_command(label="导入文件夹", command=self._import_folder)
        self.more_menu.add_separator()
        self.more_menu.add_command(label="收藏/取消收藏", command=self._toggle_favorite_selected)
        self.more_menu.add_command(label="重命名", command=self._rename_selected)
        self.more_menu.add_command(label="修改分类", command=self._batch_change_category)
        self.more_menu.add_command(label="打包到文件夹", command=self._pack_selected)
        self.more_menu.add_command(label="重置运行记录", command=self._reset_run_stats_selected)
        self.more_menu.add_separator()
        self.more_menu.add_command(label="打开所在目录", command=self._open_file_location)
        self.more_menu.add_command(label="编辑文件", command=self._edit_file)
        self.more_menu.add_command(label="复制路径", command=self._copy_path)
        self.more_menu.add_separator()
        self.more_menu.add_command(label="从列表移除", command=self._delete_selected)
        more_btn["menu"] = self.more_menu
        more_btn.pack(side=tk.LEFT, padx=(0, 8), ipady=2)

        search_frame = tk.Frame(command_row, bg="#e9f4f1")
        search_frame.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(18, 0))
        tk.Label(search_frame, text="搜索", bg="#e9f4f1", fg="#526d68",
                 font=("微软雅黑", 9, "bold")).pack(side=tk.LEFT, padx=(0, 8))
        self.search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=34)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8), ipady=3)
        ttk.Button(search_frame, text="清空", command=self._clear_filters,
                   style="Soft.TButton").pack(side=tk.LEFT)
        self.search_var.trace_add("write", lambda *args: self._refresh_list())

        # ===== 主体区域 =====
        main_pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 8))

        # ------ 左侧：快捷筛选 ------
        sidebar = ttk.LabelFrame(main_pane, text=" 筛选 ", padding=8)
        main_pane.add(sidebar, weight=1)
        for text, value in [
            ("全部脚本", "全部"),
            ("★ 收藏", "收藏"),
            ("最近运行", "最近"),
            ("正在运行", "运行中"),
            ("异常/缺失", "异常"),
        ]:
            ttk.Radiobutton(
                sidebar, text=text, value=value, variable=self.quick_filter,
                command=self._refresh_list, style="Sidebar.TRadiobutton"
            ).pack(fill=tk.X, pady=1)

        ttk.Separator(sidebar).pack(fill=tk.X, pady=8)
        ttk.Label(sidebar, text="分类", style="Meta.TLabel").pack(anchor=tk.W)
        self.category_list = tk.Listbox(sidebar, height=12, activestyle="none",
                                        exportselection=False, relief=tk.FLAT,
                                        font=("微软雅黑", 9))
        self.category_list.pack(fill=tk.BOTH, expand=True, pady=(5, 0))
        self.category_list.bind("<<ListboxSelect>>", self._on_category_select)
        self.category_list.bind("<Button-3>", self._show_category_menu)
        self.category_list.bind("<Delete>", self._delete_category_shortcut)
        self.category_list.bind("<F2>", self._rename_category_shortcut)

        cat_actions = ttk.Frame(sidebar)
        cat_actions.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(cat_actions, text="新建分类", command=self._add_category_dialog,
                   style="Soft.TButton").pack(fill=tk.X, pady=2)
        ttk.Button(cat_actions, text="重命名分类", command=self._rename_category_dialog,
                   style="Soft.TButton").pack(fill=tk.X, pady=2)
        ttk.Button(cat_actions, text="删除分类", command=self._delete_category,
                   style="Soft.TButton").pack(fill=tk.X, pady=2)

        # ------ 中间：脚本列表 ------
        list_frame = ttk.LabelFrame(main_pane, text=" 脚本 ", padding=5)
        main_pane.add(list_frame, weight=5)

        columns = ("favorite", "name", "category", "last_run", "run_count",
                   "fail_count", "status", "path")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings",
                                  selectmode="extended", style="Custom.Treeview")

        col_config = {
            "favorite":  ("★",      42,  tk.CENTER),
            "name":      ("名称",   220, tk.W),
            "category":  ("分类",   90,  tk.CENTER),
            "last_run":  ("最近运行", 130, tk.CENTER),
            "run_count": ("次数",   58,  tk.CENTER),
            "fail_count": ("失败",  58,  tk.CENTER),
            "status":    ("状态",   90,  tk.CENTER),
            "path":      ("路径",   0,   tk.W),
        }
        for col, (heading, width, anchor) in col_config.items():
            self.tree.heading(col, text=heading, command=lambda c=col: self._sort_column(c))
            self.tree.column(col, width=width, anchor=anchor)
        self.tree.column("path", width=0, minwidth=0, stretch=False)

        vsb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)

        self.tree.bind("<Double-1>", lambda e: self._run_selected())
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Button-3>", self._show_context_menu)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        # ------ 右侧 ------
        right_frame = ttk.Frame(main_pane)
        main_pane.add(right_frame, weight=2)

        # 详情面板
        detail_frame = ttk.LabelFrame(right_frame, text=" 详情 ", padding=8)
        detail_frame.pack(fill=tk.X, pady=(0, 5))

        self.detail_labels = {}
        for i, (key, label) in enumerate([
            ("name", "名  称:"), ("path", "路  径:"),
            ("category", "分  类:"), ("last_run", "最近运行:"),
            ("run_count", "运行次数:"), ("fail_count", "失败次数:"),
        ]):
            ttk.Label(detail_frame, text=label, font=("微软雅黑", 9, "bold")).grid(
                row=i, column=0, sticky=tk.W, pady=2)
            lbl = ttk.Label(detail_frame, text="-", style="Info.TLabel", wraplength=350)
            lbl.grid(row=i, column=1, sticky=tk.W, padx=10, pady=2)
            self.detail_labels[key] = lbl
        detail_frame.columnconfigure(1, weight=1)

        detail_actions = ttk.Frame(detail_frame)
        detail_actions.grid(row=6, column=0, columnspan=2, sticky=tk.EW, pady=(10, 0))
        detail_menu_btn = ttk.Menubutton(detail_actions, text="操作", style="Soft.TButton")
        detail_menu = tk.Menu(detail_menu_btn, tearoff=0)
        detail_menu.add_command(label="收藏/取消收藏", command=self._toggle_favorite_selected)
        detail_menu.add_command(label="重命名", command=self._rename_selected)
        detail_menu.add_command(label="改分类", command=self._batch_change_category)
        detail_menu.add_command(label="打开目录", command=self._open_file_location)
        detail_menu.add_command(label="复制路径", command=self._copy_path)
        detail_menu_btn["menu"] = detail_menu
        detail_menu_btn.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 输出面板
        output_frame = ttk.LabelFrame(right_frame, text=" 运行输出 ", padding=5)
        output_frame.pack(fill=tk.BOTH, expand=True)

        self.output_text = scrolledtext.ScrolledText(
            output_frame, wrap=tk.WORD, font=("Consolas", 10),
            bg="#1e1e1e", fg="#d4d4d4", insertbackground="white",
            relief=tk.FLAT, padx=8, pady=8
        )
        self.output_text.pack(fill=tk.BOTH, expand=True)

        out_btn_frame = ttk.Frame(output_frame)
        out_btn_frame.pack(fill=tk.X, pady=(5, 0))
        ttk.Button(out_btn_frame, text="清空输出", command=self._clear_output,
                   width=10).pack(side=tk.RIGHT)

        self.output_text.tag_config("info", foreground="#d4d4d4")
        self.output_text.tag_config("success", foreground="#27ae60")
        self.output_text.tag_config("error", foreground="#e74c3c")
        self.output_text.tag_config("warning", foreground="#f39c12")
        self.output_text.tag_config("header", foreground="#3498db",
                                     font=("Consolas", 10, "bold"))

        # ===== 底部状态栏 =====
        status_frame = ttk.Frame(self, padding=(10, 3))
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X, side=tk.BOTTOM)

        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(status_frame, textvariable=self.status_var,
                  style="Status.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_frame,
                  text=f"Python {sys.version.split()[0]} | {sys.executable}",
                  style="Status.TLabel").pack(side=tk.RIGHT)

        # ===== 右键菜单 =====
        self.context_menu = tk.Menu(self, tearoff=0)
        self.context_menu.add_command(label="▶ 运行", command=self._run_selected)
        self.context_menu.add_command(label="⏹ 停止", command=self._stop_selected)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="★ 收藏/取消收藏", command=self._toggle_favorite_selected)
        self.context_menu.add_command(label="✏ 重命名", command=self._rename_selected)
        self.context_menu.add_command(label="🏷 修改分类", command=self._batch_change_category)
        self.context_menu.add_command(label="📦 打包到文件夹", command=self._pack_selected)
        self.context_menu.add_command(label="↺ 重置运行记录", command=self._reset_run_stats_selected)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="📂 打开所在目录", command=self._open_file_location)
        self.context_menu.add_command(label="📝 编辑文件", command=self._edit_file)
        self.context_menu.add_command(label="📋 复制路径", command=self._copy_path)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="🗑 删除", command=self._delete_selected)

        self.category_menu = tk.Menu(self, tearoff=0)
        self.category_menu.add_command(label="新建分类", command=self._add_category_dialog)
        self.category_menu.add_command(label="重命名分类", command=self._rename_category_dialog)
        self.category_menu.add_command(label="删除分类", command=self._delete_category)

        self._update_category_combo()
        self._bind_shortcuts()

    def _hero_button(self, parent, text, command, bg, fg):
        hover_bg = self._shift_color(bg, -10)
        btn = tk.Button(
            parent, text=text, command=command, bg=bg, fg=fg,
            activebackground=hover_bg, activeforeground=fg,
            font=("微软雅黑", 10, "bold"), padx=14, pady=7,
            bd=0, relief=tk.FLAT, cursor="hand2"
        )
        btn.bind("<Enter>", lambda _e: btn.config(bg=hover_bg))
        btn.bind("<Leave>", lambda _e: btn.config(bg=bg))
        return btn

    def _shift_color(self, color, amount):
        color = color.lstrip("#")
        channels = []
        for i in (0, 2, 4):
            value = max(0, min(255, int(color[i:i + 2], 16) + amount))
            channels.append(f"{value:02x}")
        return "#" + "".join(channels)

    # -------------------- 快捷交互 --------------------
    def _bind_shortcuts(self):
        self.bind("<Control-f>", self._focus_search)
        self.bind("<F5>", lambda e: self._refresh_list())
        self.bind("<Delete>", lambda e: self._delete_selected())
        self.tree.bind("<Return>", lambda e: self._run_selected())
        self.tree.bind("<F2>", self._rename_selected_shortcut)

    def _focus_search(self, event=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, tk.END)
        return "break"

    def _rename_selected_shortcut(self, event=None):
        self._rename_selected()
        return "break"

    def _delete_category_shortcut(self, event=None):
        self._delete_category()
        return "break"

    def _rename_category_shortcut(self, event=None):
        self._rename_category_dialog()
        return "break"

    def _item_values(self, item):
        return self.tree.item(item, "values")

    def _item_name(self, item):
        return self._item_values(item)[1]

    def _item_category(self, item):
        return self._item_values(item)[2]

    def _item_path(self, item):
        return self._item_values(item)[7]

    def _selected_script(self):
        selected = self.tree.selection()
        if not selected:
            return None
        return self.config_mgr.find_script(self._item_path(selected[0]))

    def _set_quick_filter(self, value):
        self.quick_filter.set(value)
        self._refresh_list()

    def _clear_filters(self):
        self.search_var.set("")
        self.quick_filter.set("全部")
        self.filter_category.set("全部")
        self._update_category_combo()
        self._refresh_list()
        self._set_status("已清空搜索和筛选")

    def _on_category_select(self, event=None):
        selected = self.category_list.curselection()
        if not selected:
            return
        self.filter_category.set(self.category_list.get(selected[0]))
        self._refresh_list()

    def _get_selected_category(self):
        selected = self.category_list.curselection()
        if not selected:
            return "全部"
        return self.category_list.get(selected[0])

    def _show_category_menu(self, event):
        index = self.category_list.nearest(event.y)
        if index >= 0:
            self.category_list.selection_clear(0, tk.END)
            self.category_list.selection_set(index)
            self.filter_category.set(self.category_list.get(index))
        self.category_menu.post(event.x_root, event.y_root)

    def _add_category_dialog(self):
        name = simpledialog.askstring("新建分类", "输入分类名称：", parent=self)
        if not name:
            return
        name = name.strip()
        if not name:
            return
        if name == "全部":
            messagebox.showwarning("提示", "“全部”是筛选项，不能作为分类名。")
            return
        self.config_mgr.add_category(name)
        self.filter_category.set(name)
        self._update_category_combo()
        self._refresh_list()
        self._set_status(f"已新建分类: {name}")

    def _rename_category_dialog(self):
        old_name = self._get_selected_category()
        if old_name == "全部":
            messagebox.showwarning("提示", "请先选择一个具体分类。")
            return
        new_name = simpledialog.askstring(
            "重命名分类", "输入新的分类名称：", initialvalue=old_name, parent=self
        )
        if not new_name:
            return
        new_name = new_name.strip()
        if not new_name or new_name == old_name:
            return
        if new_name == "全部":
            messagebox.showwarning("提示", "“全部”是筛选项，不能作为分类名。")
            return
        categories = self.config_mgr.get_categories()
        if new_name in categories:
            if not messagebox.askyesno(
                "合并分类",
                f"分类“{new_name}”已存在。\n是否把“{old_name}”合并进去？",
            ):
                return
        if self.config_mgr.rename_category(old_name, new_name):
            self.filter_category.set(new_name)
            self._update_category_combo()
            self._refresh_list()
            self._set_status(f"已重命名分类: {old_name} → {new_name}")

    def _delete_category(self):
        category = self._get_selected_category()
        if category == "全部":
            messagebox.showwarning("提示", "请先选择一个具体分类。")
            return
        if category == "默认":
            messagebox.showwarning("提示", "默认分类不能删除。")
            return
        count = sum(
            1 for s in self.config_mgr.get_scripts()
            if s.get("category", "默认") == category
        )
        if not messagebox.askyesno(
            "删除分类",
            f"确定删除分类“{category}”吗？\n该分类下 {count} 个脚本会移到“默认”。",
        ):
            return
        if self.config_mgr.remove_category(category, "默认"):
            self.filter_category.set("全部")
            self._update_category_combo()
            self._refresh_list()
            self._set_status(f"已删除分类: {category}")

    def _on_tree_click(self, event):
        if self.tree.identify_column(event.x) == "#1":
            item = self.tree.identify_row(event.y)
            if item:
                self.tree.selection_set(item)
                self._toggle_favorite_selected()
                return "break"
        return None

    def _toggle_favorite_selected(self):
        selected = self.tree.selection()
        if not selected:
            return
        for item in selected:
            path = self._item_path(item)
            script = self.config_mgr.find_script(path)
            if script:
                script["favorite"] = not bool(script.get("favorite"))
        self.config_mgr.save()
        self._refresh_list()
        self._on_select(None)

    def _record_run_result(self, path: str, success: bool):
        script = self.config_mgr.find_script(path)
        if not script:
            return
        script["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        script["run_count"] = int(script.get("run_count", 0)) + 1
        script["last_status"] = "完成" if success else "异常"
        if not success:
            script["fail_count"] = int(script.get("fail_count", 0)) + 1
        self.config_mgr.save()
        self._refresh_list()

    def _reset_run_stats_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要重置记录的脚本！")
            return
        for item in selected:
            script = self.config_mgr.find_script(self._item_path(item))
            if script:
                script["last_run"] = ""
                script["run_count"] = 0
                script["fail_count"] = 0
                script["last_status"] = ""
        self.config_mgr.save()
        self._refresh_list()
        self._set_status(f"已重置 {len(selected)} 个脚本的运行记录")

    # -------------------- 导入 --------------------
    def _import_files(self):
        files = filedialog.askopenfilenames(
            title="选择 Python 文件",
            filetypes=[("Python 文件", "*.py"), ("所有文件", "*.*")]
        )
        if not files:
            return
        added = 0
        for filepath in files:
            if self._add_script(filepath):
                added += 1
        self._refresh_list()
        self._set_status(f"成功导入 {added} 个文件，跳过 {len(files) - added} 个重复文件")
        self._log(f"导入完成: 新增 {added} 个脚本\n", "success")

    def _import_folder(self):
        folder = filedialog.askdirectory(title="选择文件夹")
        if not folder:
            return
        added, total = 0, 0
        for root, dirs, files in os.walk(folder):
            for f in files:
                if f.endswith(".py"):
                    total += 1
                    if self._add_script(os.path.join(root, f)):
                        added += 1
        self._refresh_list()
        self._set_status(f"扫描 {total} 个文件，导入 {added} 个，跳过 {total - added} 个")
        self._log(f"文件夹导入完成: 扫描 {total}, 新增 {added}\n", "success")

    def _add_script(self, filepath: str, category: str = "默认") -> bool:
        filepath = os.path.abspath(filepath)
        try:
            size = os.path.getsize(filepath)
        except OSError:
            size = 0
        script_info = {
            "name": os.path.basename(filepath),
            "path": filepath,
            "size": size,
            "category": category,
            "added": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "favorite": False,
            "last_run": "",
            "run_count": 0,
            "fail_count": 0,
            "note": "",
            "last_status": "",
        }
        return self.config_mgr.add_script(script_info)

    # -------------------- 删除 --------------------
    def _delete_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要删除的脚本！")
            return
        count = len(selected)
        if not messagebox.askyesno("确认删除",
                                    f"确定要从管理器中移除 {count} 个脚本吗？\n（不会删除源文件）"):
            return
        for item in selected:
            path = self._item_path(item)
            if path in self.running_processes:
                self._stop_process(path)
            self.config_mgr.remove_script(path)
        self._refresh_list()
        self._clear_detail()
        self._set_status(f"已移除 {count} 个脚本")

    # -------------------- 运行 / 停止 --------------------
    def _run_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要运行的脚本！")
            return
        for item in selected:
            name, path = self._item_name(item), self._item_path(item)
            if not os.path.exists(path):
                self._log(f"❌ 文件不存在: {path}\n", "error")
                continue
            if path in self.running_processes:
                self._log(f"⚠ 脚本已在运行中: {name}\n", "warning")
                continue
            self._run_script(name, path)

    def _run_script(self, name: str, path: str):
        def _execute():
            self._log(f"\n{'=' * 50}\n", "header")
            self._log(f"▶ 开始运行: {name}\n", "header")
            self._log(f"  路径: {path}\n", "info")
            self._log(f"  时间: {datetime.now().strftime('%H:%M:%S')}\n", "info")
            self._log(f"{'=' * 50}\n\n", "header")
            self._update_script_status(path, "🟢 运行中")
            try:
                process = subprocess.Popen(
                    [sys.executable, path],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1,
                    cwd=os.path.dirname(path),
                    encoding="utf-8", errors="replace"
                )
                self.running_processes[path] = process
                for line in iter(process.stdout.readline, ""):
                    if process.poll() is not None and not line:
                        break
                    self._log(line, "info")
                process.wait()
                rc = process.returncode
                self.running_processes.pop(path, None)
                if rc == 0:
                    self._log(f"\n✅ 运行完成: {name} (返回码: {rc})\n", "success")
                    self._update_script_status(path, "✅ 完成")
                    self.after(0, lambda p=path: self._record_run_result(p, True))
                else:
                    self._log(f"\n❌ 运行异常: {name} (返回码: {rc})\n", "error")
                    self._update_script_status(path, "❌ 异常")
                    self.after(0, lambda p=path: self._record_run_result(p, False))
            except Exception as e:
                self.running_processes.pop(path, None)
                self._log(f"\n❌ 运行出错: {e}\n", "error")
                self._update_script_status(path, "❌ 出错")
                self.after(0, lambda p=path: self._record_run_result(p, False))

        threading.Thread(target=_execute, daemon=True).start()

    def _stop_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要停止的脚本！")
            return
        for item in selected:
            path = self._item_path(item)
            name = self._item_name(item)
            if path in self.running_processes:
                self._stop_process(path)
                self._log(f"⏹ 已停止: {name}\n", "warning")

    def _stop_process(self, path: str):
        proc = self.running_processes.pop(path, None)
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            except Exception:
                pass
        self._update_script_status(path, "⏹ 已停止")

    # ==================== 新功能：打包 ====================
    def _pack_selected(self):
        """将选中的脚本复制/打包到用户指定的文件夹"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要打包的脚本！")
            return

        # 收集所有选中文件的路径
        file_paths = []
        for item in selected:
            fp = self._item_path(item)
            if os.path.exists(fp):
                file_paths.append((self._item_name(item), fp))
            else:
                self._log(f"⚠ 跳过不存在的文件: {fp}\n", "warning")

        if not file_paths:
            messagebox.showwarning("提示", "没有可打包的有效文件！")
            return

        # 弹出打包选项对话框
        dialog = tk.Toplevel(self)
        dialog.title("📦 打包设置")
        dialog.geometry("500x650")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        ttk.Label(dialog, text=f"已选择 {len(file_paths)} 个脚本文件",
                  font=("微软雅黑", 11, "bold")).pack(pady=(15, 10))

        # 目标文件夹选择
        folder_frame = ttk.LabelFrame(dialog, text="目标文件夹", padding=10)
        folder_frame.pack(fill=tk.X, padx=20, pady=5)

        target_var = tk.StringVar()
        entry = ttk.Entry(folder_frame, textvariable=target_var, width=45)
        entry.pack(side=tk.LEFT, padx=(0, 5))

        def _browse_folder():
            d = filedialog.askdirectory(title="选择目标文件夹", parent=dialog)
            if d:
                target_var.set(d)

        ttk.Button(folder_frame, text="浏览...", command=_browse_folder).pack(side=tk.LEFT)

        # 打包选项
        option_frame = ttk.LabelFrame(dialog, text="打包选项", padding=10)
        option_frame.pack(fill=tk.X, padx=20, pady=5)

        overwrite_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(option_frame, text="同名文件覆盖（否则自动重命名）",
                         variable=overwrite_var).pack(anchor=tk.W)

        create_zip_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(option_frame, text="同时生成 .zip 压缩包",
                         variable=create_zip_var).pack(anchor=tk.W, pady=(5, 0))

        # 文件列表预览
        preview_frame = ttk.LabelFrame(dialog, text="文件预览", padding=5)
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=5)

        preview_list = tk.Listbox(preview_frame, font=("Consolas", 9), height=5)
        preview_sb = ttk.Scrollbar(preview_frame, orient=tk.VERTICAL,
                                    command=preview_list.yview)
        preview_list.configure(yscrollcommand=preview_sb.set)
        preview_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        preview_sb.pack(side=tk.RIGHT, fill=tk.Y)

        for name, fp in file_paths:
            preview_list.insert(tk.END, f"{name}  ←  {fp}")

        # 按钮
        def _do_pack():
            target = target_var.get().strip()
            if not target:
                messagebox.showwarning("提示", "请选择目标文件夹！", parent=dialog)
                return

            # 创建目标目录
            os.makedirs(target, exist_ok=True)

            success, fail = 0, 0
            for name, fp in file_paths:
                dest = os.path.join(target, name)
                # 同名处理
                if os.path.exists(dest) and not overwrite_var.get():
                    base, ext = os.path.splitext(name)
                    counter = 1
                    while os.path.exists(dest):
                        dest = os.path.join(target, f"{base}_{counter}{ext}")
                        counter += 1
                try:
                    shutil.copy2(fp, dest)
                    success += 1
                except Exception as e:
                    self._log(f"❌ 复制失败 {name}: {e}\n", "error")
                    fail += 1

            # 可选：生成 zip
            if create_zip_var.get() and success > 0:
                try:
                    zip_path = shutil.make_archive(
                        os.path.join(os.path.dirname(target),
                                     os.path.basename(target)),
                        'zip', target
                    )
                    self._log(f"📦 ZIP 压缩包已生成: {zip_path}\n", "success")
                except Exception as e:
                    self._log(f"❌ ZIP 创建失败: {e}\n", "error")

            dialog.destroy()
            self._log(f"\n📦 打包完成: 成功 {success} 个, 失败 {fail} 个\n", "success")
            self._log(f"   目标文件夹: {target}\n", "info")
            self._set_status(f"打包完成: {success} 个文件已复制到 {target}")

            # 询问是否打开目标文件夹
            if success > 0 and messagebox.askyesno("打包完成",
                                                     f"成功打包 {success} 个文件到:\n{target}\n\n是否打开该文件夹？"):
                self._open_directory(target)

        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="开始打包", command=_do_pack,
                   style="Primary.TButton", width=12).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy,
                   width=12).pack(side=tk.LEFT, padx=5)

    # ==================== 新功能：重命名 ====================
    def _rename_selected(self):
        """重命名选中的脚本（同时修改源文件名）"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要重命名的脚本！")
            return

        if len(selected) > 1:
            messagebox.showinfo("提示", "重命名一次只能选择一个脚本！")
            return

        item = selected[0]
        old_name = self._item_name(item)
        old_path = self._item_path(item)

        if not os.path.exists(old_path):
            messagebox.showerror("错误", f"源文件不存在:\n{old_path}")
            return

        if old_path in self.running_processes:
            messagebox.showwarning("提示", "该脚本正在运行中，请先停止再重命名！")
            return

        # 弹出重命名对话框
        dialog = tk.Toplevel(self)
        dialog.title("✏ 重命名脚本")
        dialog.geometry("500x280")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        ttk.Label(dialog, text="重命名脚本文件",
                  font=("微软雅黑", 12, "bold")).pack(pady=(15, 5))
        ttk.Label(dialog, text="（将同时修改磁盘上的源文件名称）",
                  foreground="#e74c3c", font=("微软雅黑", 9)).pack(pady=(0, 10))

        info_frame = ttk.Frame(dialog, padding=10)
        info_frame.pack(fill=tk.X, padx=20)

        ttk.Label(info_frame, text="当前名称:", font=("微软雅黑", 9, "bold")).grid(
            row=0, column=0, sticky=tk.W, pady=3)
        ttk.Label(info_frame, text=old_name, foreground="#7f8c8d").grid(
            row=0, column=1, sticky=tk.W, padx=10, pady=3)

        ttk.Label(info_frame, text="所在目录:", font=("微软雅黑", 9, "bold")).grid(
            row=1, column=0, sticky=tk.W, pady=3)
        ttk.Label(info_frame, text=os.path.dirname(old_path),
                  foreground="#7f8c8d", wraplength=350).grid(
            row=1, column=1, sticky=tk.W, padx=10, pady=3)

        ttk.Label(info_frame, text="新名称:", font=("微软雅黑", 10, "bold")).grid(
            row=2, column=0, sticky=tk.W, pady=(15, 3))

        new_name_var = tk.StringVar(value=old_name)
        name_entry = ttk.Entry(info_frame, textvariable=new_name_var, width=40,
                                font=("Consolas", 11))
        name_entry.grid(row=2, column=1, sticky=tk.W, padx=10, pady=(15, 3))
        name_entry.select_range(0, len(old_name) - 3 if old_name.endswith(".py") else len(old_name))
        name_entry.focus_set()

        # 预览标签
        preview_var = tk.StringVar(value="")

        def _update_preview(*args):
            nn = new_name_var.get().strip()
            if nn and nn != old_name:
                new_full = os.path.join(os.path.dirname(old_path), nn)
                preview_var.set(f"新路径: {new_full}")
            else:
                preview_var.set("")

        new_name_var.trace_add("write", _update_preview)

        ttk.Label(info_frame, textvariable=preview_var, foreground="#3498db",
                  wraplength=400).grid(row=3, column=0, columnspan=2,
                                        sticky=tk.W, pady=(5, 0))

        def _do_rename():
            new_name = new_name_var.get().strip()
            if not new_name:
                messagebox.showwarning("提示", "文件名不能为空！", parent=dialog)
                return
            if new_name == old_name:
                dialog.destroy()
                return

            # 确保 .py 后缀
            if not new_name.endswith(".py"):
                if messagebox.askyesno("提示",
                                        f"文件名 '{new_name}' 不以 .py 结尾。\n是否自动添加 .py 后缀？",
                                        parent=dialog):
                    new_name += ".py"

            # 非法字符检查
            invalid_chars = '<>:"/\\|?*'
            for ch in invalid_chars:
                if ch in new_name:
                    messagebox.showerror("错误",
                                          f"文件名包含非法字符: {ch}", parent=dialog)
                    return

            new_path = os.path.join(os.path.dirname(old_path), new_name)

            if os.path.exists(new_path) and new_path != old_path:
                if not messagebox.askyesno("文件已存在",
                                            f"目标文件已存在:\n{new_path}\n\n是否覆盖？",
                                            parent=dialog):
                    return

            try:
                os.rename(old_path, new_path)

                # 更新配置
                new_size = os.path.getsize(new_path)
                self.config_mgr.update_script(old_path, {
                    "name": new_name,
                    "path": new_path,
                    "size": new_size
                })

                dialog.destroy()
                self._refresh_list()
                self._log(f"✏ 重命名成功: {old_name} → {new_name}\n", "success")
                self._log(f"  新路径: {new_path}\n", "info")
                self._set_status(f"重命名成功: {old_name} → {new_name}")

            except OSError as e:
                messagebox.showerror("重命名失败", f"无法重命名文件:\n{e}", parent=dialog)
                self._log(f"❌ 重命名失败: {e}\n", "error")

        # 回车确认
        name_entry.bind("<Return>", lambda e: _do_rename())

        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=15)
        ttk.Button(btn_frame, text="确认重命名", command=_do_rename,
                   style="Primary.TButton", width=12).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy,
                   width=12).pack(side=tk.LEFT, padx=5)

    # ==================== 新功能：批量修改分类 ====================
    def _batch_change_category(self):
        """批量修改选中脚本的分类"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要修改分类的脚本！")
            return

        # 收集选中信息
        selected_info = []
        for item in selected:
            selected_info.append({
                "name": self._item_name(item),
                "category": self._item_category(item),
                "path": self._item_path(item)
            })

        dialog = tk.Toplevel(self)
        dialog.title("🏷 批量修改分类")
        dialog.geometry("520x420")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        ttk.Label(dialog, text=f"批量修改 {len(selected_info)} 个脚本的分类",
                  font=("微软雅黑", 12, "bold")).pack(pady=(15, 5))

        # 显示选中的脚本列表
        list_frame = ttk.LabelFrame(dialog, text="选中的脚本", padding=5)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=5)

        cols = ("name", "current_cat")
        preview_tree = ttk.Treeview(list_frame, columns=cols, show="headings", height=6)
        preview_tree.heading("name", text="脚本名称")
        preview_tree.heading("current_cat", text="当前分类")
        preview_tree.column("name", width=250)
        preview_tree.column("current_cat", width=100, anchor=tk.CENTER)

        psb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=preview_tree.yview)
        preview_tree.configure(yscrollcommand=psb.set)
        preview_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        psb.pack(side=tk.RIGHT, fill=tk.Y)

        for info in selected_info:
            preview_tree.insert("", tk.END, values=(info["name"], info["category"]))

        # 分类选择区
        cat_frame = ttk.LabelFrame(dialog, text="新分类", padding=10)
        cat_frame.pack(fill=tk.X, padx=20, pady=5)

        ttk.Label(cat_frame, text="选择已有分类:").grid(row=0, column=0, sticky=tk.W, pady=3)
        category_var = tk.StringVar()
        cat_combo = ttk.Combobox(cat_frame, textvariable=category_var,
                                  values=self.config_mgr.get_categories(), width=20)
        cat_combo.grid(row=0, column=1, sticky=tk.W, padx=10, pady=3)

        ttk.Label(cat_frame, text="或输入新分类:").grid(row=1, column=0, sticky=tk.W, pady=3)
        new_cat_var = tk.StringVar()
        new_cat_entry = ttk.Entry(cat_frame, textvariable=new_cat_var, width=22)
        new_cat_entry.grid(row=1, column=1, sticky=tk.W, padx=10, pady=3)

        ttk.Label(cat_frame, text="（输入新分类优先于下拉选择）",
                  foreground="#7f8c8d", font=("微软雅黑", 8)).grid(
            row=2, column=0, columnspan=2, sticky=tk.W, pady=(0, 3))

        def _apply():
            # 优先使用手动输入
            new_cat = new_cat_var.get().strip()
            if not new_cat:
                new_cat = category_var.get().strip()
            if not new_cat:
                messagebox.showwarning("提示", "请选择或输入一个分类！", parent=dialog)
                return

            # 添加到分类列表
            self.config_mgr.add_category(new_cat)

            # 批量更新
            updated = 0
            for info in selected_info:
                if self.config_mgr.update_script(info["path"], {"category": new_cat}):
                    updated += 1

            self._update_category_combo()
            self._refresh_list()
            dialog.destroy()

            self._log(f"🏷 批量分类修改完成: {updated} 个脚本 → [{new_cat}]\n", "success")
            self._set_status(f"已将 {updated} 个脚本的分类修改为 [{new_cat}]")

        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="确认修改", command=_apply,
                   style="Primary.TButton", width=12).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy,
                   width=12).pack(side=tk.LEFT, padx=5)

    # -------------------- 列表刷新 --------------------
    def _refresh_list(self):
        selected_paths = set()
        for item in self.tree.selection():
            try:
                selected_paths.add(self._item_path(item))
            except (IndexError, tk.TclError):
                pass
        if self.selected_path:
            selected_paths.add(self.selected_path)

        self.tree.delete(*self.tree.get_children())
        scripts = self.config_mgr.get_scripts()
        search = self.search_var.get().strip().lower()
        category = self.filter_category.get()
        quick = self.quick_filter.get()

        displayed = 0
        inserted_by_path = {}
        for s in scripts:
            exists = os.path.exists(s["path"])
            status = "⚠ 缺失" if not exists else ""
            if s["path"] in self.running_processes:
                status = "🟢 运行中"

            if quick == "收藏" and not s.get("favorite"):
                continue
            if quick == "最近" and not s.get("last_run"):
                continue
            if quick == "运行中" and s["path"] not in self.running_processes:
                continue
            if quick == "异常" and exists and s.get("last_status") != "异常":
                continue
            if category != "全部" and s.get("category", "默认") != category:
                continue
            if search:
                haystack = " ".join([
                    s.get("name", ""), s.get("path", ""), s.get("category", ""),
                    s.get("note", ""), status
                ]).lower()
                if search not in haystack:
                    continue

            size = s.get("size", 0)
            if size < 1024:
                size_str = f"{size} B"
            elif size < 1024 * 1024:
                size_str = f"{size / 1024:.1f} KB"
            else:
                size_str = f"{size / (1024 * 1024):.1f} MB"

            if not status:
                status = s.get("last_status", "")

            tags = []
            if s["path"] in self.running_processes:
                tags.append("running")
            elif not exists:
                tags.append("missing")
            elif s.get("last_status") == "异常":
                tags.append("failed")
            elif s.get("favorite"):
                tags.append("favorite")
            else:
                tags.append("normal")

            item_id = self.tree.insert("", tk.END, values=(
                "★" if s.get("favorite") else "",
                s.get("name", os.path.basename(s["path"])),
                s.get("category", "默认"),
                s.get("last_run", ""),
                s.get("run_count", 0),
                s.get("fail_count", 0),
                status,
                s["path"],
            ), tags=tuple(tags))
            inserted_by_path[s["path"]] = item_id
            displayed += 1

        total = len(scripts)
        running = len(self.running_processes)
        self.stats_label.config(text=self._stats_summary(total, displayed, running))
        self.tree.tag_configure("normal", background="white")
        self.tree.tag_configure("favorite", background="#fff7ed")
        self.tree.tag_configure("running", background="#ecfdf5")
        self.tree.tag_configure("failed", background="#fef2f2")
        self.tree.tag_configure("missing", background="#f3f4f6", foreground="#6b7280")

        keep = [inserted_by_path[p] for p in selected_paths if p in inserted_by_path]
        if keep:
            self.tree.selection_set(keep[:1])
            self.tree.see(keep[0])
            self._on_select(None)

    def _on_select(self, event):
        selected = self.tree.selection()
        if not selected:
            return
        script = self.config_mgr.find_script(self._item_path(selected[0]))
        if not script:
            return
        self.selected_path = script["path"]
        self.detail_labels["name"].config(text=script.get("name", "-"))
        self.detail_labels["path"].config(text=script.get("path", "-"))
        self.detail_labels["category"].config(text=script.get("category", "-"))
        self.detail_labels["last_run"].config(text=script.get("last_run") or "未运行")
        self.detail_labels["run_count"].config(text=str(script.get("run_count", 0)))
        self.detail_labels["fail_count"].config(text=str(script.get("fail_count", 0)))

    def _clear_detail(self):
        for lbl in self.detail_labels.values():
            lbl.config(text="-")
        self.selected_path = None

    def _update_script_status(self, path: str, status: str):
        def _update():
            for item in self.tree.get_children():
                if self._item_path(item) == path:
                    values = list(self.tree.item(item, "values"))
                    values[6] = status
                    self.tree.item(item, values=values)
                    break
            running = len(self.running_processes)
            total = len(self.config_mgr.get_scripts())
            displayed = len(self.tree.get_children())
            self.stats_label.config(text=self._stats_summary(total, displayed, running))
        self.after(0, _update)

    def _stats_summary(self, total, displayed, running):
        scripts = self.config_mgr.get_scripts()
        favorites = sum(1 for s in scripts if s.get("favorite"))
        issues = sum(
            1 for s in scripts
            if s.get("last_status") == "异常" or not os.path.exists(s.get("path", ""))
        )
        return f"共 {total} 个脚本 · 显示 {displayed} · 收藏 {favorites} · 运行中 {running} · 异常 {issues}"

    def _update_category_combo(self):
        categories = ["全部"] + self.config_mgr.get_categories()
        self.category_list.delete(0, tk.END)
        for category in categories:
            self.category_list.insert(tk.END, category)
        try:
            index = categories.index(self.filter_category.get())
        except ValueError:
            index = 0
            self.filter_category.set("全部")
        self.category_list.selection_set(index)

    # -------------------- 日志 / 状态 --------------------
    def _log(self, message: str, tag: str = "info"):
        def _append():
            self.output_text.insert(tk.END, message, tag)
            self.output_text.see(tk.END)
        self.after(0, _append)

    def _clear_output(self):
        self.output_text.delete("1.0", tk.END)

    def _set_status(self, text: str):
        self.status_var.set(text)

    # -------------------- 排序 --------------------
    def _sort_column(self, col):
        def _key(item):
            value = self.tree.set(item, col)
            if col in ("run_count", "fail_count"):
                try:
                    return int(value)
                except ValueError:
                    return 0
            return value

        items = [(_key(item), item) for item in self.tree.get_children()]
        items.sort(reverse=self.sort_reverse)
        self.sort_reverse = not self.sort_reverse
        for i, (_, item) in enumerate(items):
            self.tree.move(item, "", i)

    # -------------------- 右键菜单 --------------------
    def _show_context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            if item not in self.tree.selection():
                self.tree.selection_set(item)
            self.context_menu.post(event.x_root, event.y_root)

    def _open_file_location(self):
        selected = self.tree.selection()
        if not selected:
            return
        path = self._item_path(selected[0])
        folder = os.path.dirname(path)
        if os.path.exists(folder):
            self._open_directory(folder)
        else:
            messagebox.showerror("错误", f"目录不存在: {folder}")

    def _open_directory(self, folder: str):
        """跨平台打开文件夹"""
        if sys.platform == "win32":
            os.startfile(folder)
        elif sys.platform == "darwin":
            subprocess.run(["open", folder])
        else:
            subprocess.run(["xdg-open", folder])

    def _edit_file(self):
        selected = self.tree.selection()
        if not selected:
            return
        path = self._item_path(selected[0])
        if not os.path.exists(path):
            messagebox.showerror("错误", f"文件不存在: {path}")
            return
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.run(["open", path])
        else:
            subprocess.run(["xdg-open", path])

    def _copy_path(self):
        selected = self.tree.selection()
        if not selected:
            return
        path = self._item_path(selected[0])
        self.clipboard_clear()
        self.clipboard_append(path)
        self._set_status(f"已复制路径: {path}")

    # -------------------- 关闭 --------------------
    def _on_close(self):
        if self.running_processes:
            if messagebox.askyesno("确认退出",
                                    f"还有 {len(self.running_processes)} 个脚本正在运行，确定退出？"):
                for path in list(self.running_processes.keys()):
                    self._stop_process(path)
            else:
                return
        self.destroy()


# ======================== 启动 ========================
if __name__ == "__main__":
    app = PyManager()
    app.mainloop()

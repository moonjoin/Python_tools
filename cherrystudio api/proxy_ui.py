import csv
import json
import re
import secrets
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

import requests


APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "proxy_config.json"
SERVER_PATH = APP_DIR / "proxy_server.py"


class ProxyManagerUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Cherry Studio API 代理管理")
        self.root.geometry("1100x760")

        self.process = None
        self.config = {}
        self.status_var = tk.StringVar(value="未启动")
        self.month_cost_var = tk.StringVar(value="0")
        self.month_detail_var = tk.StringVar(value="本月 0 次请求")
        self.base_url_var = tk.StringVar()
        self.proxy_key_var = tk.StringVar()
        self.auto_refresh_var = tk.BooleanVar(value=True)

        self.upstream_url_var = tk.StringVar()
        self.upstream_key_var = tk.StringVar()
        self.listen_host_var = tk.StringVar()
        self.listen_port_var = tk.StringVar()
        self.currency_var = tk.StringVar()
        self.default_input_price_var = tk.StringVar()
        self.default_output_price_var = tk.StringVar()
        self.exchange_rate_var = tk.StringVar(value="6.8")
        self.model_public_var = tk.StringVar()
        self.model_upstream_var = tk.StringVar()
        self.model_currency_var = tk.StringVar(value="USD")
        self.model_input_price_var = tk.StringVar(value="0")
        self.model_output_price_var = tk.StringVar(value="0")
        self.api_key_var = tk.StringVar()
        self.api_name_var = tk.StringVar()
        self.api_enabled_var = tk.BooleanVar(value=True)
        self.api_admin_var = tk.BooleanVar(value=False)
        self.sort_state = {}
        self.tree_column_types = {}
        self.edit_widget = None
        self.user_interacting_until = 0
        self.latest_logs_by_id = {}
        self.header_bg = "#f7f3ee"
        self.header_widgets = []
        self.status_tone_widgets = []

        self.create_widgets()
        self.load_config_to_ui()
        self.refresh_status()
        self.schedule_refresh()
        self.root.after(500, self.start_server_on_launch)

    def header_label(self, parent, **kwargs):
        kwargs.setdefault("bg", self.header_bg)
        kwargs.setdefault("font", ("Segoe UI", 10))
        widget = tk.Label(parent, **kwargs)
        self.header_widgets.append(widget)
        return widget

    def set_header_bg(self, color):
        if not self.status_tone_widgets:
            return
        is_ok = color == "#eaf7ee"
        tone_bg = "#e6f4ea" if is_ok else "#fae4df"
        tone_fg = "#137333" if is_ok else "#b3261e"
        for widget in self.status_tone_widgets:
            widget.configure(bg=tone_bg)
            if isinstance(widget, tk.Label):
                widget.configure(fg=tone_fg)

    def header_panel(self, parent, **kwargs):
        kwargs.setdefault("bg", self.header_bg)
        panel = tk.Frame(parent, **kwargs)
        self.header_widgets.append(panel)
        return panel

    def header_action(self, parent, text, command, primary=False):
        bg = "#234f68" if primary else "#ebe3dc"
        fg = "#f9f5ef" if primary else "#27333a"
        active_bg = "#1b3f53" if primary else "#ded3c9"
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            bd=0,
            padx=14,
            pady=7,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
        )
        return button

    def readonly_connection(self, parent, textvariable, width=None):
        entry = ttk.Entry(parent, textvariable=textvariable, state="readonly", width=width)
        return entry

    def create_widgets(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        self.root.configure(bg="#f3eee8")

        self.header_frame = tk.Frame(self.root, bg=self.header_bg, padx=18, pady=16)
        self.header_frame.grid(row=0, column=0, sticky=(tk.W, tk.E))
        self.header_frame.columnconfigure(0, weight=2)
        self.header_frame.columnconfigure(1, weight=1)
        self.header_frame.columnconfigure(2, weight=0)

        identity = self.header_panel(self.header_frame)
        identity.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=(0, 20))
        identity.columnconfigure(0, weight=1)
        self.header_label(
            identity,
            text="Cherry Studio API 代理",
            font=("Segoe UI", 18, "bold"),
            fg="#20272c",
        ).grid(row=0, column=0, sticky=tk.W)
        self.header_label(
            identity,
            text="本机 OpenAI 兼容入口，复制地址和 Key 后直接填到外部工具。",
            font=("Segoe UI", 9),
            fg="#68615b",
        ).grid(row=1, column=0, sticky=tk.W, pady=(2, 12))

        connection = self.header_panel(identity)
        connection.grid(row=2, column=0, sticky=(tk.W, tk.E))
        connection.columnconfigure(1, weight=1)
        self.header_label(connection, text="Base URL", font=("Segoe UI", 9, "bold"), fg="#4c565c").grid(row=0, column=0, sticky=tk.W)
        self.readonly_connection(connection, self.base_url_var).grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(8, 6))
        self.header_action(
            connection,
            "复制",
            lambda: self.copy_to_clipboard(self.base_url_var.get(), "Base URL 已复制"),
        ).grid(row=0, column=2, padx=(0, 12))
        self.header_label(connection, text="Key", font=("Segoe UI", 9, "bold"), fg="#4c565c").grid(row=0, column=3, sticky=tk.W)
        self.readonly_connection(connection, self.proxy_key_var, width=26).grid(row=0, column=4, sticky=tk.W, padx=(8, 6))
        self.header_action(
            connection,
            "复制",
            lambda: self.copy_to_clipboard(self.proxy_key_var.get(), "Key 已复制"),
        ).grid(row=0, column=5)

        usage_box = self.header_panel(self.header_frame)
        usage_box.grid(row=0, column=1, sticky=(tk.N, tk.E, tk.W), padx=(0, 20))
        self.header_label(usage_box, text="本月费用", font=("Segoe UI", 9, "bold"), fg="#5d534a").grid(row=0, column=0, sticky=tk.W)
        self.header_label(
            usage_box,
            textvariable=self.month_cost_var,
            font=("Segoe UI", 24, "bold"),
            fg="#20272c",
        ).grid(row=1, column=0, sticky=tk.W, pady=(2, 0))
        self.header_label(usage_box, textvariable=self.month_detail_var, font=("Segoe UI", 9), fg="#6f6861").grid(row=2, column=0, sticky=tk.W)

        controls = self.header_panel(self.header_frame)
        controls.grid(row=0, column=2, sticky=(tk.N, tk.E))
        status_chip = tk.Frame(controls, bg="#fae4df", padx=10, pady=6)
        status_chip.grid(row=0, column=0, columnspan=3, sticky=(tk.E, tk.W), pady=(0, 10))
        self.status_tone_widgets.append(status_chip)
        status_title = tk.Label(status_chip, text="服务状态", bg="#fae4df", fg="#b3261e", font=("Segoe UI", 9, "bold"))
        status_title.grid(row=0, column=0, sticky=tk.W)
        self.status_tone_widgets.append(status_title)
        self.status_label = tk.Label(status_chip, textvariable=self.status_var, bg="#fae4df", fg="#b3261e", font=("Segoe UI", 12, "bold"))
        self.status_label.grid(row=1, column=0, sticky=tk.W)
        self.status_tone_widgets.append(self.status_label)
        self.header_action(controls, "启动", self.start_server, primary=True).grid(row=1, column=0, padx=(0, 6))
        self.header_action(controls, "停止", self.stop_server).grid(row=1, column=1, padx=(0, 6))
        self.header_action(controls, "刷新", self.refresh_all).grid(row=1, column=2)
        ttk.Checkbutton(controls, text="自动刷新", variable=self.auto_refresh_var).grid(row=2, column=0, columnspan=3, sticky=tk.E, pady=(10, 0))

        notebook = ttk.Notebook(self.root)
        notebook.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=10, pady=(10, 10))

        summary_tab = ttk.Frame(notebook, padding=10)
        apis_tab = ttk.Frame(notebook, padding=10)
        models_tab = ttk.Frame(notebook, padding=10)
        mcps_tab = ttk.Frame(notebook, padding=10)
        logs_tab = ttk.Frame(notebook, padding=10)
        settings_tab = ttk.Frame(notebook, padding=10)
        raw_tab = ttk.Frame(notebook, padding=10)
        notebook.add(summary_tab, text="统计汇总")
        notebook.add(apis_tab, text="API 管理")
        notebook.add(models_tab, text="模型管理")
        notebook.add(mcps_tab, text="MCP")
        notebook.add(logs_tab, text="最近日志")
        notebook.add(settings_tab, text="配置")
        notebook.add(raw_tab, text="高级 JSON")

        self.create_summary_tab(summary_tab)
        self.create_apis_tab(apis_tab)
        self.create_models_tab(models_tab)
        self.create_mcps_tab(mcps_tab)
        self.create_logs_tab(logs_tab)
        self.create_settings_tab(settings_tab)
        self.create_raw_tab(raw_tab)
        self.root.bind_all("<ButtonPress>", self.mark_user_interaction, add="+")
        self.root.bind_all("<KeyPress>", self.mark_user_interaction, add="+")
        self.root.bind_all("<MouseWheel>", self.mark_user_interaction, add="+")

    def create_settings_tab(self, parent):
        parent.columnconfigure(1, weight=1)
        parent.columnconfigure(3, weight=1)

        ttk.Label(parent, text="Cherry 地址:").grid(row=0, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.upstream_url_var).grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(5, 12), pady=4)

        ttk.Label(parent, text="Cherry Key:").grid(row=0, column=2, sticky=tk.W, pady=4)
        self.upstream_key_entry = ttk.Entry(parent, textvariable=self.upstream_key_var, show="*")
        self.upstream_key_entry.grid(row=0, column=3, sticky=(tk.W, tk.E), padx=(5, 0), pady=4)

        ttk.Label(parent, text="监听地址:").grid(row=1, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.listen_host_var).grid(row=1, column=1, sticky=(tk.W, tk.E), padx=(5, 12), pady=4)

        ttk.Label(parent, text="端口:").grid(row=1, column=2, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.listen_port_var, width=10).grid(row=1, column=3, sticky=tk.W, padx=(5, 0), pady=4)

        ttk.Label(parent, text="币种:").grid(row=2, column=0, sticky=tk.W, pady=4)
        currency_combo = ttk.Combobox(parent, textvariable=self.currency_var, values=["CNY", "USD"], state="readonly", width=8)
        currency_combo.grid(row=2, column=1, sticky=tk.W, padx=(5, 12), pady=4)

        ttk.Label(parent, text="默认输入/1M:").grid(row=2, column=2, sticky=tk.W, pady=4)
        default_price = ttk.Frame(parent)
        default_price.grid(row=2, column=3, sticky=(tk.W, tk.E), padx=(5, 0), pady=4)
        ttk.Entry(default_price, textvariable=self.default_input_price_var, width=12).grid(row=0, column=0, padx=(0, 8))
        ttk.Label(default_price, text="默认输出/1M:").grid(row=0, column=1)
        ttk.Entry(default_price, textvariable=self.default_output_price_var, width=12).grid(row=0, column=2, padx=(5, 0))

        ttk.Label(parent, text="USD→CNY 汇率:").grid(row=3, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.exchange_rate_var, width=10).grid(row=3, column=1, sticky=tk.W, padx=(5, 12), pady=4)
        ttk.Label(parent, text="用于统计页 USD 费用换算为 CNY 显示", foreground="#888").grid(row=3, column=2, columnspan=2, sticky=tk.W, pady=4)

        actions = ttk.Frame(parent)
        actions.grid(row=4, column=0, columnspan=4, sticky=tk.W, pady=(8, 0))
        ttk.Button(actions, text="保存并热重载", command=self.save_config_from_ui).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(actions, text="重载配置到界面", command=self.load_config_to_ui).grid(row=0, column=1, padx=(0, 8))
        ttk.Label(actions, text="监听地址/端口变更仍需重启服务").grid(row=0, column=2, padx=(4, 0))

    def create_summary_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        self.total_var = tk.StringVar(value="请求 0 次，Token 0，费用 0")
        ttk.Label(parent, textvariable=self.total_var, font=("Arial", 12, "bold")).grid(row=0, column=0, sticky=tk.W, pady=(0, 8))

        buttons = ttk.Frame(parent)
        buttons.grid(row=1, column=0, sticky=tk.W, pady=(0, 8))
        ttk.Button(buttons, text="删除选中统计", command=self.delete_selected_summary).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="一键清空统计", command=self.clear_usage).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="导出统计 CSV", command=self.export_summary_csv).grid(row=0, column=2, padx=(0, 8))
        ttk.Button(buttons, text="导出日志 CSV", command=self.export_logs_csv).grid(row=0, column=3, padx=(0, 8))

        columns = ("api_name", "model", "request_count", "total_tokens", "cost", "currency", "cost_cny")
        self.summary_tree = ttk.Treeview(parent, columns=columns, show="headings", height=14)
        headings = {
            "api_name": "API",
            "model": "模型",
            "request_count": "请求数",
            "total_tokens": "总 Token",
            "cost": "费用",
            "currency": "币种",
            "cost_cny": "折合CNY",
        }
        widths = {"api_name": 160, "model": 260, "request_count": 80, "total_tokens": 100, "cost": 100, "currency": 70, "cost_cny": 100}
        for col in columns:
            self.summary_tree.heading(col, text=headings[col])
            self.summary_tree.column(col, width=widths[col], anchor=tk.W)
        self.setup_sortable_tree(self.summary_tree, numeric_cols={"request_count", "total_tokens", "cost"})
        self.summary_tree.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.summary_tree.yview)
        self.summary_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=2, column=1, sticky=(tk.N, tk.S))

    def create_apis_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        buttons = ttk.Frame(parent)
        buttons.grid(row=0, column=0, sticky=tk.W, pady=(0, 8))
        ttk.Button(buttons, text="新增 API", command=self.add_api_row).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="删除选中", command=self.delete_selected_api_row).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="生成新 Key", command=self.generate_api_key).grid(row=0, column=2, padx=(0, 8))
        ttk.Label(buttons, text="双击单元格编辑，保存后热重载").grid(row=0, column=3, padx=(4, 0))

        columns = ("key", "name", "enabled", "admin")
        self.apis_tree = ttk.Treeview(parent, columns=columns, show="headings", height=12)
        headings = {"key": "客户端 Key", "name": "名称", "enabled": "启用", "admin": "管理员"}
        widths = {"key": 420, "name": 220, "enabled": 80, "admin": 80}
        for col in columns:
            self.apis_tree.heading(col, text=headings[col])
            self.apis_tree.column(col, width=widths[col], anchor=tk.W)
        self.setup_sortable_tree(self.apis_tree)
        self.apis_tree.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.apis_tree.bind("<<TreeviewSelect>>", self.on_api_select)
        self.apis_tree.bind("<Double-1>", lambda event: self.begin_tree_edit(event, self.apis_tree, {"key", "name", "enabled", "admin"}, self.auto_save_api_config, {"enabled": "bool", "admin": "bool"}))

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.apis_tree.yview)
        self.apis_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=1, column=1, sticky=(tk.N, tk.S))

    def create_models_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        buttons = ttk.Frame(parent)
        buttons.grid(row=0, column=0, sticky=tk.W, pady=(0, 8))
        ttk.Button(buttons, text="从 Cherry 拉取模型", command=self.fetch_upstream_models).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="新增模型", command=self.add_model_row).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="批量补模型", command=self.show_bulk_add_models).grid(row=0, column=2, padx=(0, 8))
        ttk.Button(buttons, text="导入价格表", command=self.import_price_table).grid(row=0, column=3, padx=(0, 8))
        ttk.Button(buttons, text="删除选中", command=self.delete_selected_model_row).grid(row=0, column=4, padx=(0, 8))
        ttk.Label(buttons, text="双击单元格编辑，保存后热重载").grid(row=0, column=5, padx=(4, 0))

        columns = ("public_model", "upstream_model", "currency", "input_per_1m", "output_per_1m", "source")
        self.models_tree = ttk.Treeview(parent, columns=columns, show="headings", height=13)
        headings = {
            "public_model": "模型备注名",
            "upstream_model": "转发到 Cherry 模型",
            "currency": "币种",
            "input_per_1m": "输入/1M",
            "output_per_1m": "输出/1M",
            "source": "来源",
        }
        widths = {
            "public_model": 240,
            "upstream_model": 300,
            "currency": 70,
            "input_per_1m": 90,
            "output_per_1m": 90,
            "source": 90,
        }
        for col in columns:
            self.models_tree.heading(col, text=headings[col])
            self.models_tree.column(col, width=widths[col], anchor=tk.W)
        self.setup_sortable_tree(self.models_tree, numeric_cols={"input_per_1m", "output_per_1m"})
        self.models_tree.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.models_tree.bind("<<TreeviewSelect>>", self.on_model_select)
        self.models_tree.bind("<Double-1>", lambda event: self.begin_tree_edit(event, self.models_tree, {"public_model", "upstream_model", "currency", "input_per_1m", "output_per_1m"}, self.auto_save_model_config, {"input_per_1m": "number", "output_per_1m": "number"}, {"currency": ["CNY", "USD"]}))

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.models_tree.yview)
        self.models_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=1, column=1, sticky=(tk.N, tk.S))

    def create_mcps_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        parent.rowconfigure(3, weight=1)

        buttons = ttk.Frame(parent)
        buttons.grid(row=0, column=0, sticky=tk.W, pady=(0, 8))
        ttk.Button(buttons, text="刷新 MCP 列表", command=self.refresh_mcps).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="测试 initialize", command=self.test_selected_mcp).grid(row=0, column=1, padx=(0, 8))

        columns = ("id", "name", "disabled", "command", "args")
        self.mcps_tree = ttk.Treeview(parent, columns=columns, show="headings", height=9)
        headings = {
            "id": "server_id",
            "name": "名称",
            "disabled": "禁用",
            "command": "命令",
            "args": "参数",
        }
        widths = {"id": 220, "name": 180, "disabled": 60, "command": 220, "args": 360}
        for col in columns:
            self.mcps_tree.heading(col, text=headings[col])
            self.mcps_tree.column(col, width=widths[col], anchor=tk.W)
        self.setup_sortable_tree(self.mcps_tree)
        self.mcps_tree.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.mcps_tree.yview)
        self.mcps_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=1, column=1, sticky=(tk.N, tk.S))

        ttk.Label(parent, text="MCP 测试响应").grid(row=2, column=0, sticky=tk.W, pady=(10, 4))
        self.mcp_result_text = scrolledtext.ScrolledText(parent, wrap=tk.WORD, height=8)
        self.mcp_result_text.grid(row=3, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

    def create_logs_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        columns = (
            "id",
            "created_at",
            "api_name",
            "model",
            "status_code",
            "total_tokens",
            "cost",
            "currency",
            "duration_ms",
            "error",
        )
        self.logs_tree = ttk.Treeview(parent, columns=columns, show="headings", height=18)
        headings = {
            "id": "ID",
            "created_at": "时间",
            "api_name": "API",
            "model": "模型",
            "status_code": "状态",
            "total_tokens": "Token",
            "cost": "费用",
            "currency": "币种",
            "duration_ms": "耗时ms",
            "error": "错误",
        }
        widths = {
            "id": 0,
            "created_at": 180,
            "api_name": 130,
            "model": 220,
            "status_code": 70,
            "total_tokens": 80,
            "cost": 90,
            "currency": 70,
            "duration_ms": 80,
            "error": 260,
        }
        for col in columns:
            self.logs_tree.heading(col, text=headings[col])
            self.logs_tree.column(col, width=widths[col], anchor=tk.W)
        self.setup_sortable_tree(self.logs_tree, numeric_cols={"status_code", "total_tokens", "cost", "duration_ms"}, date_cols={"created_at"})
        self.logs_tree.column("id", width=0, minwidth=0, stretch=False)
        self.logs_tree.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.logs_tree.bind("<Double-1>", self.show_selected_log_detail)

        buttons = ttk.Frame(parent)
        buttons.grid(row=0, column=0, sticky=tk.W, pady=(0, 8))
        ttk.Button(buttons, text="删除选中日志", command=self.delete_selected_log).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="一键清空统计", command=self.clear_usage).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="导出日志 CSV", command=self.export_logs_csv).grid(row=0, column=2, padx=(0, 8))

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.logs_tree.yview)
        self.logs_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=1, column=1, sticky=(tk.N, tk.S))

    def create_raw_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        ttk.Label(parent, text="模型价格 / 别名等高级配置。保存前会校验 JSON。").grid(row=0, column=0, sticky=tk.W, pady=(0, 8))
        self.raw_config_text = scrolledtext.ScrolledText(parent, wrap=tk.WORD, height=20)
        self.raw_config_text.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        buttons = ttk.Frame(parent)
        buttons.grid(row=2, column=0, sticky=tk.W, pady=(8, 0))
        ttk.Button(buttons, text="从文件载入 JSON", command=self.load_config_to_ui).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="保存高级 JSON", command=self.save_raw_config).grid(row=0, column=1)

    def load_config(self):
        with CONFIG_PATH.open("r", encoding="utf-8") as file:
            self.config = json.load(file)
        return self.config

    def load_config_to_ui(self):
        try:
            config = self.load_config()
        except Exception as exc:
            messagebox.showerror("配置读取失败", str(exc))
            return

        pricing = config.get("pricing", {})
        default_price = pricing.get("default", {})
        self.upstream_url_var.set(config.get("upstream_base_url", "http://127.0.0.1:23333"))
        self.upstream_key_var.set(config.get("upstream_api_key", ""))
        self.listen_host_var.set(config.get("listen_host", "127.0.0.1"))
        self.listen_port_var.set(str(config.get("listen_port", 8000)))
        self.currency_var.set(pricing.get("currency", "USD"))
        self.default_input_price_var.set(str(self.price_per_1m(default_price, "input")))
        self.default_output_price_var.set(str(self.price_per_1m(default_price, "output")))
        self.exchange_rate_var.set(str(config.get("exchange_rate", 6.8)))
        self.raw_config_text.delete("1.0", tk.END)
        self.raw_config_text.insert(tk.END, json.dumps(config, ensure_ascii=False, indent=2))
        self.update_connection_text()
        self.load_api_rows_from_config()
        self.load_model_rows_from_config()

    def current_admin_key(self):
        keys = self.config.get("proxy_api_keys", {})
        for key, value in keys.items():
            if value.get("enabled", True) and value.get("admin", False):
                return key
        for key, value in keys.items():
            if value.get("enabled", True):
                return key
        return ""

    def update_connection_text(self):
        host = self.listen_host_var.get().strip() or "127.0.0.1"
        port = self.listen_port_var.get().strip() or "8000"
        display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
        self.base_url_var.set(f"http://{display_host}:{port}/v1")
        self.proxy_key_var.set(self.current_admin_key())

    def copy_to_clipboard(self, value, message):
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.status_var.set(message)

    def mark_user_interaction(self, _event=None):
        self.user_interacting_until = time.time() + 8

    def setup_sortable_tree(self, tree, numeric_cols=None, date_cols=None):
        numeric_cols = set(numeric_cols or [])
        date_cols = set(date_cols or [])
        self.tree_column_types[tree] = {
            col: "number" if col in numeric_cols else "date" if col in date_cols else "text"
            for col in tree["columns"]
        }
        for col in tree["columns"]:
            text = tree.heading(col).get("text", col)
            tree.heading(col, text=text, command=lambda c=col, t=tree: self.sort_tree(t, c))

    def sort_tree(self, tree, col):
        columns = list(tree["columns"])
        if col not in columns:
            return
        index = columns.index(col)
        descending = not self.sort_state.get((id(tree), col), False)
        self.sort_state[(id(tree), col)] = descending

        def key_for(item):
            values = tree.item(item, "values")
            value = values[index] if index < len(values) else ""
            col_type = self.tree_column_types.get(tree, {}).get(col, "text")
            if col_type == "number":
                try:
                    return float(str(value).replace(",", ""))
                except ValueError:
                    return 0
            if col_type == "date":
                try:
                    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    return str(value)
            return str(value).lower()

        for position, item in enumerate(sorted(tree.get_children(""), key=key_for, reverse=descending)):
            tree.move(item, "", position)

    def begin_tree_edit(self, event, tree, editable_columns, save_callback, column_types=None, column_choices=None):
        self.mark_user_interaction()
        row_id = tree.identify_row(event.y)
        column = tree.identify_column(event.x)
        if not row_id or not column:
            return
        columns = list(tree["columns"])
        column_index = int(column[1:]) - 1
        if column_index < 0 or column_index >= len(columns):
            return
        col_name = columns[column_index]
        if col_name not in editable_columns:
            return
        values = list(tree.item(row_id, "values"))
        while len(values) < len(columns):
            values.append("")
        current = values[column_index]
        column_types = column_types or {}
        column_choices = column_choices or {}

        if column_types.get(col_name) == "bool":
            values[column_index] = "否" if current == "是" else "是"
            tree.item(row_id, values=values)
            save_callback()
            return

        if self.edit_widget is not None:
            self.edit_widget.destroy()
            self.edit_widget = None

        bbox = tree.bbox(row_id, column)
        if not bbox:
            return
        x, y, width, height = bbox

        choices = column_choices.get(col_name)
        if choices:
            editor = ttk.Combobox(tree, values=choices, state="readonly")
            editor.set(current if current in choices else choices[0])
            editor.place(x=x, y=y, width=width, height=height)
            editor.focus_set()
            self.edit_widget = editor

            def commit_combo(_event=None):
                if self.edit_widget is not editor:
                    return
                new_value = editor.get().strip()
                values[column_index] = new_value
                editor.destroy()
                self.edit_widget = None
                tree.item(row_id, values=values)
                save_callback()

            def cancel_combo(_event=None):
                if self.edit_widget is not editor:
                    return
                editor.destroy()
                self.edit_widget = None

            editor.bind("<<ComboboxSelected>>", commit_combo)
            editor.bind("<FocusOut>", commit_combo)
            editor.bind("<Escape>", cancel_combo)
            return

        editor = ttk.Entry(tree)
        editor.insert(0, current)
        editor.select_range(0, tk.END)
        editor.place(x=x, y=y, width=width, height=height)
        editor.focus_set()
        self.edit_widget = editor

        def commit(_event=None):
            if self.edit_widget is not editor:
                return
            new_value = editor.get().strip()
            if tree is self.apis_tree and col_name == "key":
                if not new_value:
                    messagebox.showerror("Key 错误", "Key 不能为空。")
                    editor.focus_set()
                    return
                for item in tree.get_children():
                    if item != row_id:
                        other_values = tree.item(item, "values")
                        if other_values and other_values[0] == new_value:
                            messagebox.showerror("Key 重复", "这个 Key 已经存在。")
                            editor.focus_set()
                            return
            if column_types.get(col_name) == "number":
                try:
                    new_value = str(float(new_value or 0))
                except ValueError:
                    messagebox.showerror("价格错误", "价格必须是数字。")
                    editor.focus_set()
                    return
            values[column_index] = new_value
            editor.destroy()
            self.edit_widget = None
            tree.item(row_id, values=values)
            save_callback()

        def cancel(_event=None):
            if self.edit_widget is not editor:
                return
            editor.destroy()
            self.edit_widget = None

        editor.bind("<Return>", commit)
        editor.bind("<FocusOut>", commit)
        editor.bind("<Escape>", cancel)

    def hot_reload_server(self, headers=None, base_url=None):
        try:
            response = requests.post(
                f"{base_url or self.service_base_url()}/admin/reload",
                headers=headers or self.auth_headers(),
                timeout=3,
            )
            response.raise_for_status()
            return True
        except requests.RequestException:
            return False

    def format_datetime(self, value):
        if not value:
            return ""
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return dt.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return str(value)

    def format_cost_parts(self, rows):
        try:
            rate = float(self.exchange_rate_var.get() or 6.8)
        except ValueError:
            rate = 6.8
        parts = []
        total_cny = 0.0
        for item in rows:
            cost = item.get('cost', 0)
            currency = item.get('currency', '')
            parts.append(f"{cost:.8f} {currency}".strip())
            if currency == "CNY":
                total_cny += cost
            elif currency == "USD":
                total_cny += cost * rate
        if len(rows) == 1 and rows[0].get('currency', '') in ('CNY', 'USD'):
            return " / ".join(parts)
        if total_cny > 0:
            cny_parts = [p for p in parts]
            cny_parts.append(f"≈ {total_cny:.6f} CNY")
            return " / ".join(parts) + f"  ≈ ¥{total_cny:.4f}"
        return " / ".join(parts) if parts else "0"

    def save_config_from_ui(self, show_message=True):
        try:
            reload_headers = self.auth_headers()
            reload_base_url = self.service_base_url_from_config(self.config)
            config = json.loads(self.raw_config_text.get("1.0", tk.END))
            config["upstream_base_url"] = self.upstream_url_var.get().strip().rstrip("/")
            config["upstream_api_key"] = self.upstream_key_var.get().strip()
            config["listen_host"] = self.listen_host_var.get().strip() or "127.0.0.1"
            config["listen_port"] = int(self.listen_port_var.get().strip())
            config.setdefault("pricing", {})
            config["pricing"]["currency"] = self.currency_var.get().strip() or "USD"
            config["pricing"].setdefault("default", {})
            config["pricing"]["default"]["currency"] = self.currency_var.get().strip() or "USD"
            config["pricing"]["default"]["input_per_1m"] = float(self.default_input_price_var.get().strip() or 0)
            config["pricing"]["default"]["output_per_1m"] = float(self.default_output_price_var.get().strip() or 0)
            config["exchange_rate"] = float(self.exchange_rate_var.get().strip() or 6.8)
            self.apply_api_rows_to_config(config)
            self.apply_model_rows_to_config(config)
            self.write_config(config)
            hot_reloaded = self.hot_reload_server(headers=reload_headers, base_url=reload_base_url)
            self.load_config_to_ui()
            if show_message:
                message = "配置已保存"
                if hot_reloaded:
                    message += "，服务已热重载。"
                else:
                    message += "。服务未运行时会在下次启动生效。"
                messagebox.showinfo("已保存", message)
        except Exception as exc:
            if show_message:
                messagebox.showerror("保存失败", str(exc))
            raise

    def save_raw_config(self):
        try:
            reload_headers = self.auth_headers()
            reload_base_url = self.service_base_url_from_config(self.config)
            config = json.loads(self.raw_config_text.get("1.0", tk.END))
            self.write_config(config)
            hot_reloaded = self.hot_reload_server(headers=reload_headers, base_url=reload_base_url)
            self.load_config_to_ui()
            if hot_reloaded:
                messagebox.showinfo("已保存", "高级 JSON 已保存，服务已热重载。")
            else:
                messagebox.showinfo("已保存", "高级 JSON 已保存。服务未运行时会在下次启动生效。")
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))

    def write_config(self, config):
        with CONFIG_PATH.open("w", encoding="utf-8") as file:
            json.dump(config, file, ensure_ascii=False, indent=2)
            file.write("\n")

    def service_base_url(self):
        host = self.listen_host_var.get().strip() or "127.0.0.1"
        if host in ("0.0.0.0", "::"):
            host = "127.0.0.1"
        port = self.listen_port_var.get().strip() or "8000"
        return f"http://{host}:{port}"

    def service_base_url_from_config(self, config):
        host = str(config.get("listen_host", "127.0.0.1")).strip() or "127.0.0.1"
        if host in ("0.0.0.0", "::"):
            host = "127.0.0.1"
        port = str(config.get("listen_port", 8000)).strip() or "8000"
        return f"http://{host}:{port}"

    def auth_headers(self):
        key = self.current_admin_key()
        return {"Authorization": f"Bearer {key}"} if key else {}

    def upstream_headers(self):
        key = self.upstream_key_var.get().strip()
        return {"Authorization": f"Bearer {key}"} if key else {}

    def parse_model_items(self, payload):
        raw_models = []
        if isinstance(payload, dict):
            raw_models = payload.get("data") or payload.get("models") or []
        elif isinstance(payload, list):
            raw_models = payload

        model_items = []
        seen_upstream = set()
        for item in raw_models:
            if isinstance(item, str):
                upstream_model = item
                public_model = item.split(":", 1)[1] if ":" in item else item
                provider = ""
                provider_name = ""
            elif isinstance(item, dict):
                upstream_model = item.get("id") or item.get("model") or item.get("name")
                public_model = item.get("name") or item.get("provider_model_id") or item.get("model") or upstream_model
                provider = item.get("provider") or ""
                provider_name = item.get("provider_name") or item.get("owned_by") or ""
            else:
                upstream_model = None
                public_model = None
                provider = ""
                provider_name = ""
            if not upstream_model or upstream_model in seen_upstream:
                continue
            seen_upstream.add(upstream_model)
            model_items.append(
                {
                    "public_model": str(public_model).strip(),
                    "upstream_model": str(upstream_model).strip(),
                    "provider": str(provider).strip(),
                    "provider_name": str(provider_name).strip(),
                }
            )
        return model_items

    def parse_model_ids(self, payload):
        return [item["public_model"] for item in self.parse_model_items(payload)]

    def load_api_rows_from_config(self):
        if not hasattr(self, "apis_tree"):
            return
        self.apis_tree.delete(*self.apis_tree.get_children())
        for key, info in self.config.get("proxy_api_keys", {}).items():
            self.insert_api_row(
                key,
                info.get("name", ""),
                bool(info.get("enabled", True)),
                bool(info.get("admin", False)),
            )

    def insert_api_row(self, key, name, enabled=True, admin=False):
        self.apis_tree.insert(
            "",
            tk.END,
            iid=key if key and not self.apis_tree.exists(key) else "",
            values=(key, name or key, "是" if enabled else "否", "是" if admin else "否"),
        )

    def add_api_row(self):
        key = f"sk-{secrets.token_urlsafe(24)}"
        name = f"api-{len(self.apis_tree.get_children()) + 1}"
        self.insert_api_row(key, name, True, False)
        self.auto_save_api_config()

    def delete_selected_api_row(self):
        selection = self.apis_tree.selection()
        if not selection:
            messagebox.showwarning("未选择", "先选中一个 API。")
            return
        if not messagebox.askyesno("确认删除", "删除后这个客户端 Key 将不能再用。继续？"):
            return
        for item in selection:
            self.apis_tree.delete(item)
        self.auto_save_api_config()

    def generate_api_key(self):
        key = f"sk-{secrets.token_urlsafe(24)}"
        name = f"api-{len(self.apis_tree.get_children()) + 1}"
        self.insert_api_row(key, name, True, False)
        self.auto_save_api_config()
        self.copy_to_clipboard(key, "新 Key 已生成并复制")

    def on_api_select(self, _event=None):
        selection = self.apis_tree.selection()
        if not selection:
            return
        key, name, enabled, admin = self.apis_tree.item(selection[0], "values")
        self.api_key_var.set(key)
        self.api_name_var.set(name)
        self.api_enabled_var.set(enabled == "是")
        self.api_admin_var.set(admin == "是")

    def apply_api_editor(self):
        selection = self.apis_tree.selection()
        if not selection:
            messagebox.showwarning("未选择", "先选中一个 API。")
            return
        key = self.api_key_var.get().strip()
        if not key:
            messagebox.showerror("Key 错误", "Key 不能为空。")
            return
        for item in self.apis_tree.get_children():
            if item != selection[0]:
                values = self.apis_tree.item(item, "values")
                if values and values[0] == key:
                    messagebox.showerror("Key 重复", "这个 Key 已经存在。")
                    return
        self.apis_tree.item(
            selection[0],
            values=(
                key,
                self.api_name_var.get().strip() or key,
                "是" if self.api_enabled_var.get() else "否",
                "是" if self.api_admin_var.get() else "否",
            ),
        )
        self.auto_save_api_config()

    def auto_save_api_config(self):
        try:
            self.save_config_from_ui(show_message=False)
            self.status_var.set("API 配置已自动保存并热重载")
        except Exception as exc:
            messagebox.showerror("自动保存失败", str(exc))
            self.load_config_to_ui()

    def apply_api_rows_to_config(self, config):
        keys = {}
        has_admin = False
        for item in self.apis_tree.get_children():
            key, name, enabled, admin = self.apis_tree.item(item, "values")
            key = str(key).strip()
            if not key or key in keys:
                continue
            is_admin = admin == "是"
            has_admin = has_admin or (enabled == "是" and is_admin)
            keys[key] = {
                "name": str(name).strip() or key,
                "enabled": enabled == "是",
                "admin": is_admin,
            }
        if not keys:
            raise ValueError("至少保留一个 API Key。")
        if not has_admin:
            raise ValueError("至少保留一个启用的管理员 API Key，否则管理界面无法读取统计。")
        config["proxy_api_keys"] = keys

    def price_per_1m(self, price, side):
        return price.get(f"{side}_per_1m", 0)

    def load_model_rows_from_config(self):
        if not hasattr(self, "models_tree"):
            return
        self.models_tree.delete(*self.models_tree.get_children())
        aliases = self.config.get("model_aliases", {})
        pricing = self.config.get("pricing", {})
        model_prices = pricing.get("models", {})
        default_currency = pricing.get("default", {}).get("currency") or pricing.get("currency", "USD")
        added = set()

        for public_model, upstream_model in aliases.items():
            price = model_prices.get(public_model, {})
            self.insert_model_row(
                public_model,
                upstream_model,
                price.get("currency", default_currency),
                self.price_per_1m(price, "input"),
                self.price_per_1m(price, "output"),
                "自定义",
            )
            added.add(public_model)

        for model_id, price in model_prices.items():
            if model_id in added:
                continue
            self.insert_model_row(
                model_id,
                aliases.get(model_id, model_id),
                price.get("currency", default_currency),
                self.price_per_1m(price, "input"),
                self.price_per_1m(price, "output"),
                "定价",
            )
            added.add(model_id)

        for model_id in self.config.get("extra_model_ids", []):
            if model_id in added:
                continue
            self.insert_model_row(model_id, model_id, default_currency, 0, 0, "手动")
            added.add(model_id)

    def insert_model_row(self, public_model, upstream_model, currency, input_price, output_price, source):
        self.models_tree.insert(
            "",
            tk.END,
            values=(
                public_model,
                upstream_model or public_model,
                currency or "USD",
                str(input_price),
                str(output_price),
                source,
            ),
        )

    def existing_public_models(self):
        result = set()
        for item in self.models_tree.get_children():
            values = self.models_tree.item(item, "values")
            if values:
                result.add(values[0])
        return result

    def existing_upstream_models(self):
        result = set()
        for item in self.models_tree.get_children():
            values = self.models_tree.item(item, "values")
            if values and len(values) > 1:
                result.add(values[1])
        return result

    def unique_public_model_name(self, public_model, upstream_model, provider, provider_name, existing):
        public_model = str(public_model or upstream_model).strip()
        upstream_model = str(upstream_model or public_model).strip()
        if public_model not in existing:
            return public_model

        suffixes = [
            str(provider_name or "").strip().replace(" ", "-"),
            str(provider or "").strip()[:8],
        ]
        for suffix in suffixes:
            if not suffix:
                continue
            candidate = f"{public_model}@{suffix}"
            if candidate not in existing:
                return candidate

        base = public_model
        index = 2
        while f"{base}-{index}" in existing:
            index += 1
        return f"{base}-{index}"

    def fetch_upstream_models(self):
        def worker():
            try:
                base_url = self.upstream_url_var.get().strip().rstrip("/")
                if not base_url:
                    raise ValueError("请先填写 Cherry 地址")
                response = requests.get(
                    f"{base_url}/v1/models",
                    headers=self.upstream_headers(),
                    timeout=10,
                )
                response.raise_for_status()
                model_items = self.parse_model_items(response.json())
                self.root.after(0, self.add_upstream_models_to_tree, model_items)
            except Exception as exc:
                self.root.after(0, messagebox.showerror, "拉取模型失败", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def add_upstream_models_to_tree(self, model_items):
        default_currency = self.currency_var.get().strip() or "USD"
        existing = self.existing_public_models()
        existing_upstreams = self.existing_upstream_models()
        added = 0
        for model in model_items:
            if isinstance(model, str):
                model = {
                    "public_model": model.split(":", 1)[1] if ":" in model else model,
                    "upstream_model": model,
                    "provider": "",
                    "provider_name": "",
                }
            public_model = model.get("public_model", "")
            upstream_model = model.get("upstream_model", "") or public_model
            if not public_model or not upstream_model or upstream_model in existing_upstreams:
                continue
            public_model = self.unique_public_model_name(
                public_model,
                upstream_model,
                model.get("provider", ""),
                model.get("provider_name", ""),
                existing,
            )
            self.insert_model_row(public_model, upstream_model, default_currency, 0, 0, "Cherry")
            existing.add(public_model)
            existing_upstreams.add(upstream_model)
            added += 1
        if added:
            self.auto_save_model_config()
        messagebox.showinfo("模型拉取完成", f"新增 {added} 个模型，当前共 {len(existing)} 个。")

    def add_model_row(self):
        default_currency = self.currency_var.get().strip() or "USD"
        self.insert_model_row("custom-model-name", "cherry-model-name", default_currency, 0, 0, "手动")
        self.auto_save_model_config()

    def show_bulk_add_models(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("批量补模型")
        dialog.geometry("780x520")
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)

        ttk.Label(
            dialog,
            text="每行一个模型：短名 = provider:id，或只写 provider:id。也支持 短名 -> provider:id、短名,provider:id。",
        ).grid(row=0, column=0, sticky=tk.W, padx=10, pady=(10, 6))

        text = scrolledtext.ScrolledText(dialog, wrap=tk.WORD)
        text.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=10)
        text.insert(tk.END, "gpt-5.4 = afc0d0b3-4182-4c8e-8c2d-cb3dcda9c77d:gpt-5.4\n")

        actions = ttk.Frame(dialog)
        actions.grid(row=2, column=0, sticky=tk.W, padx=10, pady=10)
        ttk.Button(actions, text="添加并热重载", command=lambda: self.add_bulk_model_rows(text.get("1.0", tk.END), dialog)).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(actions, text="取消", command=dialog.destroy).grid(row=0, column=1)

    def parse_bulk_model_lines(self, raw_text):
        rows = []
        for line_number, raw_line in enumerate(raw_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            public_model = ""
            upstream_model = ""
            for separator in ("=>", "->", "=", ",", "\t"):
                if separator in line:
                    public_model, upstream_model = [part.strip() for part in line.split(separator, 1)]
                    break
            else:
                upstream_model = line
                public_model = line.split(":", 1)[1] if ":" in line else line

            if not public_model or not upstream_model:
                raise ValueError(f"第 {line_number} 行格式不完整。")
            rows.append(
                {
                    "public_model": public_model,
                    "upstream_model": upstream_model,
                    "provider": upstream_model.split(":", 1)[0] if ":" in upstream_model else "",
                    "provider_name": "",
                }
            )
        return rows

    def add_bulk_model_rows(self, raw_text, dialog):
        try:
            model_items = self.parse_bulk_model_lines(raw_text)
        except ValueError as exc:
            messagebox.showerror("批量补模型失败", str(exc))
            return
        before = len(self.models_tree.get_children())
        self.add_upstream_models_to_tree(model_items)
        added = len(self.models_tree.get_children()) - before
        if added:
            dialog.destroy()

    def import_price_table(self):
        path = filedialog.askopenfilename(
            title="选择价格表 CSV",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return

        try:
            rows, duplicate_count = self.read_price_table_csv(path, self.currency_var.get().strip() or "USD")
            result = self.apply_price_table_rows(rows)
        except ValueError as exc:
            messagebox.showerror("导入价格表失败", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("导入价格表失败", f"读取文件失败：{exc}")
            return

        if result["updated"]:
            self.auto_save_model_config()

        detail_lines = [
            f"已更新 {result['updated']} 个模型价格。",
            f"未匹配 {len(result['missing'])} 个。",
        ]
        if duplicate_count:
            detail_lines.append(f"CSV 内重复模型 {duplicate_count} 行，已按最后一次出现的价格处理。")
        if result["ambiguous"]:
            detail_lines.append(f"匹配歧义 {len(result['ambiguous'])} 个，已跳过。")
        if result["missing"]:
            detail_lines.append("未匹配示例：" + "、".join(result["missing"][:10]))
        if result["ambiguous"]:
            detail_lines.append("歧义示例：" + "、".join(result["ambiguous"][:10]))
        messagebox.showinfo("价格表导入完成", "\n".join(detail_lines))

    def read_price_table_csv(self, path, default_currency):
        last_error = None
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                with open(path, newline="", encoding=encoding) as csv_file:
                    return self.parse_price_table_csv(csv_file, default_currency)
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"CSV 编码无法识别：{last_error}")

    def parse_price_table_csv(self, csv_file, default_currency):
        reader = csv.DictReader(csv_file)
        headers = reader.fieldnames or []
        if not headers:
            raise ValueError("CSV 没有表头。")

        columns = self.detect_price_table_columns(headers)
        missing_columns = [name for name, column in columns.items() if name != "currency" and not column]
        if missing_columns:
            raise ValueError("CSV 缺少必要列：模型、输入价格、输出价格。")

        inferred_currency = self.infer_price_table_currency(headers, default_currency)
        rows_by_model = {}
        duplicate_count = 0
        for line_number, row in enumerate(reader, start=2):
            model = str(row.get(columns["model"], "")).strip()
            if not model:
                continue
            if model in rows_by_model:
                duplicate_count += 1

            currency = inferred_currency
            if columns.get("currency"):
                currency = self.normalize_price_currency(row.get(columns["currency"], ""), inferred_currency)

            rows_by_model[model] = {
                "model": model,
                "currency": currency,
                "input_per_1m": self.parse_price_amount(row.get(columns["input"], ""), line_number, "输入价格"),
                "output_per_1m": self.parse_price_amount(row.get(columns["output"], ""), line_number, "输出价格"),
            }

        if not rows_by_model:
            raise ValueError("CSV 没有可导入的价格行。")
        return list(rows_by_model.values()), duplicate_count

    def detect_price_table_columns(self, headers):
        columns = {"model": None, "input": None, "output": None, "currency": None}
        for header in headers:
            normalized = self.normalize_price_header(header)
            if columns["model"] is None and ("模型" in header or "model" in normalized):
                columns["model"] = header
            elif columns["input"] is None and ("输入" in header or "input" in normalized or "prompt" in normalized):
                columns["input"] = header
            elif columns["output"] is None and ("输出" in header or "output" in normalized or "completion" in normalized):
                columns["output"] = header
            elif columns["currency"] is None and ("币种" in header or "currency" in normalized):
                columns["currency"] = header
        return columns

    def normalize_price_header(self, value):
        return re.sub(r"[\s_()/\\$¥￥:：.-]+", "", str(value or "").strip().lower())

    def infer_price_table_currency(self, headers, default_currency):
        joined = " ".join(str(header or "") for header in headers).lower()
        if "$" in joined or "usd" in joined:
            return "USD"
        if "¥" in joined or "￥" in joined or "cny" in joined or "rmb" in joined or "人民币" in joined:
            return "CNY"
        return self.normalize_price_currency(default_currency, "USD")

    def normalize_price_currency(self, value, fallback):
        raw = str(value or "").strip()
        if not raw:
            return fallback
        lowered = raw.lower()
        if "$" in raw or "usd" in lowered:
            return "USD"
        if "¥" in raw or "￥" in raw or "cny" in lowered or "rmb" in lowered or "人民币" in raw:
            return "CNY"
        return raw.upper()

    def parse_price_amount(self, value, line_number, label):
        raw = str(value or "").strip()
        if raw in ("", "-", "—"):
            return 0.0
        cleaned = re.sub(r"(?i)\b(usd|cny|rmb)\b", "", raw)
        cleaned = cleaned.replace("$", "").replace("¥", "").replace("￥", "").replace(",", "").replace("元", "").strip()
        try:
            return float(cleaned)
        except ValueError as exc:
            raise ValueError(f"第 {line_number} 行{label}不是数字：{raw}") from exc

    def model_lookup_keys(self, public_model, upstream_model):
        keys = set()
        for value in (public_model, upstream_model):
            value = str(value or "").strip()
            if not value:
                continue
            keys.add(value.lower())
            if ":" in value:
                keys.add(value.rsplit(":", 1)[1].strip().lower())
        return keys

    def build_model_row_lookup(self):
        lookup = {}
        ambiguous = set()
        for item in self.models_tree.get_children():
            values = self.models_tree.item(item, "values")
            if len(values) < 2:
                continue
            for key in self.model_lookup_keys(values[0], values[1]):
                existing = lookup.get(key)
                if existing and existing != item:
                    ambiguous.add(key)
                else:
                    lookup[key] = item
        for key in ambiguous:
            lookup.pop(key, None)
        return lookup, ambiguous

    def apply_price_table_rows(self, rows):
        lookup, ambiguous_keys = self.build_model_row_lookup()
        updated = 0
        missing = []
        ambiguous = []

        for row in rows:
            key = str(row["model"]).strip().lower()
            if key in ambiguous_keys:
                ambiguous.append(row["model"])
                continue
            item = lookup.get(key)
            if not item:
                missing.append(row["model"])
                continue

            current = self.models_tree.item(item, "values")
            source = current[5] if len(current) > 5 else "手动"
            self.models_tree.item(
                item,
                values=(
                    current[0],
                    current[1],
                    row["currency"],
                    str(row["input_per_1m"]),
                    str(row["output_per_1m"]),
                    source,
                ),
            )
            updated += 1

        return {"updated": updated, "missing": missing, "ambiguous": ambiguous}

    def delete_selected_model_row(self):
        for item in self.models_tree.selection():
            self.models_tree.delete(item)
        self.auto_save_model_config()

    def on_model_select(self, _event=None):
        selection = self.models_tree.selection()
        if not selection:
            return
        public_model, upstream_model, currency, input_price, output_price, _source = self.models_tree.item(selection[0], "values")
        self.model_public_var.set(public_model)
        self.model_upstream_var.set(upstream_model)
        self.model_currency_var.set(currency)
        self.model_input_price_var.set(input_price)
        self.model_output_price_var.set(output_price)

    def apply_model_editor(self):
        selection = self.models_tree.selection()
        if not selection:
            messagebox.showwarning("未选择", "先选中一行模型。")
            return
        try:
            input_price = float(self.model_input_price_var.get().strip() or 0)
            output_price = float(self.model_output_price_var.get().strip() or 0)
        except ValueError:
            messagebox.showerror("价格错误", "输入/输出价格必须是数字。")
            return
        current = self.models_tree.item(selection[0], "values")
        source = current[5] if len(current) > 5 else "手动"
        self.models_tree.item(
            selection[0],
            values=(
                self.model_public_var.get().strip(),
                self.model_upstream_var.get().strip(),
                self.model_currency_var.get().strip() or "USD",
                str(input_price),
                str(output_price),
                source,
            ),
        )
        self.auto_save_model_config()

    def auto_save_model_config(self):
        try:
            reload_headers = self.auth_headers()
            reload_base_url = self.service_base_url_from_config(self.config)
            self.save_config_from_ui(show_message=False)
            hot_reloaded = self.hot_reload_server(headers=reload_headers, base_url=reload_base_url)
            if hot_reloaded:
                self.status_var.set("模型配置已自动保存并热重载")
            else:
                self.status_var.set("模型配置已保存，但热重载失败（服务未运行或不可达）")
                self.status_label.configure(fg="#b00020")
                self.set_header_bg("#fdecec")
        except Exception as exc:
            messagebox.showerror("自动保存失败", str(exc))

    def apply_model_rows_to_config(self, config):
        aliases = {}
        extra_model_ids = []
        model_prices = {}
        existing_public = set()

        for item in self.models_tree.get_children():
            public_model, upstream_model, currency, input_price, output_price, source = self.models_tree.item(item, "values")
            public_model = str(public_model).strip()
            upstream_model = str(upstream_model).strip() or public_model
            if not public_model or public_model in existing_public:
                continue
            existing_public.add(public_model)

            if upstream_model != public_model:
                aliases[public_model] = upstream_model
            elif source in ("手动", "定价"):
                extra_model_ids.append(public_model)

            model_prices[public_model] = {
                "currency": str(currency).strip() or config.get("pricing", {}).get("currency", "USD"),
                "input_per_1m": float(input_price or 0),
                "output_per_1m": float(output_price or 0),
            }

        config["model_aliases"] = aliases
        config["extra_model_ids"] = extra_model_ids
        config.setdefault("pricing", {})
        config["pricing"]["models"] = model_prices

    def refresh_mcps(self):
        def worker():
            try:
                response = requests.get(
                    f"{self.service_base_url()}/v1/mcps",
                    headers=self.auth_headers(),
                    timeout=8,
                )
                response.raise_for_status()
                payload = response.json()
                self.root.after(0, self.apply_mcps, payload)
            except Exception as exc:
                self.root.after(0, messagebox.showerror, "刷新 MCP 失败", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def parse_mcp_items(self, payload):
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("data", "mcps", "servers", "items"):
                value = payload.get(key)
                if isinstance(value, list):
                    return value
        return []

    def apply_mcps(self, payload):
        self.mcps_tree.delete(*self.mcps_tree.get_children())
        for item in self.parse_mcp_items(payload):
            if not isinstance(item, dict):
                continue
            server_id = item.get("id") or item.get("server_id") or item.get("name") or ""
            args = item.get("args", "")
            if isinstance(args, list):
                args = " ".join(str(arg) for arg in args)
            elif isinstance(args, dict):
                args = json.dumps(args, ensure_ascii=False)
            self.mcps_tree.insert(
                "",
                tk.END,
                values=(
                    server_id,
                    item.get("name", ""),
                    str(item.get("disabled", "")),
                    item.get("command", ""),
                    args,
                ),
            )
        self.mcp_result_text.delete("1.0", tk.END)
        self.mcp_result_text.insert(tk.END, json.dumps(payload, ensure_ascii=False, indent=2))

    def selected_mcp_id(self):
        selection = self.mcps_tree.selection()
        if not selection:
            return ""
        values = self.mcps_tree.item(selection[0], "values")
        return values[0] if values else ""

    def test_selected_mcp(self):
        server_id = self.selected_mcp_id()
        if not server_id:
            messagebox.showwarning("未选择", "先选择一个 MCP。")
            return

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "cherry-proxy-ui", "version": "0.1"},
            },
        }

        def worker():
            try:
                response = requests.post(
                    f"{self.service_base_url()}/v1/mcps/{server_id}/mcp",
                    headers=self.auth_headers(),
                    json=payload,
                    timeout=15,
                )
                content_type = response.headers.get("Content-Type", "")
                if "json" in content_type:
                    result = json.dumps(response.json(), ensure_ascii=False, indent=2)
                else:
                    result = response.text
                self.root.after(0, self.show_mcp_result, response.status_code, result)
            except Exception as exc:
                self.root.after(0, messagebox.showerror, "MCP 测试失败", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def show_mcp_result(self, status_code, text):
        self.mcp_result_text.delete("1.0", tk.END)
        self.mcp_result_text.insert(tk.END, f"HTTP {status_code}\n\n{text}")

    def start_server(self):
        if self.process and self.process.poll() is None:
            messagebox.showinfo("服务已运行", "代理服务已经在运行。")
            return
        if self.is_service_running():
            self.apply_status(True, "运行中")
            return
        try:
            self.save_config_from_ui(show_message=False)
            self.process = subprocess.Popen(
                [sys.executable, str(SERVER_PATH)],
                cwd=str(APP_DIR),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(0.6)
            self.refresh_status()
        except Exception as exc:
            messagebox.showerror("启动失败", str(exc))

    def start_server_on_launch(self):
        if self.is_service_running():
            self.apply_status(True, "运行中")
            return
        try:
            self.save_config_from_ui(show_message=False)
            self.process = subprocess.Popen(
                [sys.executable, str(SERVER_PATH)],
                cwd=str(APP_DIR),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.status_var.set("启动中...")
            self.root.after(900, self.refresh_all)
        except Exception as exc:
            self.status_var.set(f"自动启动失败: {exc}")
            self.status_label.configure(fg="#b00020")
            self.set_header_bg("#fdecec")

    def is_service_running(self):
        try:
            response = requests.get(f"{self.service_base_url()}/health", timeout=1)
            return response.status_code == 200
        except requests.RequestException:
            return False

    def stop_server(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        else:
            try:
                requests.post(
                    f"{self.service_base_url()}/admin/shutdown",
                    headers=self.auth_headers(),
                    timeout=3,
                )
                time.sleep(0.5)
            except requests.RequestException:
                pass
        self.status_var.set("已停止")
        self.status_label.configure(fg="#b00020")
        self.set_header_bg("#fdecec")

    def refresh_status(self):
        def worker():
            ok = False
            message = "未启动"
            try:
                response = requests.get(f"{self.service_base_url()}/health", timeout=2)
                if response.status_code == 200:
                    ok = True
                    message = "运行中"
            except requests.RequestException:
                if self.process and self.process.poll() is None:
                    message = "启动中或端口不可用"
            self.root.after(0, self.apply_status, ok, message)

        threading.Thread(target=worker, daemon=True).start()

    def apply_status(self, ok, message):
        self.status_var.set(message)
        self.status_label.configure(fg="#0f7b3f" if ok else "#b00020")
        self.set_header_bg("#eaf7ee" if ok else "#fdecec")

    def refresh_all(self):
        self.update_connection_text()
        self.refresh_status()
        self.refresh_usage()
        self.refresh_logs()

    def refresh_usage(self):
        def worker():
            try:
                response = requests.get(
                    f"{self.service_base_url()}/admin/usage",
                    headers=self.auth_headers(),
                    timeout=5,
                )
                response.raise_for_status()
                payload = response.json()
                self.root.after(0, self.apply_usage, payload)
            except Exception as exc:
                self.root.after(0, self.set_total_error, f"统计读取失败: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def apply_usage(self, payload):
        totals = payload.get("totals", {})
        request_count = totals.get("request_count", 0)
        prompt_tokens = totals.get("prompt_tokens", 0)
        completion_tokens = totals.get("completion_tokens", 0)
        total_tokens = totals.get("total_tokens", 0)
        cost_text = self.format_cost_parts(payload.get("cost_by_currency", []))
        month_totals = payload.get("month_totals", {})
        month_cost_text = self.format_cost_parts(payload.get("month_cost_by_currency", []))
        self.month_cost_var.set(month_cost_text)
        self.month_detail_var.set(
            f"本月 {month_totals.get('request_count', 0)} 次请求，Token {month_totals.get('total_tokens', 0)}"
        )
        self.total_var.set(
            f"请求 {request_count} 次，输入 {prompt_tokens}，输出 {completion_tokens}，"
            f"总 Token {total_tokens}，费用 {cost_text}"
        )

        try:
            rate = float(self.exchange_rate_var.get() or 6.8)
        except ValueError:
            rate = 6.8
        self.summary_tree.delete(*self.summary_tree.get_children())
        for row in payload.get("by_api_and_model", []):
            cost = row.get('cost', 0)
            currency = row.get("currency", "")
            if currency == "USD":
                cost_cny = f"¥{cost * rate:.6f}"
            elif currency == "CNY":
                cost_cny = f"¥{cost:.6f}"
            else:
                cost_cny = ""
            self.summary_tree.insert(
                "",
                tk.END,
                values=(
                    row.get("api_name", ""),
                    row.get("model", ""),
                    row.get("request_count", 0),
                    row.get("total_tokens", 0),
                    f"{cost:.8f}",
                    currency,
                    cost_cny,
                ),
            )

    def selected_summary_values(self):
        selection = self.summary_tree.selection()
        if not selection:
            return None
        values = self.summary_tree.item(selection[0], "values")
        if not values:
            return None
        return {
            "api_name": values[0],
            "model": values[1] or None,
            "currency": values[5],
        }

    def delete_selected_summary(self):
        payload = self.selected_summary_values()
        if not payload:
            messagebox.showwarning("未选择", "先选中一行统计。")
            return
        if not messagebox.askyesno("确认删除", "会删除这行统计对应的全部请求记录。继续？"):
            return

        def worker():
            try:
                response = requests.post(
                    f"{self.service_base_url()}/admin/usage/delete",
                    headers=self.auth_headers(),
                    json=payload,
                    timeout=5,
                )
                response.raise_for_status()
                self.root.after(0, self.refresh_all)
            except Exception as exc:
                self.root.after(0, messagebox.showerror, "删除统计失败", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def delete_selected_log(self):
        selection = self.logs_tree.selection()
        if not selection:
            messagebox.showwarning("未选择", "先选中一条日志。")
            return
        if not messagebox.askyesno("确认删除", f"会删除 {len(selection)} 条日志。继续？"):
            return
        log_ids = []
        for item in selection:
            values = self.logs_tree.item(item, "values")
            if values and values[0]:
                log_ids.append(values[0])

        def worker():
            try:
                for log_id in log_ids:
                    response = requests.delete(
                        f"{self.service_base_url()}/admin/logs/{log_id}",
                        headers=self.auth_headers(),
                        timeout=5,
                    )
                    response.raise_for_status()
                self.root.after(0, self.refresh_all)
            except Exception as exc:
                self.root.after(0, messagebox.showerror, "删除日志失败", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def clear_usage(self):
        if not messagebox.askyesno("确认清空", "会清空全部统计和最近日志，不能撤销。继续？"):
            return

        def worker():
            try:
                response = requests.post(
                    f"{self.service_base_url()}/admin/usage/clear",
                    headers=self.auth_headers(),
                    timeout=5,
                )
                response.raise_for_status()
                self.root.after(0, self.refresh_all)
            except Exception as exc:
                self.root.after(0, messagebox.showerror, "清空统计失败", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def export_tree_csv(self, tree, default_name, hidden_columns=None):
        hidden_columns = set(hidden_columns or [])
        path = filedialog.asksaveasfilename(
            title="导出 CSV",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=(("CSV 文件", "*.csv"), ("所有文件", "*.*")),
        )
        if not path:
            return
        columns = [col for col in tree["columns"] if col not in hidden_columns]
        with open(path, "w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([tree.heading(col).get("text", col) for col in columns])
            for item in tree.get_children():
                values = tree.item(item, "values")
                row = []
                for index, col in enumerate(tree["columns"]):
                    if col not in hidden_columns:
                        row.append(values[index] if index < len(values) else "")
                writer.writerow(row)
        messagebox.showinfo("导出完成", path)

    def export_summary_csv(self):
        self.export_tree_csv(self.summary_tree, "usage_summary.csv")

    def export_logs_csv(self):
        self.export_tree_csv(self.logs_tree, "usage_logs.csv", hidden_columns={"id"})

    def set_total_error(self, message):
        self.total_var.set(message)

    def refresh_logs(self):
        def worker():
            try:
                response = requests.get(
                    f"{self.service_base_url()}/admin/logs?limit=100",
                    headers=self.auth_headers(),
                    timeout=5,
                )
                response.raise_for_status()
                payload = response.json()
                self.root.after(0, self.apply_logs, payload.get("data", []))
            except Exception:
                self.root.after(0, self.logs_tree.delete, *self.logs_tree.get_children())

        threading.Thread(target=worker, daemon=True).start()

    def apply_logs(self, rows):
        self.latest_logs_by_id = {str(row.get("id", "")): row for row in rows}
        self.logs_tree.delete(*self.logs_tree.get_children())
        for row in rows:
            self.logs_tree.insert(
                "",
                tk.END,
                values=(
                    row.get("id", ""),
                    self.format_datetime(row.get("created_at", "")),
                    row.get("api_name", ""),
                    row.get("model", ""),
                    row.get("status_code", ""),
                    row.get("total_tokens", 0),
                    f"{row.get('cost', 0):.8f}",
                    row.get("currency", ""),
                    row.get("duration_ms", 0),
                    row.get("error", "") or "",
                ),
            )

    def show_selected_log_detail(self, _event=None):
        selection = self.logs_tree.selection()
        if not selection:
            return
        values = self.logs_tree.item(selection[0], "values")
        if not values:
            return
        log_id = str(values[0])
        row = self.latest_logs_by_id.get(log_id)
        if not row:
            return

        detail = tk.Toplevel(self.root)
        detail.title(f"日志详情 #{log_id}")
        detail.geometry("760x560")
        detail.columnconfigure(0, weight=1)
        detail.rowconfigure(1, weight=1)

        summary = ttk.Frame(detail, padding=10)
        summary.grid(row=0, column=0, sticky=(tk.W, tk.E))
        for index, (label, value) in enumerate(
            (
                ("时间", self.format_datetime(row.get("created_at", ""))),
                ("API", row.get("api_name", "")),
                ("模型", row.get("model", "")),
                ("状态", row.get("status_code", "")),
                ("Token", row.get("total_tokens", 0)),
                ("费用", f"{row.get('cost', 0):.8f} {row.get('currency', '')}"),
                ("耗时", f"{row.get('duration_ms', 0)} ms"),
            )
        ):
            ttk.Label(summary, text=f"{label}:").grid(row=index // 4, column=(index % 4) * 2, sticky=tk.W, padx=(0, 4), pady=3)
            ttk.Label(summary, text=str(value)).grid(row=index // 4, column=(index % 4) * 2 + 1, sticky=tk.W, padx=(0, 16), pady=3)

        text = scrolledtext.ScrolledText(detail, wrap=tk.WORD)
        text.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=10, pady=(0, 10))
        text.insert(tk.END, json.dumps(row, ensure_ascii=False, indent=2))
        text.configure(state="disabled")

    def schedule_refresh(self):
        paused = self.edit_widget is not None or time.time() < self.user_interacting_until
        if self.auto_refresh_var.get() and not paused:
            self.refresh_all()
        self.root.after(5000, self.schedule_refresh)

    def on_close(self):
        if self.process and self.process.poll() is None:
            if messagebox.askyesno("关闭", "代理服务还在运行，要一起停止吗？"):
                self.stop_server()
        self.root.destroy()

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.mainloop()


if __name__ == "__main__":
    ProxyManagerUI().run()

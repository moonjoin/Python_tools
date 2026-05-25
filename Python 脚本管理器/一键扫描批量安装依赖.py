import os
import sys
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import importlib
import re


def get_python_path():
    """获取当前 Python 解释器路径"""
    return sys.executable


def run_command(cmd, cwd=None):
    """
    统一执行命令，修复编码和路径问题
    """
    try:
        # 关键修复：
        # 1. 设置环境变量避免编码问题
        # 2. 使用 shell=False 避免路径空格问题
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=cwd,
            env=env,
            encoding="utf-8",
            errors="replace",  # 遇到无法解码的字符用替代符号
            timeout=300  # 5分钟超时
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "命令执行超时（5分钟）"
    except Exception as e:
        return -1, "", f"执行命令异常：{str(e)}"


def check_and_install_pipreqs():
    """检查并安装 pipreqs"""
    try:
        importlib.import_module("pipreqs")
        return True, "pipreqs 已安装"
    except ImportError:
        code, stdout, stderr = run_command([
            get_python_path(), "-m", "pip", "install", "pipreqs",
            "-i", "https://pypi.tuna.tsinghua.edu.cn/simple",
            "--trusted-host", "pypi.tuna.tsinghua.edu.cn"
        ])
        if code == 0:
            return True, "pipreqs 安装成功"
        else:
            return False, f"pipreqs 安装失败：\n{stderr}"


def find_pipreqs_executable():
    """
    查找 pipreqs 可执行文件路径
    优先用命令行方式，比 python -m pipreqs 更稳定
    """
    # 方法1：在 Scripts 目录下找
    scripts_dir = os.path.dirname(get_python_path())
    for name in ["pipreqs.exe", "pipreqs"]:
        path = os.path.join(scripts_dir, name)
        if os.path.exists(path):
            return path
        # 也检查 Scripts 子目录（某些安装方式）
        path2 = os.path.join(scripts_dir, "Scripts", name)
        if os.path.exists(path2):
            return path2

    # 方法2：用 pip show 找到安装位置
    code, stdout, stderr = run_command([
        get_python_path(), "-m", "pip", "show", "-f", "pipreqs"
    ])
    if code == 0 and "Location:" in stdout:
        pass  # 备用方案

    return None


def scan_with_pipreqs_module(folder):
    """
    使用 pipreqs 的 Python API 直接扫描（最稳定的方式）
    """
    try:
        from pipreqs import pipreqs

        # 获取该文件夹下所有 import
        imports = pipreqs.get_all_imports(folder)

        if not imports:
            return True, "未检测到第三方依赖（可能只用了标准库）"

        # 获取本地已安装包的信息
        local_packages = pipreqs.get_pkg_names(imports)

        # 尝试获取版本信息
        import_with_version = []
        installed = {}

        # 获取已安装包的版本
        code, stdout, stderr = run_command([
            get_python_path(), "-m", "pip", "list", "--format=columns"
        ])
        if code == 0:
            for line in stdout.strip().split("\n")[2:]:  # 跳过标题行
                parts = line.split()
                if len(parts) >= 2:
                    installed[parts[0].lower()] = parts[1]

        # 构建 requirements 列表
        requirements_lines = []
        for pkg in sorted(set(local_packages)):
            pkg_lower = pkg.lower()
            if pkg_lower in installed:
                requirements_lines.append(f"{pkg}=={installed[pkg_lower]}")
            else:
                requirements_lines.append(pkg)

        # 写入文件
        req_file = os.path.join(folder, "requirements.txt")
        content = "\n".join(requirements_lines) + "\n"
        with open(req_file, "w", encoding="utf-8") as f:
            f.write(content)

        return True, content

    except Exception as e:
        return False, f"pipreqs API 调用失败：{str(e)}"


def scan_with_ast(folder):
    """
    备用方案：用 AST 手动解析 Python 文件中的 import 语句
    当 pipreqs 完全不可用时使用
    """
    import ast
    import pkgutil

    # 获取标准库模块列表
    stdlib_modules = set(sys.stdlib_module_names) if hasattr(sys, 'stdlib_module_names') else set()
    if not stdlib_modules:
        # Python 3.9 以下的兼容方案
        stdlib_modules = {
            'abc', 'aifc', 'argparse', 'array', 'ast', 'asynchat', 'asyncio',
            'asyncore', 'atexit', 'audioop', 'base64', 'bdb', 'binascii',
            'binhex', 'bisect', 'builtins', 'bz2', 'calendar', 'cgi', 'cgitb',
            'chunk', 'cmath', 'cmd', 'code', 'codecs', 'codeop', 'collections',
            'colorsys', 'compileall', 'concurrent', 'configparser', 'contextlib',
            'contextvars', 'copy', 'copyreg', 'cProfile', 'crypt', 'csv',
            'ctypes', 'curses', 'dataclasses', 'datetime', 'dbm', 'decimal',
            'difflib', 'dis', 'distutils', 'doctest', 'email', 'encodings',
            'enum', 'errno', 'faulthandler', 'fcntl', 'filecmp', 'fileinput',
            'fnmatch', 'formatter', 'fractions', 'ftplib', 'functools', 'gc',
            'getopt', 'getpass', 'gettext', 'glob', 'grp', 'gzip', 'hashlib',
            'heapq', 'hmac', 'html', 'http', 'idlelib', 'imaplib', 'imghdr',
            'imp', 'importlib', 'inspect', 'io', 'ipaddress', 'itertools',
            'json', 'keyword', 'lib2to3', 'linecache', 'locale', 'logging',
            'lzma', 'mailbox', 'mailcap', 'marshal', 'math', 'mimetypes',
            'mmap', 'modulefinder', 'multiprocessing', 'netrc', 'nis', 'nntplib',
            'numbers', 'operator', 'optparse', 'os', 'ossaudiodev', 'parser',
            'pathlib', 'pdb', 'pickle', 'pickletools', 'pipes', 'pkgutil',
            'platform', 'plistlib', 'poplib', 'posix', 'posixpath', 'pprint',
            'profile', 'pstats', 'pty', 'pwd', 'py_compile', 'pyclbr',
            'pydoc', 'queue', 'quopri', 'random', 're', 'readline', 'reprlib',
            'resource', 'rlcompleter', 'runpy', 'sched', 'secrets', 'select',
            'selectors', 'shelve', 'shlex', 'shutil', 'signal', 'site',
            'smtpd', 'smtplib', 'sndhdr', 'socket', 'socketserver', 'spwd',
            'sqlite3', 'sre_compile', 'sre_constants', 'sre_parse', 'ssl',
            'stat', 'statistics', 'string', 'stringprep', 'struct', 'subprocess',
            'sunau', 'symtable', 'sys', 'sysconfig', 'syslog', 'tabnanny',
            'tarfile', 'telnetlib', 'tempfile', 'termios', 'test', 'textwrap',
            'threading', 'time', 'timeit', 'tkinter', 'token', 'tokenize',
            'trace', 'traceback', 'tracemalloc', 'tty', 'turtle', 'turtledemo',
            'types', 'typing', 'unicodedata', 'unittest', 'urllib', 'uu',
            'uuid', 'venv', 'warnings', 'wave', 'weakref', 'webbrowser',
            'winreg', 'winsound', 'wsgiref', 'xdrlib', 'xml', 'xmlrpc',
            'zipapp', 'zipfile', 'zipimport', 'zlib', '_thread',
        }

    # 常见的包名映射（import名 -> pip包名）
    IMPORT_TO_PKG = {
        'cv2': 'opencv-python',
        'PIL': 'Pillow',
        'sklearn': 'scikit-learn',
        'skimage': 'scikit-image',
        'yaml': 'PyYAML',
        'bs4': 'beautifulsoup4',
        'serial': 'pyserial',
        'usb': 'pyusb',
        'gi': 'PyGObject',
        'wx': 'wxPython',
        'attr': 'attrs',
        'dotenv': 'python-dotenv',
        'jose': 'python-jose',
        'magic': 'python-magic',
        'dateutil': 'python-dateutil',
        'docx': 'python-docx',
        'pptx': 'python-pptx',
        'lxml': 'lxml',
        'Crypto': 'pycryptodome',
    }

    third_party_imports = set()

    # 遍历所有 .py 文件
    for root, dirs, files in os.walk(folder):
        # 跳过隐藏目录和虚拟环境
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in
                   ('venv', 'env', '.venv', '__pycache__', 'node_modules', '.git')]

        for filename in files:
            if not filename.endswith('.py'):
                continue
            filepath = os.path.join(root, filename)
            try:
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    source = f.read()
                tree = ast.parse(source, filename=filepath)

                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top_level = alias.name.split('.')[0]
                            third_party_imports.add(top_level)
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            top_level = node.module.split('.')[0]
                            third_party_imports.add(top_level)
            except (SyntaxError, UnicodeDecodeError):
                continue

    # 过滤掉标准库和本地模块
    local_modules = set()
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in
                   ('venv', 'env', '.venv', '__pycache__')]
        for f in files:
            if f.endswith('.py'):
                local_modules.add(os.path.splitext(f)[0])
        for d in dirs:
            if os.path.exists(os.path.join(root, d, '__init__.py')):
                local_modules.add(d)

    # 筛选第三方包
    result_packages = set()
    for imp in third_party_imports:
        if imp in stdlib_modules:
            continue
        if imp in local_modules:
            continue
        if imp.startswith('_'):
            continue
        # 映射包名
        pkg_name = IMPORT_TO_PKG.get(imp, imp)
        result_packages.add(pkg_name)

    if not result_packages:
        return True, "未检测到第三方依赖"

    # 获取已安装包的版本
    installed = {}
    code, stdout, stderr = run_command([
        get_python_path(), "-m", "pip", "list", "--format=columns"
    ])
    if code == 0:
        for line in stdout.strip().split("\n")[2:]:
            parts = line.split()
            if len(parts) >= 2:
                installed[parts[0].lower()] = parts[1]

    # 写入 requirements.txt
    lines = []
    for pkg in sorted(result_packages):
        if pkg.lower() in installed:
            lines.append(f"{pkg}=={installed[pkg.lower()]}")
        else:
            lines.append(pkg)

    content = "\n".join(lines) + "\n"
    req_file = os.path.join(folder, "requirements.txt")
    with open(req_file, "w", encoding="utf-8") as f:
        f.write(content)

    return True, content


def scan_requirements(folder):
    """
    扫描依赖的主函数，依次尝试多种方案
    """
    # 方案1：使用 pipreqs Python API（最稳定）
    try:
        success, result = scan_with_pipreqs_module(folder)
        if success:
            return f"✅ [pipreqs API 扫描成功]\n{result}"
    except Exception as e:
        pass  # 继续尝试下一个方案

    # 方案2：使用 pipreqs 命令行
    pipreqs_path = find_pipreqs_executable()
    if pipreqs_path:
        code, stdout, stderr = run_command(
            [pipreqs_path, folder, "--force", "--encoding", "utf-8"]
        )
        if code == 0:
            req_file = os.path.join(folder, "requirements.txt")
            if os.path.exists(req_file):
                with open(req_file, "r", encoding="utf-8") as f:
                    content = f.read()
                return f"✅ [pipreqs 命令行扫描成功]\n{content}"

    # 方案3：使用 python -m pipreqs.pipreqs
    code, stdout, stderr = run_command(
        [get_python_path(), "-m", "pipreqs.pipreqs", folder,
         "--force", "--encoding", "utf-8"]
    )
    if code == 0:
        req_file = os.path.join(folder, "requirements.txt")
        if os.path.exists(req_file):
            with open(req_file, "r", encoding="utf-8") as f:
                content = f.read()
            return f"✅ [pipreqs 模块扫描成功]\n{content}"

    # 方案4：AST 手动解析（兜底方案）
    try:
        success, result = scan_with_ast(folder)
        if success:
            return f"✅ [AST 手动解析成功（备用方案）]\n{result}"
    except Exception as e:
        return f"❌ 所有扫描方案均失败\n最后错误：{str(e)}"

    return "❌ 扫描失败，请检查文件夹中是否有 .py 文件"


def install_requirements(folder, log_callback=None):
    """安装依赖"""
    req_file = os.path.join(folder, "requirements.txt")
    if not os.path.exists(req_file):
        return "❌ 请先扫描依赖（未找到 requirements.txt）"

    # 读取并显示要安装的包
    with open(req_file, "r", encoding="utf-8") as f:
        content = f.read().strip()

    if not content:
        return "⚠️ requirements.txt 为空，无需安装"

    output = f"📋 将要安装以下依赖：\n{content}\n\n"

    # 逐行安装，这样某个包失败不影响其他包
    lines = [line.strip() for line in content.split("\n") if line.strip() and not line.startswith("#")]

    success_count = 0
    fail_count = 0
    fail_list = []

    for i, pkg in enumerate(lines, 1):
        msg = f"[{i}/{len(lines)}] 正在安装 {pkg} ...\n"
        output += msg
        if log_callback:
            log_callback(msg)

        code, stdout, stderr = run_command([
            get_python_path(), "-m", "pip", "install", pkg,
            "-i", "https://pypi.tuna.tsinghua.edu.cn/simple",
            "--trusted-host", "pypi.tuna.tsinghua.edu.cn"
        ])

        if code == 0:
            success_count += 1
            result_msg = f"  ✅ {pkg} 安装成功\n"
        else:
            fail_count += 1
            fail_list.append(pkg)
            # 提取关键错误信息
            error_brief = stderr.strip().split('\n')[-1] if stderr.strip() else "未知错误"
            result_msg = f"  ❌ {pkg} 安装失败：{error_brief}\n"

        output += result_msg
        if log_callback:
            log_callback(result_msg)

    # 汇总
    summary = f"\n{'='*50}\n"
    summary += f"📊 安装完成：成功 {success_count} 个，失败 {fail_count} 个\n"
    if fail_list:
        summary += f"❌ 失败的包：{', '.join(fail_list)}\n"
        summary += "💡 提示：可以尝试手动安装失败的包\n"
    output += summary

    return output


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Python 依赖一键安装工具 v2.0 ✅")
        self.geometry("800x600")
        self.minsize(600, 400)
        self.folder = ""

        # 样式配置
        style = ttk.Style()
        style.configure("Title.TLabel", font=("微软雅黑", 14, "bold"))
        style.configure("Info.TLabel", font=("微软雅黑", 10))
        style.configure("Action.TButton", font=("微软雅黑", 11), padding=8)

        # ========== 顶部区域 ==========
        top_frame = ttk.Frame(self, padding=10)
        top_frame.pack(fill=tk.X)

        ttk.Label(
            top_frame,
            text="🐍 Python 依赖一键安装工具",
            style="Title.TLabel"
        ).pack()

        ttk.Label(
            top_frame,
            text="自动扫描项目中的第三方依赖并一键安装",
            style="Info.TLabel",
            foreground="gray"
        ).pack()

        # ========== Python 信息 ==========
        info_frame = ttk.LabelFrame(self, text="环境信息", padding=5)
        info_frame.pack(fill=tk.X, padx=10, pady=5)

        python_info = f"Python: {sys.version.split()[0]}  |  路径: {get_python_path()}"
        ttk.Label(info_frame, text=python_info, foreground="blue").pack(anchor="w")

        # ========== 文件夹选择 ==========
        folder_frame = ttk.LabelFrame(self, text="项目文件夹", padding=5)
        folder_frame.pack(fill=tk.X, padx=10, pady=5)

        folder_inner = ttk.Frame(folder_frame)
        folder_inner.pack(fill=tk.X)

        self.folder_label = ttk.Label(
            folder_inner,
            text="未选择文件夹，请点击右侧按钮选择 →",
            foreground="gray",
            wraplength=500
        )
        self.folder_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Button(
            folder_inner,
            text="📁 选择文件夹",
            command=self.choose_folder,
            style="Action.TButton"
        ).pack(side=tk.RIGHT, padx=5)

        # ========== 操作按钮 ==========
        btn_frame = ttk.Frame(self, padding=5)
        btn_frame.pack(fill=tk.X, padx=10)

        self.scan_btn = ttk.Button(
            btn_frame,
            text="🔍 扫描所有脚本依赖",
            command=self.do_scan,
            style="Action.TButton"
        )
        self.scan_btn.pack(side=tk.LEFT, padx=5, expand=True, fill=tk.X)

        self.install_btn = ttk.Button(
            btn_frame,
            text="📦 一键安装所有依赖",
            command=self.do_install,
            style="Action.TButton"
        )
        self.install_btn.pack(side=tk.LEFT, padx=5, expand=True, fill=tk.X)

        ttk.Button(
            btn_frame,
            text="🗑️ 清空日志",
            command=self.clear_log,
            style="Action.TButton"
        ).pack(side=tk.LEFT, padx=5)

        # ========== 日志区域 ==========
        log_frame = ttk.LabelFrame(self, text="📋 日志输出", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.log = scrolledtext.ScrolledText(
            log_frame,
            width=90,
            height=18,
            font=("Consolas", 10),
            wrap=tk.WORD
        )
        self.log.pack(fill=tk.BOTH, expand=True)

        # 初始提示
        self.log_message("欢迎使用 Python 依赖一键安装工具！\n")
        self.log_message(f"当前 Python：{sys.version}\n")
        self.log_message(f"解释器路径：{get_python_path()}\n")
        self.log_message("=" * 50 + "\n")
        self.log_message("使用步骤：\n")
        self.log_message("  1. 点击「选择文件夹」选择你的 Python 项目目录\n")
        self.log_message("  2. 点击「扫描所有脚本依赖」分析 import 语句\n")
        self.log_message("  3. 点击「一键安装所有依赖」自动安装\n")
        self.log_message("=" * 50 + "\n\n")

    def log_message(self, msg):
        """向日志区域追加消息"""
        self.log.insert(tk.END, msg)
        self.log.see(tk.END)
        self.update_idletasks()

    def clear_log(self):
        """清空日志"""
        self.log.delete(1.0, tk.END)

    def choose_folder(self):
        folder = filedialog.askdirectory(title="选择 Python 项目文件夹")
        if folder:
            self.folder = folder
            self.folder_label.config(text=folder, foreground="green")

            # 统计 .py 文件数量
            py_count = 0
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d not in
                           ('venv', 'env', '.venv', '__pycache__', '.git')]
                py_count += sum(1 for f in files if f.endswith('.py'))

            self.log_message(f"📁 已选择文件夹：{folder}\n")
            self.log_message(f"   找到 {py_count} 个 .py 文件\n\n")

    def set_buttons_state(self, state):
        """启用/禁用按钮"""
        self.scan_btn.config(state=state)
        self.install_btn.config(state=state)

    def do_scan(self):
        if not self.folder:
            messagebox.showwarning("提示", "请先选择文件夹")
            return

        if not os.path.isdir(self.folder):
            messagebox.showerror("错误", f"文件夹不存在：{self.folder}")
            return

        self.set_buttons_state("disabled")
        self.log_message("🔍 正在扫描依赖，请稍候...\n")
        self.update()

        try:
            result = scan_requirements(self.folder)
            self.log_message("=" * 50 + "\n")
            self.log_message(f"扫描结果：\n{result}\n")
            self.log_message("=" * 50 + "\n\n")

            # 检查是否生成了 requirements.txt
            req_file = os.path.join(self.folder, "requirements.txt")
            if os.path.exists(req_file):
                messagebox.showinfo("扫描完成",
                    "依赖扫描完成！\n请查看日志中的结果。\n"
                    "确认无误后点击「一键安装」。")
            else:
                messagebox.showwarning("提示", "扫描完成但未生成 requirements.txt\n请查看日志了解详情。")
        except Exception as e:
            self.log_message(f"❌ 扫描异常：{str(e)}\n")
            messagebox.showerror("错误", f"扫描过程出现异常：\n{str(e)}")
        finally:
            self.set_buttons_state("normal")

    def do_install(self):
        if not self.folder:
            messagebox.showwarning("提示", "请先选择文件夹")
            return

        req_file = os.path.join(self.folder, "requirements.txt")
        if not os.path.exists(req_file):
            messagebox.showwarning("提示",
                "未找到 requirements.txt\n请先点击「扫描所有脚本依赖」")
            return

        # 确认安装
        with open(req_file, "r", encoding="utf-8") as f:
            content = f.read().strip()

        if not content:
            messagebox.showinfo("提示", "requirements.txt 为空，无需安装")
            return

        if not messagebox.askyesno("确认安装",
                f"即将安装以下依赖：\n\n{content}\n\n是否继续？"):
            return

        self.set_buttons_state("disabled")
        self.log_message("📦 开始安装依赖...\n")
        self.update()

        try:
            result = install_requirements(
                self.folder,
                log_callback=self.log_message
            )
            self.log_message("\n" + result + "\n")
            messagebox.showinfo("完成", "依赖安装流程执行完毕！\n请查看日志了解详情。")
        except Exception as e:
            self.log_message(f"❌ 安装异常：{str(e)}\n")
            messagebox.showerror("错误", f"安装过程出现异常：\n{str(e)}")
        finally:
            self.set_buttons_state("normal")


if __name__ == "__main__":
    # 启动前检查并安装 pipreqs
    print("正在检查 pipreqs ...")
    success, msg = check_and_install_pipreqs()
    print(msg)

    if not success:
        print("⚠️ pipreqs 安装失败，将使用 AST 备用方案")

    app = App()
    app.mainloop()
import json
import queue
import threading
import tkinter as tk
from tkinter import scrolledtext, ttk

import requests


class CherryStudioTesterGUI:
    def __init__(self):
        self.window = tk.Tk()
        self.window.title("Cherry Studio API 测试工具")
        self.window.geometry("900x680")

        self.session = requests.Session()
        self.ui_queue = queue.Queue()
        self.models = []

        self.setup_styles()
        self.create_widgets()
        self.process_ui_queue()

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

    def create_widgets(self):
        main_frame = ttk.Frame(self.window, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(4, weight=1)

        title_label = ttk.Label(
            main_frame,
            text="Cherry Studio API 测试工具",
            font=("Arial", 16, "bold"),
        )
        title_label.grid(row=0, column=0, pady=(0, 16))

        config_frame = ttk.LabelFrame(main_frame, text="API 配置", padding="10")
        config_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        config_frame.columnconfigure(1, weight=1)

        ttk.Label(config_frame, text="服务器地址:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.url_var = tk.StringVar(value="http://127.0.0.1:23333")
        self.url_entry = ttk.Entry(config_frame, textvariable=self.url_var, width=60)
        self.url_entry.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), padx=(5, 0), pady=5)

        ttk.Label(config_frame, text="API 密钥:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.api_key_var = tk.StringVar()
        self.api_key_entry = ttk.Entry(config_frame, textvariable=self.api_key_var, show="*", width=60)
        self.api_key_entry.grid(row=1, column=1, sticky=(tk.W, tk.E), padx=(5, 0), pady=5)

        self.show_password_var = tk.BooleanVar(value=False)
        self.show_password_btn = ttk.Checkbutton(
            config_frame,
            text="显示",
            variable=self.show_password_var,
            command=self.toggle_password_visibility,
        )
        self.show_password_btn.grid(row=1, column=2, padx=(10, 0), pady=5)

        ttk.Label(config_frame, text="测试模型:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.model_var = tk.StringVar()
        self.model_combo = ttk.Combobox(config_frame, textvariable=self.model_var, values=[], state="normal", width=60)
        self.model_combo.grid(row=2, column=1, columnspan=2, sticky=(tk.W, tk.E), padx=(5, 0), pady=5)

        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=2, column=0, pady=(5, 10))

        self.test_health_btn = ttk.Button(button_frame, text="测试接口", command=self.test_health)
        self.test_health_btn.grid(row=0, column=0, padx=5)

        self.get_models_btn = ttk.Button(button_frame, text="获取全部模型", command=self.get_models)
        self.get_models_btn.grid(row=0, column=1, padx=5)

        self.test_chat_btn = ttk.Button(button_frame, text="用选中模型测试", command=self.test_chat)
        self.test_chat_btn.grid(row=0, column=2, padx=5)

        self.run_all_btn = ttk.Button(button_frame, text="运行所有测试", command=self.run_all_tests)
        self.run_all_btn.grid(row=0, column=3, padx=5)

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(main_frame, variable=self.progress_var, maximum=100, mode="determinate")
        self.progress_bar.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=(0, 10))

        result_frame = ttk.LabelFrame(main_frame, text="测试结果", padding="10")
        result_frame.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)

        self.result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD, width=100, height=24)
        self.result_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(main_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.grid(row=5, column=0, sticky=(tk.W, tk.E))

    def process_ui_queue(self):
        while True:
            try:
                func, args = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            func(*args)
        self.window.after(80, self.process_ui_queue)

    def ui(self, func, *args):
        self.ui_queue.put((func, args))

    def toggle_password_visibility(self):
        self.api_key_entry.config(show="" if self.show_password_var.get() else "*")

    def _set_status(self, message):
        self.status_var.set(message)

    def set_status(self, message):
        self.ui(self._set_status, message)

    def _update_progress(self, value):
        self.progress_var.set(value)

    def update_progress(self, value):
        self.ui(self._update_progress, value)

    def _log_result(self, message, color):
        self.result_text.insert(tk.END, message + "\n")
        if color in ("green", "red", "blue"):
            self.result_text.tag_add(color, "end-2l", "end-1l")
        self.result_text.see(tk.END)

    def log_result(self, message, color="black"):
        self.ui(self._log_result, message, color)

    def _clear_results(self):
        self.result_text.delete(1.0, tk.END)

    def clear_results(self):
        self.ui(self._clear_results)

    def _set_models(self, models):
        self.models = models
        self.model_combo["values"] = models
        if models and not self.model_var.get().strip():
            self.model_var.set(models[0])

    def set_models(self, models):
        self.ui(self._set_models, models)

    def start_worker(self, target):
        thread = threading.Thread(target=target, daemon=True)
        thread.start()

    def read_config(self):
        url = self.url_var.get().strip()
        if not url:
            raise ValueError("请先输入服务器地址")
        headers = {"Content-Type": "application/json"}
        api_key = self.api_key_var.get().strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return url.rstrip("/"), headers

    def request_json(self, method, base_url, headers, path, **kwargs):
        url = f"{base_url}{path}"
        response = self.session.request(method, url, headers=headers, timeout=kwargs.pop("timeout", 15), **kwargs)
        text = response.text
        try:
            data = response.json() if text else None
        except json.JSONDecodeError:
            data = None
        return url, response, data

    def parse_models(self, payload):
        raw_models = []
        if isinstance(payload, dict):
            raw_models = payload.get("data") or payload.get("models") or []
        elif isinstance(payload, list):
            raw_models = payload

        model_ids = []
        for item in raw_models:
            if isinstance(item, str):
                model_id = item
            elif isinstance(item, dict):
                model_id = item.get("id") or item.get("name") or item.get("model")
            else:
                model_id = None
            if model_id and model_id not in model_ids:
                model_ids.append(model_id)
        return model_ids

    def fetch_models(self, base_url, headers):
        url, response, data = self.request_json("GET", base_url, headers, "/v1/models", timeout=10)
        if response.status_code != 200:
            raise RuntimeError(f"获取模型失败，状态码 {response.status_code}，响应: {response.text}")
        models = self.parse_models(data)
        if not models:
            raise RuntimeError(f"接口返回成功，但没有解析到模型名。原始响应: {json.dumps(data, ensure_ascii=False)}")
        return url, data, models

    def test_health(self):
        self.clear_results()
        self.update_progress(10)
        self.set_status("正在测试接口...")
        try:
            base_url, headers = self.read_config()
        except Exception as exc:
            self.log_result(f"配置错误: {exc}", "red")
            self.update_progress(100)
            self.set_status("配置错误")
            return

        def worker():
            try:
                self.log_result("开始测试 API 接口...")

                try:
                    url, response, data = self.request_json("GET", base_url, headers, "/health", timeout=5)
                    self.log_result(f"/health: {url}")
                    if response.status_code == 200:
                        self.log_result("health 接口可用", "green")
                        self.log_result(f"响应: {response.text}")
                        self.update_progress(100)
                        return
                    self.log_result(f"health 不可用，状态码: {response.status_code}", "blue")
                except requests.RequestException as exc:
                    self.log_result(f"health 不可用: {exc}", "blue")

                self.update_progress(45)
                models_url, _, models = self.fetch_models(base_url, headers)
                self.log_result(f"/v1/models: {models_url}")
                self.log_result(f"OpenAI 兼容模型接口可用，模型数: {len(models)}", "green")
                self.set_models(models)
            except requests.exceptions.ConnectionError:
                self.log_result("连接失败：无法连接到服务器。检查 Cherry Studio 是否运行、端口是否正确。", "red")
            except requests.exceptions.Timeout:
                self.log_result("请求超时：服务可能启动了，但没有及时响应。", "red")
            except Exception as exc:
                self.log_result(f"测试失败: {exc}", "red")
            finally:
                self.update_progress(100)
                self.set_status("接口测试完成")

        self.start_worker(worker)

    def get_models(self):
        self.clear_results()
        self.update_progress(10)
        self.set_status("正在获取全部模型...")
        try:
            base_url, headers = self.read_config()
        except Exception as exc:
            self.log_result(f"配置错误: {exc}", "red")
            self.update_progress(100)
            self.set_status("配置错误")
            return

        def worker():
            try:
                self.log_result("开始请求 /v1/models...")
                url, data, models = self.fetch_models(base_url, headers)
                self.set_models(models)
                self.update_progress(70)

                self.log_result(f"请求地址: {url}")
                self.log_result(f"获取成功，模型总数: {len(models)}", "green")
                self.log_result("")
                for index, model_id in enumerate(models, 1):
                    self.log_result(f"{index}. {model_id}")

                self.log_result("")
                self.log_result("原始响应:")
                self.log_result(json.dumps(data, ensure_ascii=False, indent=2))
            except requests.exceptions.ConnectionError:
                self.log_result("连接失败：无法连接到服务器。", "red")
            except requests.exceptions.Timeout:
                self.log_result("请求超时。", "red")
            except Exception as exc:
                self.log_result(f"获取模型失败: {exc}", "red")
            finally:
                self.update_progress(100)
                self.set_status("模型获取完成")

        self.start_worker(worker)

    def test_chat(self):
        self.clear_results()
        self.update_progress(10)
        self.set_status("正在测试聊天...")
        try:
            base_url, headers = self.read_config()
            selected_model = self.model_var.get().strip()
        except Exception as exc:
            self.log_result(f"配置错误: {exc}", "red")
            self.update_progress(100)
            self.set_status("配置错误")
            return

        def worker():
            try:
                model_name = selected_model
                if not model_name:
                    self.log_result("未选择模型，先自动获取模型列表...")
                    _, _, models = self.fetch_models(base_url, headers)
                    self.set_models(models)
                    model_name = models[0]

                chat_path = "/v1/chat/completions"
                payload = {
                    "model": model_name,
                    "messages": [{"role": "user", "content": "用一句话回答：你当前模型名是什么？"}],
                    "max_tokens": 80,
                    "temperature": 0.2,
                }

                self.log_result(f"使用模型: {model_name}")
                self.log_result(f"请求路径: {chat_path}")
                self.log_result("发送聊天测试请求...")

                url, response, data = self.request_json("POST", base_url, headers, chat_path, json=payload, timeout=30)
                self.update_progress(75)
                self.log_result(f"请求地址: {url}")

                if response.status_code == 200:
                    self.log_result("聊天测试成功", "green")
                    reply = ""
                    if isinstance(data, dict):
                        choices = data.get("choices") or []
                        if choices:
                            message = choices[0].get("message") or {}
                            reply = message.get("content") or choices[0].get("text") or ""
                    if reply:
                        self.log_result("")
                        self.log_result(f"模型回复: {reply}")
                    usage = data.get("usage") if isinstance(data, dict) else None
                    if usage:
                        self.log_result("")
                        self.log_result("用量统计:")
                        self.log_result(f"输入 token: {usage.get('prompt_tokens', 0)}")
                        self.log_result(f"输出 token: {usage.get('completion_tokens', 0)}")
                        self.log_result(f"总 token: {usage.get('total_tokens', 0)}")
                    return

                self.log_result(f"聊天测试失败，状态码: {response.status_code}", "red")
                self.log_result(f"响应: {response.text}")
            except requests.exceptions.ConnectionError:
                self.log_result("连接失败：无法连接到服务器。", "red")
            except requests.exceptions.Timeout:
                self.log_result("请求超时：模型可能正在加载或响应太慢。", "red")
            except Exception as exc:
                self.log_result(f"聊天测试失败: {exc}", "red")
            finally:
                self.update_progress(100)
                self.set_status("聊天测试完成")

        self.start_worker(worker)

    def run_all_tests(self):
        self.clear_results()
        self.update_progress(0)
        self.set_status("正在运行所有测试...")
        try:
            base_url, headers = self.read_config()
            selected_model = self.model_var.get().strip()
        except Exception as exc:
            self.log_result(f"配置错误: {exc}", "red")
            self.update_progress(100)
            self.set_status("配置错误")
            return

        def worker():
            try:
                self.log_result("开始运行所有测试...")

                self.update_progress(15)
                try:
                    url, data, models = self.fetch_models(base_url, headers)
                    self.set_models(models)
                    self.log_result(f"模型接口正常: {url}", "green")
                    self.log_result(f"模型总数: {len(models)}")
                    for index, model_id in enumerate(models, 1):
                        self.log_result(f"{index}. {model_id}")
                except Exception as exc:
                    self.log_result(f"模型接口测试失败: {exc}", "red")
                    return

                self.update_progress(55)
                model_name = selected_model or models[0]
                payload = {
                    "model": model_name,
                    "messages": [{"role": "user", "content": "请只回复 OK"}],
                    "max_tokens": 20,
                    "temperature": 0,
                }
                url, response, data = self.request_json("POST", base_url, headers, "/v1/chat/completions", json=payload, timeout=30)
                self.log_result("")
                self.log_result(f"聊天接口: {url}")
                self.log_result(f"测试模型: {model_name}")

                if response.status_code == 200:
                    self.log_result("聊天接口正常", "green")
                    usage = data.get("usage") if isinstance(data, dict) else None
                    if usage:
                        self.log_result(
                            f"用量: prompt={usage.get('prompt_tokens', 0)}, "
                            f"completion={usage.get('completion_tokens', 0)}, "
                            f"total={usage.get('total_tokens', 0)}"
                        )
                else:
                    self.log_result(f"聊天接口失败，状态码: {response.status_code}", "red")
                    self.log_result(response.text)
            except requests.exceptions.ConnectionError:
                self.log_result("连接失败：无法连接到服务器。", "red")
            except requests.exceptions.Timeout:
                self.log_result("请求超时。", "red")
            except Exception as exc:
                self.log_result(f"运行失败: {exc}", "red")
            finally:
                self.update_progress(100)
                self.set_status("所有测试完成")

        self.start_worker(worker)

    def run(self):
        self.result_text.tag_config("green", foreground="green")
        self.result_text.tag_config("red", foreground="red")
        self.result_text.tag_config("blue", foreground="blue")

        self.log_result("核心用法:")
        self.log_result("1. 先点“获取全部模型”")
        self.log_result("2. 在“测试模型”里选择或手动输入模型名")
        self.log_result("3. 点“用选中模型测试”")
        self.log_result("")
        self.log_result("默认地址: http://127.0.0.1:23333")
        self.log_result("如果 Cherry Studio 没开认证，API 密钥可以留空")

        self.window.mainloop()


if __name__ == "__main__":
    try:
        app = CherryStudioTesterGUI()
        app.run()
    except Exception as e:
        print(f"程序启动失败: {e}")
        print("请确保已安装必要的库: pip install requests")

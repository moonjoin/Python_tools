# Cherry Studio API 代理

## 核心结论

这个代理服务会挡在 Cherry Studio API 前面：

```text
你的客户端 -> 本代理 http://127.0.0.1:8000 -> Cherry Studio http://127.0.0.1:23333
```

你以后给外部工具填代理地址和代理 Key，不直接暴露 Cherry Studio。

## 怎么启动

推荐直接双击：

```text
start_proxy_ui.bat
```

这个会打开管理 UI，可以启动/停止代理、看统计、看最近日志。
UI 打开后会默认自动启动代理服务。

UI 里的“模型管理”页可以做：

- 从 Cherry Studio 拉取全部模型
- 设置对外模型名，例如把 `deepseek-chat` 包装成 `my-deepseek`
- 设置实际转发到哪个 Cherry 模型
- 给每个模型单独设置输入价、输出价、币种
- 导入价格表 CSV，按模型名批量更新输入/输出价格
- 编辑后自动保存，重启代理生效

UI 里的“MCP”页可以做：

- 列出 Cherry Studio 配置的 MCP 服务
- 查看 server_id、命令、参数、是否禁用
- 对选中的 MCP 发送 initialize 测试请求

只启动后台服务：

```powershell
python proxy_server.py
```

如果你的系统没有 `python` 命令，可以用 Codex 自带 Python：

```powershell
& "C:\Users\yinmengjiao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" proxy_server.py
```

## 客户端怎么填

- Base URL: `http://127.0.0.1:8000/v1`
- API Key: `sk-local-test`

## 已支持

- `GET /v1/models`
- `POST /v1/chat/completions`
- `POST /v1/messages`
- `POST /{provider_id}/v1/messages`
- `POST /v1/images/generations`
- `POST /v1/images/edits`
- `POST /v1/images/variations`
- `POST /v1/responses`
- `GET /v1/knowledge-bases`
- `GET /v1/knowledge-bases/{id}`
- `POST /v1/knowledge-bases/search`
- `GET /v1/mcps`
- `GET /v1/mcps/{server_id}`
- `POST /v1/mcps/{server_id}/mcp`
- `GET /health`
- `GET /admin/usage`
- `GET /admin/logs?limit=50`
- `POST /admin/shutdown`

如果 Cherry Studio 不支持 `/v1/images/generations`，代理会自动尝试改走 `/v1/chat/completions`，并把返回里的图片 URL、Markdown 图片或 base64 图片整理成 OpenAI 图片接口格式。

## 配置文件

配置在 `proxy_config.json`。

如果 Cherry Studio 开了认证，把 Cherry Studio 原始 key 填这里：

```json
"upstream_api_key": "你的 Cherry Studio API Key"
```

外部客户端不要用这个 key，只用下面你自己发的代理 key。

### 发自己的 API Key

```json
"proxy_api_keys": {
  "sk-local-test": {
    "name": "local-test",
    "enabled": true,
    "admin": true
  },
  "sk-user-a": {
    "name": "user-a",
    "enabled": true,
    "admin": false
  }
}
```

### 配模型价格

单位是每 1M token 的价格。
每个模型都可以有自己的币种，不需要全局统一。
管理 UI 的“模型管理”页可直接导入 CSV 价格表，表头支持 `模型`、`输入 ($/1M)`、`输出 ($/1M)`，只更新已匹配到的模型。

```json
"pricing": {
  "currency": "USD",
  "default": {
    "currency": "USD",
    "input_per_1m": 0,
    "output_per_1m": 0
  },
  "models": {
    "my-deepseek": {
      "currency": "CNY",
      "input_per_1m": 1,
      "output_per_1m": 2
    },
    "gpt-4o-mini": {
      "currency": "USD",
      "input_per_1m": 0.15,
      "output_per_1m": 0.6
    }
  }
}
```

### 自定义转发模型名

```json
"model_aliases": {
  "my-deepseek": "deepseek-chat"
}
```

客户端请求 `my-deepseek`，代理实际转发给 Cherry Studio 的 `deepseek-chat`。

## 日志在哪里

日志数据库是：

```text
proxy_usage.db
```

表名是：

```text
request_logs
```

会记录：

- 哪个 API Key
- API 名称
- 模型名
- 输入 token
- 输出 token
- 总 token
- 估算金额
- 请求耗时
- 状态码

也可以直接请求：

```powershell
Invoke-WebRequest `
  -Uri "http://127.0.0.1:8000/admin/logs?limit=20" `
  -Headers @{ Authorization = "Bearer sk-local-test" }
```

## 注意

流式请求 `stream=true` 可以转发，但很多上游不会在流式响应里返回完整 `usage`。这种情况下日志里 token 和金额可能是 0。

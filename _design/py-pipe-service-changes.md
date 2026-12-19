# Python 端命名管道服务修改文档

状态：待确认。范围：外部 Python 服务。Bun 客户端与测试运行器不在本文范围。

## 1. 目标

- 持有模型进程和 `LayaClient`。
- 提供命名管道 `\\.\pipe\hla-local-decision-model`。
- 把逐行 JSON 请求转成 `LayaClient.route(text, context)` 调用，并逐行返回现有结果对象。
- 进程生命周期由外部管理器负责；Bun 只负责连接和通信。

## 2. 改动范围

- 复用 `_design/laya/laya_client.py`，不修改其协议和接口。
- 复用 `_design/laya/route_v3.py`，不修改模型入口。
- 新增一个外部 Python 服务脚本；脚本路径和文件名待确认。
- Python 服务使用自己的本机配置和默认值；不读取 Bun 的 `hla.config.json`。

## 3. 配置

Python 服务只使用自己的本机配置，不读取 Bun 的 `hla.config.json`。配置文件字段覆盖硬编码默认值；没有默认值的字段必须由配置提供。

Python 侧字段：

```json
{
  "layaRoot": "C:\\path\\to\\laya-lab",
  "pipeName": "hla-local-decision-model",
  "modelStartupTimeoutMs": 120000,
  "modelRequestTimeoutMs": 10000
}
```

- `layaRoot`：本机 laya-lab 路径，必须包含 `.gpu/Scripts/python.exe` 和 `route_v3.py`。
- `layaRoot` 没有默认值，必须由 Python 本机配置提供；缺失或无效时初始化报错并以非零码退出，不创建模型进程和管道。
- `pipeName`：默认 `hla-local-decision-model`；必须与 Bun 侧使用的管道名一致，但两边分别配置。
- `modelStartupTimeoutMs`：默认 `120000`；等待模型就绪的超时。
- `modelRequestTimeoutMs`：默认 `10000`；单次模型输出等待超时。
- 两个模型超时从毫秒换算成秒后传给 `LayaClient`。
- 管道完整路径由 `\\.\pipe\` 加 `pipeName` 组成。
- 没有 Python 本机配置文件时，有默认值的字段使用硬编码默认值；由于 `layaRoot` 没有默认值，初始化报错并强制要求提供 Python 本机配置文件。
- JSON 非法、字段类型错误或值非法：写入标准错误并以非零码退出；不创建模型进程和管道。
- 缺少 `pywin32`：写入标准错误并以非零码退出。
- TODO: 确定 Python 侧本机配置文件的名称/路径。

## 4. 启动顺序

1. 加载并校验配置。
2. 创建 `LayaClient`，等待模型就绪。
3. 模型就绪后创建命名管道并等待连接。
4. 管道可连接即表示服务就绪。
5. 模型启动失败：`LayaClient` 自行清理，服务写入错误并以非零码退出。

## 5. 命名管道实现

- 使用 `pywin32`。
- 用 `win32pipe.CreateNamedPipe` 创建双工、字节模式、阻塞、单实例管道。
- 用 `win32pipe.ConnectNamedPipe` 等待一个客户端。
- 用 `win32file.ReadFile`、`win32file.WriteFile` 读写字节。
- 同一时刻只服务一个连接、一个未完成请求；不实现多客户端排队。
- 客户端断开后关闭当前管道实例，重新创建并等待下一个连接；模型保持运行。
- 日志只写标准错误，标准输出不承载业务内容。

## 6. 协议

- UTF-8，按 `\n` 分行；缓冲区处理一行分多次读到的情况。
- 客户端每个请求一行 JSON：

```json
{"text":"你觉得呢？","context":"用户正在考虑辞职创业。"}
```

- `text` 必须是非空字符串；`context` 可省略，存在时必须是字符串。
- 空行、非法 JSON、字段缺失或类型错误：记录日志，断开当前连接，不返回结果；服务继续等待下一个连接。
- 对每条有效请求调用 `LayaClient.route(text, context)`。
- 成功时把返回对象原样序列化成一行 JSON 写回；不新增、不删除字段，不新增请求编号。
- 同一连接严格串行：上一行响应写完后才处理下一行请求。

## 7. 错误处理

- 请求格式错误：断开当前连接，模型和服务保持可用。
- `LayaClient.route` 抛出异常，包括模型超时、进程退出、返回协议错误：
  - 不发送伪造结果，不把失败当成 `invoke_slow: false`。
  - 记录错误，关闭服务和 `LayaClient`，以非零码退出。
  - 由外部管理器决定是否重新拉起服务。
- 写响应时客户端已断开：丢弃本次响应，关闭当前连接，继续等待下一个客户端；不退出服务。
- 正常退出路径关闭管道句柄并调用 `LayaClient.close()`，由它停止模型子进程。

## 8. 验收

- 配置无效或缺少 `pywin32` 时，启动立即失败且错误可读。
- 服务开始监听管道前，模型已经就绪。
- 单个请求返回一行合法结果对象，字段与 `LayaClient.route` 一致。
- 同一连接连续发送多条请求，按顺序得到对应响应。
- 客户端断开后重连，模型仍可用并能继续返回结果。
- 发送非法请求只断开当前连接，服务可接受下一次连接。
- 模型调用异常时服务非零退出，不返回 `invoke_slow: false`。
- 服务正常退出后，模型子进程结束。

## 9. 暂不包含

- 多客户端并发、请求编号、自动重试、错误 JSON。
- 管道权限定制、访问认证。
- 非 Windows 传输。
- Bun 侧 `HlaDecisionModelClient`、测试运行器和结果报告。

## 10. 待确认

- Python 服务脚本的路径和文件名。
- Python 侧本机配置文件的名称/路径。
- 本机 `layaRoot` 的实际值。

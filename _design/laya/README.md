# Laya V3 本地分流接口

适用范围为 route_v3.cmd 交互模式，使用本项目自定义分类头和规则。--test 仅用于评测。examples.json 是六次实际输出组成的数组，线上接收时每行一个对象。

## TypeScript / Bun 接入

见 [Windows 命名管道启动及联调](PIPE.md)。下文描述 Python 内部的直接调用方式。

## 调用方式

使用常驻进程，工作目录为 laya-lab。管道调用建议直接启动 .gpu\Scripts\python.exe -X utf8 -u route_v3.py。标准输入和输出采用 UTF-8。先读取并跳过以“已就绪”开头的提示行。输入一行非空纯文本并刷新，读取一行 JSON。实际换行会拆成多条请求。空行无结果，/exit 退出。上下文可在同一行传入，例如“上下文： 上轮在讨论搬家。 用户： 你觉得呢？”。每次调用独立，程序不维护对话历史。

## 返回值

以 invoke_slow 布尔值决定是否建议进入慢循环。true 请求进一步处理，false 交由快循环处理。输出中不包含正文、对话历史、生成回复或工具执行授权。

|路径|invoke_slow|route_source|score|ms|reason|
|---|---|---|---|---|---|
|模型|分数大于等于零为 true|model|有限数值，非概率|毫秒|缺省|
|明确指定模式|true 或 false|explicit_mode|null|毫秒|缺省|
|简单原样重复|false|literal_repeat|null|毫秒|缺省|
|超过 128 token|true|缺省|缺省|缺省|超过128 token，转慢循环|

交互模式先检查规则，未命中时才检查长度。长度由分词器计算，含规范化前缀及特殊标记。ms 不含进程启动、模型加载或调用方排队。模型异常、进程退出或超时没有约定的错误 JSON，调用方应单独处理，不能把缺失字段当成 false。严格校验单条结果可使用同目录 Draft-07 Schema。

## 建议的快慢循环通信协议（尚未内置）

由快循环控制器为每条请求生成 request_id，维护 conversation_id 和 context_version。每个子进程建议串行收发，防止多个会话错配。只有在仲裁决定进入慢循环后才发送任务。下例的 route 是原始分流结果，其他字段由控制器填写。若用上下文版本定位历史，慢循环须能读取相同版本的共享工作空间。

```json
{
  "type": "slow.request",
  "request_id": "r42",
  "conversation_id": "c7",
  "context_version": 12,
  "text": "调用慢循环给我写一封信",
  "route": {"invoke_slow":true,"route_source":"explicit_mode","score":null,"ms":0.193}
}
```

慢循环回传同样的三个关联字段。快循环核对任务仍有效、上下文未过期，再决定是否展示结果。结果事件不再当作新用户消息送入分流器。

```json
{
  "type": "slow.result",
  "request_id": "r42",
  "conversation_id": "c7",
  "context_version": 12,
  "status": "completed",
  "reply": "这封信准备写给谁？你希望对方读完后了解什么？"
}
```

## Python 客户端（已实测）

客户端仅依赖 Python 3.9+ 标准库。模型进程使用 laya-lab 自带的 .gpu 环境。压缩包不包含模型、环境或服务端。Windows 本机 PowerShell 中可运行以下命令，其他机器请换成部署目录。

```powershell
cd C:\Users\FoOcean\Downloads\laya-lab\v3-contract
py -3 -X utf8 laya_client.py "C:\Users\FoOcean\Downloads\laya-lab"
```

把 laya_client.py 放在调用方项目中。每个应用实例创建一次客户端，在循环内重复调用。text 是当前用户原文，context 是可选背景字符串，不用自己拼接角色前缀。客户端将多行折叠为一行，原始文本请另存用于实际回答。示例中的 request_id 等由调用方管理。

```python
from laya_client import LayaClient

with LayaClient(r"C:\Users\FoOcean\Downloads\laya-lab") as client:
    result = client.route("早上好呀。")
    result = client.route("你觉得呢？", context="用户正在考虑辞职创业，担心家庭开支。")
    print(result["invoke_slow"])
```

route 为同步阻塞调用，同一实例串行收发。在异步程序中使用 await asyncio.to_thread(client.route, text, context)。默认等待就绪 120 秒、等待单次输出 10 秒。进程退出、协议异常或读取超时后，重新创建客户端。不能将通信失败视为快循环判断。

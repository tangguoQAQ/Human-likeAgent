# Windows 命名管道接入

数据流为 Bun → HlaDecisionModelClient → Python 命名管道服务 → LayaClient → V3 常驻进程。外部管理器启动 Python，HlaRuntime 仅负责连接和关闭客户端。部署协议见 [设计文档](../py-pipe-service-changes.md)。

## 本机安装

以下 PowerShell 命令在仓库根目录运行。需要 Windows、支持 BF16 和 CUDA Graph 的 NVIDIA 显卡、Python 和 Bun。已有完整 laya-lab 的开发者只需安装服务环境并配置绝对路径。

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pywin32
Copy-Item _design/laya/pipe.example.json _design/laya/pipe.local.json
~~~

修改本机配置中的 layaRoot。相对路径以配置文件所在目录为基准。默认示例 "." 使用仓库中的模型代码。现有安装可填写 "C:/path/to/laya-lab"。Python 不读取 hla.config.json。两个进程独立配置同名的 pipeName，均不填写管道前缀。

新机器使用仓库的模型代码时，还要在 _design/laya 下准备 .gpu 和 weights。请先按 [PyTorch 安装指引](https://pytorch.org/get-started/locally/) 在 .gpu 中安装适合显卡驱动的 CUDA 版 PyTorch，再安装其余包。本地验证使用 Python 3.13、torch 2.12.1+cu130、transformers 5.16.1、laya 0.6.0。

~~~powershell
Push-Location _design/laya
py -3.13 -m venv .gpu
# 在此用 .\.gpu\Scripts\python.exe -m pip 安装 CUDA 版 torch
.\.gpu\Scripts\python.exe -m pip install laya==0.6.0 transformers==5.16.1 numpy huggingface_hub
.\.gpu\Scripts\python.exe -c "import torch; assert torch.cuda.is_available()"
.\.gpu\Scripts\python.exe download_weights.py
Pop-Location
~~~

下载脚本固定 [Laya 多语言基础模型](https://huggingface.co/convaiinnovations/laya-multilingual) 的修订版本。权重、虚拟环境和本机配置不进 Git。自定义分类头 encoder_head_v3.npz 已包含，推理无需重训。encoder_head_v2.npz 仅用于对照。train_v3.py 会用合成训练集覆盖 V3 分类头，请在独立副本中运行。

## 运行

~~~powershell
.\.venv\Scripts\python.exe -X utf8 _design/laya/pipe_service.py
~~~

可在脚本后指定配置文件路径。模型加载完成后才创建管道。服务只向 stderr 写日志。单客户端，连接保持期间不要启动第二个客户端。另开终端做传输检查，两个检查依次运行。

~~~powershell
bun _design/laya/pipe-smoke.ts
.\.venv\Scripts\python.exe _design/laya/pipe_check.py
~~~

两个检查均可追加自定义管道名。它们只验证传输链路。完整 MVP 准确率测试仍需通过 HlaRuntime 的 chatSensor 入口。

## 在 Bun 中使用

~~~ts
import { HlaDecisionModelClient } from "./_design/laya/HlaDecisionModelClient";
const client = new HlaDecisionModelClient("hla-local-decision-model", 12000);
await client.connect();
try {
  const decision = await client.route("你觉得呢？", "用户正在考虑辞职创业。");
  console.log(decision.invoke_slow);
} finally {
  client.close();
}
~~~

正式接入时在运行时初始化阶段连接，整个会话复用同一实例，停机时关闭。一次只允许一个请求。连接、超时或协议错误后丢弃实例，交由上层处理。客户端不自行重试，不启动模型。模型异常时服务非零退出，由外部管理器决定是否重启。

请求和响应均为 UTF-8 JSON 行，以 LF 结束。请求仅传 text 和可选的 context，响应遵循 [现有 Schema](route_v3.schema.json)。只有 invoke_slow 总是存在。测试数据中的编号和标签留在调用方。

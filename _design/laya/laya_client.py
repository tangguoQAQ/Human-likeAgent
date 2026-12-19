"""Python 3.9+ client for the existing Windows Laya V3 worker."""
import json
import subprocess
import threading
from pathlib import Path
from queue import Queue, Empty

class LayaClient:
    def __init__(self, root=None, startup_timeout=120, timeout=10):
        root = Path(root or Path(__file__).resolve().parent.parent).resolve()
        self.timeout = timeout
        self.lock = threading.Lock()
        self.lines = Queue()
        self.proc = subprocess.Popen(
            [str(root / ".gpu/Scripts/python.exe"), "-X", "utf8", "-u", "route_v3.py"],
            cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1)
        threading.Thread(target=self._pump, daemon=True).start()
        try:
            if not self._read(startup_timeout).startswith("已就绪"):
                raise RuntimeError("V3 启动信息异常，请检查运行环境")
        except BaseException:
            self.close()
            raise

    def _pump(self):
        try:
            for line in self.proc.stdout:
                self.lines.put(line)
        finally:
            self.lines.put(None)

    def _read(self, timeout):
        try:
            line = self.lines.get(timeout=timeout)
        except Empty as e:
            raise TimeoutError("V3 输出等待超时") from e
        if line is None:
            raise RuntimeError("V3 进程已断开")
        return line

    @staticmethod
    def _line(s):
        if not isinstance(s, str):
            raise TypeError("text 和 context 必须为字符串")
        return " ".join(s.splitlines()).strip()

    def route(self, text, context=""):
        text, context = self._line(text), self._line(context)
        if not text:
            raise ValueError("消息不能为空")
        line = ("上下文： " + context + " " if context else "") + "用户： " + text
        with self.lock:
            if self.proc.poll() is not None:
                raise RuntimeError("请重新创建 LayaClient")
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
                result = json.loads(self._read(self.timeout))
                if not isinstance(result, dict) or type(result.get("invoke_slow")) is not bool:
                    raise ValueError("V3 输出缺少布尔型 invoke_slow")
                return result
            except BaseException:
                self._stop()
                raise

    def _stop(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write("/exit\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
                self.proc.wait()
        self.proc.stdin.close()

    def close(self):
        with self.lock:
            self._stop()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

if __name__ == "__main__":
    import sys
    with LayaClient(sys.argv[1] if len(sys.argv)>1 else None) as client:
        for text, context in [
            ("早上好呀。", ""),
            ("你觉得呢？", "用户正在考虑辞职创业，\n担心家庭开支。"),
            ("调用慢循环给我写一封信", ""),
            ("用快循环回答你好", ""),
        ]:
            print(json.dumps(client.route(text, context), ensure_ascii=False))

import { Socket } from "node:net";
import { Buffer } from "node:buffer";

export type Decision =
  | { invoke_slow: boolean; route_source: "model"; score: number; ms: number }
  | { invoke_slow: boolean; route_source: "explicit_mode"; score: null; ms: number }
  | { invoke_slow: false; route_source: "literal_repeat"; score: null; ms: number }
  | { invoke_slow: true; route_source?: never; score?: never; ms?: never; reason: "超过128 token，转慢循环" };

function decode(bytes: Buffer): Decision {
  const x = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  if (typeof x?.invoke_slow === "boolean") {
    const count = Object.keys(x).length;
    if (count === 2 && x.invoke_slow && x.reason === "超过128 token，转慢循环") return x;
    if (count === 4 && Number.isFinite(x.ms) && x.ms >= 0) {
      if (x.route_source === "model" && Number.isFinite(x.score)
          && (x.score >= 0) === x.invoke_slow) return x;
      if (x.score === null && (x.route_source === "explicit_mode" ||
          (x.route_source === "literal_repeat" && !x.invoke_slow))) return x;
    }
  }
  throw new Error("Invalid Laya response");
}

export class HlaDecisionModelClient {
  private socket = new Socket();
  private state: "new" | "connecting" | "ready" | "closed" = "new";
  private pending?: (err?: Error, result?: Decision) => void;
  private buffer = Buffer.alloc(0);

  constructor(private pipeName = "hla-local-decision-model",
              private clientResponseTimeoutMs = 12000) {
    if (!pipeName.trim() || /[\\/\0]/.test(pipeName)) throw new Error("Invalid pipeName");
    if (!Number.isInteger(clientResponseTimeoutMs) || clientResponseTimeoutMs <= 0 ||
        clientResponseTimeoutMs > 2147483647) throw new Error("Invalid timeout");
    this.socket.on("error", err => this.stop(err));
    this.socket.on("close", () => this.close());
    this.socket.on("end", () => this.close());
    this.socket.on("data", (chunk: Buffer) => {
      try {
        if (!this.pending || this.state !== "ready") throw new Error("Unexpected pipe data");
        this.buffer = Buffer.concat([this.buffer, chunk]);
        const end = this.buffer.indexOf(10);
        if (end < 0) return;
        if (end !== this.buffer.length - 1) throw new Error("Extra pipe data");
        const result = decode(this.buffer.subarray(0, end));
        this.buffer = Buffer.alloc(0);
        this.pending(undefined, result);
      } catch (err) {
        this.stop(err as Error);
      }
    });
  }

  private wait(start: () => void): Promise<Decision | undefined> {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.stop(new Error("Laya pipe timeout")),
                               this.clientResponseTimeoutMs);
      this.pending = (err, result) => {
        clearTimeout(timer);
        this.pending = undefined;
        if (err) reject(err);
        else resolve(result);
      };
      try { start(); } catch (err) { this.stop(err as Error); }
    });
  }

  async connect(): Promise<void> {
    if (this.state !== "new") throw new Error("Create a fresh client to reconnect");
    this.state = "connecting";
    await this.wait(() => {
      this.socket.connect("\\\\.\\pipe\\" + this.pipeName, () => {
        if (this.state !== "connecting") return;
        this.state = "ready";
        this.pending?.();
      });
    });
  }

  async route(text: string, context = ""): Promise<Decision> {
    if (this.state !== "ready" || this.pending) throw new Error("Laya client busy or disconnected");
    if (typeof text !== "string" || !text.trim() || typeof context !== "string")
      throw new TypeError("Expected nonempty text and optional string context");
    const result = await this.wait(() => {
      this.socket.write(JSON.stringify({ text, context }) + "\n");
    });
    if (!result) throw new Error("Missing decision");
    return result;
  }

  private stop(err: Error) {
    if (this.state === "closed") return;
    this.state = "closed";
    this.pending?.(err);
    this.socket.destroy();
  }

  close(): void { this.stop(new Error("Laya pipe disconnected")); }
}

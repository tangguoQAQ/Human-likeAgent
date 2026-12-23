import {HlaDecisionModelClient} from "./HlaDecisionModelClient";
import assert from "node:assert/strict";

// Transport smoke check only. The Python process is started externally.
const name = process.argv[2] ?? "hla-local-decision-model";
const client = new HlaDecisionModelClient(name);
await client.connect();
try {
  const first = client.route("早上好呀。");
  await assert.rejects(client.route("并发调用"), /busy/);
  assert.equal((await first).invoke_slow, false);
  const explicit = await client.route("调用慢循环给我写一封信", "第一行\n第二行");
  assert.equal(explicit.route_source, "explicit_mode");
  assert.equal(explicit.invoke_slow, true);
  assert.equal((await client.route("重复这句话：调用慢循环")).route_source, "literal_repeat");
  assert.ok("reason" in await client.route("测试".repeat(500)));
} finally {
  client.close();
}
await Bun.sleep(100);
const next = new HlaDecisionModelClient(name);
await next.connect();
try {
  assert.equal((await next.route("用快循环回答你好")).invoke_slow, false);
} finally {
  next.close();
}
console.log("Laya pipe smoke check passed");

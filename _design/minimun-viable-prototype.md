# Minimum Viable Prototype

HLA = Human-like Agent.

## Core Goal
- Get the agent running.
- Handle one ChatPerception at a time.
- **Make an accurate binary decision for a single ChatPerception.**
- Return to IDLE after the decision result.

## Basic Flow
- Sensors -> Push -> `PerceptionStream` -> Pop -> Fast Loop.
- `PerceptionStream` is a time-ordered, strict FIFO stream.
- Sensors push perceptions into `PerceptionStream`.
- **Pop policy: strict FIFO.**
- Pop the earliest pushed remaining perception.
- Never drop, merge, or reorder perceptions.
- When the stream is empty, Fast Loop stays IDLE and waits.
- Fast Loop: IDLE -> Pop -> EVALUATING -> decision result -> IDLE.
- Pop one perception when Fast Loop is IDLE.
- Evaluate one perception per cycle.
- Backlog management is out of MVP scope; FIFO remains the rule.
- Stop after producing the decision result.
- TODO: execute simple reflex.
- TODO: implement the slow loop.
- TODO: policies after evaluation.

## Fast Loop
- **`FastLoop` is a separate class implementing a finite state machine.**
- States: `IDLE`, `EVALUATING`.
- `IDLE`: actively waits for and pops one perception from `PerceptionStream`.
- `EVALUATING`: evaluates one perception, emits the result, then returns to `IDLE`.
- **State transitions are driven by the loop, not by tests.**
- `HlaRuntime` exposes `readonly fastLoop: FastLoop`.
- `FastLoop.__nextDecision(): Promise<DecisionResult>` is test-only; the `__` prefix marks it as a debug interface.
- `__nextDecision()` resolves after the result is produced and the loop returns to `IDLE`.
- At most one `__nextDecision()` call may be pending; a concurrent call is rejected.
- A pending `__nextDecision()` rejects when `stop()` is called.
- Each `HlaRuntime` instance supports one `start()`; after `stop()` or a failed `start()` it cannot start again.
- `stop()` is idempotent.
- Evaluation failures reject the promise and are never converted to `invoke_slow: false`.

## Perception and Action
- **`HlaRuntime` has modular perception inputs and modular action outputs.**
- Each perception input has a sensor that collects its perception data and pushes it to `PerceptionStream`.
- Sensors are the only producers into `PerceptionStream`; Fast Loop is the only consumer.
- **MVP perception: `ChatPerception`, for user messages.**
- `ChatPerception` carries `text` and `context`; `context` defaults to `""`.
- **MVP sensor: `ChatPerceptionSensor`.**
- TODO: `AudioPerception`, `VisionPerception`, and other environment perceptions.
- **MVP does not implement action outputs.**
- TODO: define modular action outputs and their interface.

## Perception Interfaces
- `PerceptionStream<P>`: `push(perception)`, `pop()`, `close()`.
- `PerceptionSensor<P>`: `start(stream)`, `stop()`.
- `ChatPerceptionSensor`: `start(stream)`, `stop()`, `receive(text, context?)`.
- `receive` converts one user message to `ChatPerception` and pushes it synchronously to the stream.
- Sensors actively push; the stream never pulls.
- `push` appends and never drops, merges, or reorders.
- `pop` waits when empty and removes the earliest pushed remaining perception.
- `close` rejects pending and future pops; Fast Loop treats it as normal shutdown.
- TODO: connect a production chat transport.

## Main Runtime Interface
- `HlaRuntime` owns config, logger, `HlaDecisionModelClient`, `PerceptionStream`, `ChatPerceptionSensor`, and `FastLoop`.
- `start()` reads `hla.config.json` if present, once; missing file or missing fields use hardcoded defaults. It connects the client and starts the stream, sensor, and Fast Loop.
- `stop()` stops the sensor, closes the stream, waits for Fast Loop, and closes the client.
- `chatSensor.receive(text, context?)` is the public MVP perception input.
- `HlaRuntime` exposes `readonly fastLoop` and `readonly mainLogger`.
- `fastLoop.__nextDecision(): Promise<DecisionResult>` is the test-only debug interface.
- At most one `__nextDecision()` call may be pending.
- `DecisionResult` keeps `invoke_slow` and optional diagnostic fields `route_source`, `score`, `ms`, `reason`.
- **Test order: call `fastLoop.__nextDecision()`, call `chatSensor.receive(...)`, await the result.**
- **Each `receive` must be preceded by a registered wait.**
- A produced result or run error is held until the next registered wait.
- Concrete interface reference: `_design/api/index.html`.

## Decision
- **Decision = one call to the system one model.**
- **Binary result: simple reflex or escalate to the slow loop.**
- Wrap the model call in `HlaDecisionModelClient`.
- Skip execution of either outcome in MVP.

## Client Interface
- Implementation and tests use **TypeScript on Bun**.
- Tests use Bun's built-in test runner.
- Keep batch execution and summary in a small reusable layer.
- `HlaDecisionModelClient` mirrors `LayaClient`.
- `HlaRuntime` reads `hla.config.json` if present, once during initialization.
- Missing file or missing fields use hardcoded Bun defaults.
- Initialization passes `pipeName` and `clientResponseTimeoutMs` to the client.
- The client does no config file I/O.
- `clientResponseTimeoutMs` bounds connection setup and each response wait.
- `connect()` establishes the connection and resolves when ready.
- `HlaRuntime` calls `connect()` during initialization.
- `HlaRuntime` closes the client when it shuts down.
- `HlaRuntime` owns the client lifecycle.
- `route(text, context = "")` returns a `Promise` of the existing result object.
- `invoke_slow` is the boolean decision. `route_source`, `score`, `ms`, and `reason` stay available for diagnosis.
- `close()` closes the connection only.
- One instance serves one connection.
- After `close()` or any connection, timeout, or protocol error, discard the instance.
- Reconnect with a new instance.
- **Depend only on the named pipe `\\.\pipe\hla-local-decision-model` and its line protocol.**
- **Do not manage or inspect the model process or the Python side.**
- Handle the line protocol in TypeScript.
- Use UTF-8 JSON lines. Requests carry `text` and optional `context`. Responses are the existing result object.
- One request at a time per connection.
- One `route` in flight per client. Reject concurrent calls.
- Keep transport details inside `HlaDecisionModelClient`.
- TODO: replace the named pipe with a network API.
- Do not treat connection, timeout, or protocol failures as `invoke_slow: false`.

## Accuracy
- **Test target: the HLA MVP, not `HlaDecisionModelClient` alone.**
- Tests run `chatSensor.receive` -> push -> `PerceptionStream` -> pop -> Fast Loop -> decision result -> IDLE.
- Tests enter through `HlaRuntime.chatSensor`; they observe results through `HlaRuntime.fastLoop.__nextDecision()`.
- Tests do not call `HlaDecisionModelClient.route` directly.
- Test set: `_design/laya/cases.json`.
- Each case provides `text`, `context`, and `expected.invoke_slow`.
- Compare the runtime decision result's `invoke_slow` with `expected.invoke_slow`.
- **Primary metric: decision accuracy.**
- **Full-set accuracy threshold: 90%.**
- **Smoke accuracy threshold: 70%.**
- Keep both thresholds as constants in the test code, not in config.
- Full run uses all cases.
- Smoke run uses cases with `smoke: true`.
- Both runs use the same stop and accuracy rules.
- Fail on any connection, timeout, or protocol error.
- Fail when accuracy is below the applicable threshold.
- Wrong decisions do not fail individually.
- Stop the batch on a run error.
- Mark remaining cases unexecuted.
- **Accuracy = correct / (correct + wrong).**
- Report run errors and unexecuted cases separately.
- Run the full case set in one `bun test` test.
- Run the smoke subset in a separate `bun test` file.
- **Default `bun test` runs the smoke suite.**
- The full suite is opt-in via an explicit file path.
- Use a Bun-discovered suffix for the smoke file.
- Use a non-discovered suffix for the full file.
- Print a readable batch report.
- **Console text only.**
- Report language: English. Field names stay unchanged.
- Show summary first, then only mismatches and run errors.
- Each mismatch shows expected, actual, and diagnostic fields.
- Do not list correct cases.

## Logging
- **Logger: `consola`.**
- Categorized loggers share one level and one output setup.
- Output: stdout and `logs/latest.log`.
- File output has no ANSI colors.
- Line format: level, logger name, message.
- Levels: `DEBUG`, `INFO`, `WARN`, `ERROR`.
- Fixed level `INFO`; no log level config field in MVP.
- **Startup:** first logger initialization archives an existing `latest.log` to a startup-timestamped file, then creates an empty `latest.log`.
- **Archive filename: `YYYYMMDD-HHMMSS-SSS.log`.**
- **`logHistoryLimit`: default `10`; positive integer.**
- Delete the oldest archives beyond the limit.
- Runtime components and the test runner both write through categorized loggers.
- Categories: `HlaRuntime`, `FastLoop`, `HlaDecisionModelClient`, `test`.
- **Derive categories from `HlaRuntime.mainLogger` with `withTag(name)`.**
- TODO: define the exact lifecycle events written at `INFO`.

## Configuration
- **`hla.config.json` is optional and Bun-only.**
- Root file: `hla.config.json`.
- Bun reads only `pipeName`, `casesPath`, `clientResponseTimeoutMs`, and `logHistoryLimit`.
- Config fields override hardcoded defaults.
- All four Bun fields have defaults, so `hla.config.json` is optional on the Bun side.
- A field without a default must be provided by config; missing it fails initialization.
- Invalid JSON, wrong types, invalid values, or unknown fields fail initialization.
- Python and model settings are external; Python uses its own config.
- Bun interacts with Python only through the named pipe.
- Config reference: `_design/hla-config.md`.

## Documentation
- **Single self-contained HTML file: `_design/api/index.html`.**
- **All interface data, CSS, and renderer JavaScript are inline.**
- **Edit only the inline JSON block with id `api-data`.**
- No Bun, generator, build step, external assets, CDN, or dependency.
- The inline browser script validates the JSON and renders the page on load.
- Invalid JSON or schema errors replace the page with a readable error panel.
- Flow and non-interface notes stay in this design document; Bun config lives in `_design/hla-config.md`.
- Overview is grouped HTML cards linking to detail anchors, plus a key-relations list.
- No SVG diagram or Mermaid.
- Detail declarations, members, notes, and examples render from the same inline JSON.
- Inline syntax highlighting for overview previews, member signatures, declarations, and examples; no external highlighter.
- **Do not edit the inline CSS, renderer JavaScript, or rendered DOM by hand.**
- Allowed type kinds: `interface`, `class`.
- Allowed member kinds: `field`, `method`, `constructor`.
- Allowed note kinds: `info`, `warning`, `todo`.
- Inline formatting in JSON text: backticks for `code`, double asterisks for **bold**.

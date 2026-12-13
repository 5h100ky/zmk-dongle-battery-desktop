import assert from "node:assert/strict";
import test from "node:test";

import "../web/protocol.js";

const {
  decodeFields,
  Deframer,
  encodeFields,
  frame,
  StudioClient,
} = globalThis.ZmkBatteryProtocol;

test("frames and deframes data containing escaped control bytes", () => {
  const input = Uint8Array.of(0x00, 0xab, 0xac, 0xad, 0x7f);
  const encoded = frame(input);
  const deframer = new Deframer();

  assert.deepEqual(deframer.feed(encoded.slice(0, 3)), []);
  assert.deepEqual(deframer.feed(encoded.slice(3)), [input]);
});

test("protobuf fields round-trip integers, bytes, and repeated fields", () => {
  const encoded = encodeFields([
    [1, 513],
    [2, Uint8Array.of(0xab, 0xac, 0xad)],
    [3, Uint8Array.of(7)],
    [3, Uint8Array.of(8)],
  ]);
  const decoded = decodeFields(encoded);

  assert.deepEqual(decoded.get(1), [513]);
  assert.deepEqual(decoded.get(2), [Uint8Array.of(0xab, 0xac, 0xad)]);
  assert.deepEqual(decoded.get(3), [Uint8Array.of(7), Uint8Array.of(8)]);
});

test("rejects malformed protobuf fields", () => {
  assert.throws(() => decodeFields(Uint8Array.of(0x0a, 0x02, 0x01)));
  assert.throws(() => decodeFields(Uint8Array.of(0x0e)));
});

test("reads battery history notifications from both sources", async () => {
  const subsystemIndex = 7;
  const subsystem = encodeFields([
    [1, subsystemIndex],
    [2, new TextEncoder().encode("zmk__battery_history")],
  ]);
  let controller;
  const port = {
    readable: new ReadableStream({ start(value) { controller = value; } }),
    writable: new WritableStream({
      write(packet) {
        const [requestFrame] = new Deframer().feed(packet);
        const request = decodeFields(requestFrame);
        const requestId = request.get(1)[0];
        const custom = decodeFields(request.get(100)[0]);
        let responsePayload;
        if (custom.has(1)) {
          responsePayload = encodeFields([[1, encodeFields([[1, subsystem]])]]);
        } else {
          const call = decodeFields(custom.get(2)[0]);
          assert.equal(call.get(1)[0], subsystemIndex);
          assert.deepEqual(call.get(2)[0], Uint8Array.of(0x0a, 0x00));
          responsePayload = encodeFields([[2, new Uint8Array()]]);
          for (const [source, level] of [[1, 83], [2, 91]]) {
            const entry = encodeFields([[1, 123], [2, level]]);
            const history = encodeFields([[1, source], [2, entry], [5, 4]]);
            const note = encodeFields([
              [1, subsystemIndex],
              [2, encodeFields([[1, history]])],
            ]);
            const notification = encodeFields([
              [2, encodeFields([[100, encodeFields([[1, note]])]])],
            ]);
            controller.enqueue(frame(notification));
          }
        }
        const reply = encodeFields([
          [1, requestId],
          [100, responsePayload],
        ]);
        controller.enqueue(frame(encodeFields([[1, reply]])));
      },
    }),
  };
  const client = new StudioClient(port);

  try {
    const levels = await client.readHistory();
    assert.deepEqual(levels.get(1), { index: 4, level: 83, timestamp: 123 });
    assert.deepEqual(levels.get(2), { index: 4, level: 91, timestamp: 123 });
  } finally {
    await client.close();
  }
});

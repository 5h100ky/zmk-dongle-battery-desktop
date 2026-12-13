const SOF = 0xab;
const ESC = 0xac;
const EOF = 0xad;
const REQ_ID = 1;
const SUB_META = 2;
const SUB_CUSTOM = 100;
const RES_REQUEST_RESPONSE = 1;
const RES_NOTIFICATION = 2;
const CUSTOM_LIST = 1;
const CUSTOM_CALL = 2;
const META_ERRORS = [
  "generic error",
  "unlock required",
  "rpc not found",
  "decode failed",
  "encode failed",
];

function frame(data) {
  const result = [SOF];
  for (const byte of data) {
    if (byte === SOF || byte === ESC || byte === EOF) result.push(ESC);
    result.push(byte);
  }
  result.push(EOF);
  return Uint8Array.from(result);
}

class Deframer {
  buffer = [];
  inside = false;
  escaped = false;

  feed(data) {
    const messages = [];
    for (const byte of data) {
      if (!this.inside) {
        if (byte === SOF) {
          this.inside = true;
          this.buffer = [];
        }
      } else if (this.escaped) {
        this.buffer.push(byte);
        this.escaped = false;
      } else if (byte === ESC) {
        this.escaped = true;
      } else if (byte === EOF) {
        messages.push(Uint8Array.from(this.buffer));
        this.inside = false;
      } else {
        this.buffer.push(byte);
      }
    }
    return messages;
  }
}

function encodeFields(fields) {
  const result = [];
  for (const [field, value] of fields) {
    if (typeof value === "number") {
      if (!value) continue;
      appendVarint(result, field * 8);
      appendVarint(result, value);
    } else {
      appendVarint(result, field * 8 + 2);
      appendVarint(result, value.length);
      result.push(...value);
    }
  }
  return Uint8Array.from(result);
}

function appendVarint(target, number) {
  if (!Number.isSafeInteger(number) || number < 0) {
    throw new Error("Invalid protobuf integer");
  }
  while (number > 0x7f) {
    target.push((number & 0x7f) | 0x80);
    number = Math.floor(number / 128);
  }
  target.push(number);
}

function decodeFields(data) {
  const fields = new Map();
  let offset = 0;
  const readVarint = () => {
    let value = 0;
    let multiplier = 1;
    while (offset < data.length) {
      const byte = data[offset++];
      value += (byte & 0x7f) * multiplier;
      if (byte < 0x80) {
        if (!Number.isSafeInteger(value)) throw new Error("Protobuf integer is too large");
        return value;
      }
      multiplier *= 128;
      if (multiplier > Number.MAX_SAFE_INTEGER) break;
    }
    throw new Error("Invalid or truncated protobuf varint");
  };

  while (offset < data.length) {
    const key = readVarint();
    const field = Math.floor(key / 8);
    const wireType = key & 7;
    if (!field) throw new Error("Invalid protobuf field number");
    let value;
    if (wireType === 0) {
      value = readVarint();
    } else if (wireType === 2) {
      const length = readVarint();
      const end = offset + length;
      if (end > data.length) throw new Error("Truncated protobuf field");
      value = data.slice(offset, end);
      offset = end;
    } else if (wireType === 5 || wireType === 1) {
      const length = wireType === 5 ? 4 : 8;
      const end = offset + length;
      if (end > data.length) throw new Error("Truncated fixed-width protobuf field");
      value = data.slice(offset, end);
      offset = end;
    } else {
      throw new Error(`Unsupported protobuf wire type ${wireType}`);
    }
    const values = fields.get(field) ?? [];
    values.push(value);
    fields.set(field, values);
  }
  return fields;
}

function first(fields, field, fallback = undefined) {
  return fields.get(field)?.[0] ?? fallback;
}

function asBytes(value) {
  if (!(value instanceof Uint8Array)) throw new Error("Unexpected protobuf field type");
  return value;
}

function asInt(value, fallback = 0) {
  if (value === undefined) return fallback;
  if (typeof value !== "number") throw new Error("Unexpected protobuf field type");
  return value;
}

class StudioClient {
  constructor(port) {
    this.reader = port.readable.getReader();
    this.writer = port.writable.getWriter();
    this.deframer = new Deframer();
    this.requestId = 0;
    this.pending = new Map();
    this.notifications = [];
    this.readTask = this.readLoop();
  }

  async readLoop() {
    try {
      while (true) {
        const { value, done } = await this.reader.read();
        if (done) return;
        for (const raw of this.deframer.feed(value)) this.receive(decodeFields(raw));
      }
    } catch (error) {
      for (const request of this.pending.values()) {
        clearTimeout(request.timer);
        request.reject(error);
      }
      this.pending.clear();
    }
  }

  receive(response) {
    if (response.has(RES_NOTIFICATION)) {
      const notification = decodeFields(asBytes(first(response, RES_NOTIFICATION)));
      const custom = first(notification, SUB_CUSTOM);
      if (custom !== undefined) {
        const note = first(decodeFields(asBytes(custom)), 1);
        if (note !== undefined) this.notifications.push(decodeFields(asBytes(note)));
      }
      return;
    }
    if (!response.has(RES_REQUEST_RESPONSE)) return;
    const reply = decodeFields(asBytes(first(response, RES_REQUEST_RESPONSE)));
    const requestId = asInt(first(reply, REQ_ID));
    const request = this.pending.get(requestId);
    if (!request) return;
    clearTimeout(request.timer);
    this.pending.delete(requestId);
    if (reply.has(SUB_META)) {
      const meta = decodeFields(asBytes(first(reply, SUB_META)));
      const code = asInt(first(meta, 2));
      request.reject(new Error(`Dongle error: ${META_ERRORS[code] ?? `error ${code}`}`));
      return;
    }
    request.resolve(decodeFields(asBytes(first(reply, SUB_CUSTOM, new Uint8Array()))));
  }

  async call(customRequest, timeout = 5000) {
    const requestId = ++this.requestId;
    const payload = encodeFields([
      [REQ_ID, requestId],
      [SUB_CUSTOM, customRequest],
    ]);
    const response = new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(requestId);
        reject(new Error(`No reply to request ${requestId}`));
      }, timeout);
      this.pending.set(requestId, { resolve, reject, timer });
    });
    try {
      await this.writer.write(frame(payload));
    } catch (error) {
      const request = this.pending.get(requestId);
      if (request) clearTimeout(request.timer);
      this.pending.delete(requestId);
      throw error;
    }
    return response;
  }

  async waitForQuietNotifications(start, quietPeriod = 1500, timeout = 8000) {
    const deadline = Date.now() + timeout;
    let lastSeen = Date.now();
    let count = start;
    while (Date.now() < deadline && Date.now() - lastSeen < quietPeriod) {
      await new Promise((resolve) => setTimeout(resolve, 50));
      if (this.notifications.length > count) {
        count = this.notifications.length;
        lastSeen = Date.now();
      }
    }
    return this.notifications.slice(start);
  }

  async readHistory() {
    const response = await this.call(encodeFields([[CUSTOM_LIST, new Uint8Array()]]));
    const listing = decodeFields(asBytes(first(response, CUSTOM_LIST, new Uint8Array())));
    let subsystemIndex;
    for (const raw of listing.get(1) ?? []) {
      const subsystem = decodeFields(asBytes(raw));
      const name = new TextDecoder().decode(asBytes(first(subsystem, 2, new Uint8Array())));
      if (name === "zmk__battery_history") {
        subsystemIndex = asInt(first(subsystem, 1));
        break;
      }
    }
    if (subsystemIndex === undefined) {
      throw new Error("Battery history is not enabled in the dongle firmware");
    }

    const notificationStart = this.notifications.length;
    const customCall = encodeFields([[1, subsystemIndex], [2, Uint8Array.of(0x0a, 0x00)]]);
    const callResponse = await this.call(
      encodeFields([[CUSTOM_CALL, customCall]]),
    );
    const rawCall = first(callResponse, CUSTOM_CALL);
    if (rawCall !== undefined) {
      const payload = first(decodeFields(asBytes(rawCall)), 2);
      if (payload !== undefined) {
        const error = first(decodeFields(asBytes(payload)), 1);
        if (error !== undefined) {
          const message = new TextDecoder().decode(
            asBytes(first(decodeFields(asBytes(error)), 1, new Uint8Array())),
          );
          throw new Error(`Battery history request failed: ${message || "unknown error"}`);
        }
      }
    }

    const fresh = await this.waitForQuietNotifications(notificationStart);
    const latest = new Map();
    for (const note of fresh) {
      if (asInt(first(note, 1)) !== subsystemIndex) continue;
      const history = decodeFields(
        asBytes(first(decodeFields(asBytes(first(note, 2))), 1, new Uint8Array())),
      );
      const source = asInt(first(history, 1));
      const entryRaw = first(history, 2);
      if (entryRaw === undefined) continue;
      const entry = decodeFields(asBytes(entryRaw));
      const index = asInt(first(history, 5));
      if (!latest.has(source) || index >= latest.get(source).index) {
        latest.set(source, {
          index,
          level: asInt(first(entry, 2)),
          timestamp: asInt(first(entry, 1)),
        });
      }
    }
    return latest;
  }

  async close() {
    await this.reader.cancel().catch(() => {});
    await this.readTask;
    this.reader.releaseLock();
    this.writer.releaseLock();
  }
}

async function readBatteryLevels(client, attempts = 5) {
  const latest = new Map();
  const errors = [];
  for (let attempt = 0; attempt < attempts; attempt++) {
    try {
      for (const [source, entry] of await client.readHistory()) {
        if ([1, 2].includes(source) && (!latest.has(source) || entry.index > latest.get(source).index)) {
          latest.set(source, entry);
        }
      }
      if (latest.has(1) && latest.has(2)) return latest;
    } catch (error) {
      errors.push(error.message);
      if (error.message.includes("Battery history is not enabled")) throw error;
    }
  }
  if (latest.size) return latest;
  throw new Error(errors.at(-1) ?? "No battery history was received from the keyboard halves");
}

globalThis.ZmkBatteryProtocol = {
  Deframer,
  StudioClient,
  decodeFields,
  encodeFields,
  frame,
  readBatteryLevels,
};

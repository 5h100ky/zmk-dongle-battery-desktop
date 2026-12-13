import assert from "node:assert/strict";
import test from "node:test";

import "../web/refresh.js";

const { maxRefreshInterval, refreshIntervalMilliseconds } = globalThis.ZmkBatteryRefresh;

test("converts minute and hour refresh intervals to milliseconds", () => {
  assert.equal(refreshIntervalMilliseconds(1, "minutes"), 60_000);
  assert.equal(refreshIntervalMilliseconds(2, "hours"), 7_200_000);
});

test("supports the configured maximum refresh intervals", () => {
  assert.equal(maxRefreshInterval("minutes"), 10_080);
  assert.equal(maxRefreshInterval("hours"), 596);
  assert.equal(refreshIntervalMilliseconds(596, "hours"), 2_145_600_000);
});

test("rejects invalid refresh intervals and units", () => {
  assert.throws(() => refreshIntervalMilliseconds(0, "minutes"), RangeError);
  assert.throws(() => refreshIntervalMilliseconds(1.5, "hours"), RangeError);
  assert.throws(() => refreshIntervalMilliseconds(597, "hours"), RangeError);
  assert.throws(() => maxRefreshInterval("seconds"), RangeError);
});

import assert from "node:assert/strict";
import test from "node:test";
import { consumeSseBuffer } from "./sse.ts";

test("parses citation and token events and keeps a partial tail", () => {
  const raw =
    'event: citation\ndata: {"id":1}\n\n' +
    'event: token\ndata: {"text":"Hello"}\n\n' +
    "event: token\ndata: {\"tex";
  const { events, rest } = consumeSseBuffer(raw);
  assert.equal(events.length, 2);
  assert.equal(events[0].event, "citation");
  assert.equal(events[1].event, "token");
  assert.match(rest, /tex$/);
});

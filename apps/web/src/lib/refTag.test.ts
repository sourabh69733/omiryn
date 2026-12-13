import assert from "node:assert/strict";
import test from "node:test";
import { captureRefTag, cleanRefTag, refMetadata, storedRefTag } from "./refTag";

function memoryStorage(initial: Record<string, string> = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => void values.set(key, value),
    values,
  };
}

test("only short tags of letters, digits, dash and underscore are kept", () => {
  assert.equal(cleanRefTag("reddit-pune_1"), "reddit-pune_1");
  assert.equal(cleanRefTag("  blind  "), "blind");
  assert.equal(cleanRefTag("a".repeat(32)), "a".repeat(32));
  assert.equal(cleanRefTag("a".repeat(33)), null);
  assert.equal(cleanRefTag(""), null);
  assert.equal(cleanRefTag("has space"), null);
  assert.equal(cleanRefTag("<script>"), null);
  assert.equal(cleanRefTag("me@mail.com"), null);
  assert.equal(cleanRefTag("पुणे"), null);
  assert.equal(cleanRefTag(42), null);
  assert.equal(cleanRefTag(null), null);
});

test("the first valid tag is kept and a later link does not replace it", () => {
  const storage = memoryStorage();
  assert.equal(captureRefTag("?ref=wa-group", storage), "wa-group");
  assert.equal(captureRefTag("?ref=linkedin", storage), "wa-group");
  assert.equal(storedRefTag(storage), "wa-group");
  assert.deepEqual(refMetadata(storage), { ref: "wa-group" });
});

test("a bad tag is dropped and nothing is stored", () => {
  const storage = memoryStorage();
  assert.equal(captureRefTag("?ref=%3Cbad%3E", storage), null);
  assert.equal(captureRefTag("?utm_source=x", storage), null);
  assert.equal(storage.values.size, 0);
  assert.deepEqual(refMetadata(storage), {});
});

test("a bad stored value is ignored", () => {
  const storage = memoryStorage({ "omiryn.ref": "bad value!" });
  assert.equal(storedRefTag(storage), null);
  assert.equal(captureRefTag("?ref=reddit", storage), "reddit");
});

test("no storage means no tag and no error", () => {
  assert.equal(captureRefTag("?ref=reddit", null), null);
  assert.deepEqual(refMetadata(null), {});
});

import assert from "node:assert/strict";
import test from "node:test";
import { canonicalMemoryEvidenceHref, canonicalMemoryValueText, feelsRightHint, groupCanonicalMemories, memoryLabel, memoryRepeatsLabel, memoryValueLines, notTrueNote, oldMemoryNote, partitionCanonicalMemories } from "./memoryPresentation";

test("groups canonical memories by their actual cognitive kind", () => {
  const sections = groupCanonicalMemories([
    { id: "1", kind: "semantic", key: "home.city", value: "Pune" },
    { id: "2", kind: "episodic", key: "trip.goa", value: "Visited Goa" },
    { id: "3", kind: "relationship", key: "relationship.riya", value: "Trusts Riya" },
    { id: "4", kind: "procedural", key: "conversation.style", value: "One question at a time" }
  ]);

  assert.deepEqual(
    sections.map((section) => [section.id, section.memories.map((memory) => memory.id)]),
    [
      ["semantic", ["1"]],
      ["episodic", ["2"]],
      ["relationship", ["3"]],
      ["procedural", ["4"]]
    ]
  );
});

test("omits empty canonical-memory sections", () => {
  const sections = groupCanonicalMemories([
    { id: "1", kind: "relationship", key: "relationship.riya", value: "Trusts Riya" }
  ]);

  assert.deepEqual(sections.map((section) => section.id), ["relationship"]);
});


test("renders structured memory values as readable text", () => {
  assert.equal(
    canonicalMemoryValueText({ name: "Omiryn", role: "builder" }),
    "name: Omiryn · role: builder"
  );
});


test("links canonical evidence to its exact conversation message", () => {
  assert.equal(
    canonicalMemoryEvidenceHref(
      { conversation_id: "conversation-1", message_index: 4 },
      "https://omiryn.test"
    ),
    "https://omiryn.test/?conversation_id=conversation-1#message-4"
  );
});

test("replaced and ended memories leave the current list", () => {
  const now = new Date("2026-10-06T10:00:00Z");
  const groups = partitionCanonicalMemories(
    [
      { id: "old", kind: "semantic", key: "location", value: "Bangalore", status: "superseded" },
      { id: "new", kind: "semantic", key: "location", value: "Jaipur", status: "active", supersedes_memory_id: "old", created_at: "2026-10-03T10:00:00Z" },
      { id: "trip", kind: "episodic", key: "trip", value: "Wedding in Jaipur", status: "active", valid_until: "2026-10-05T00:00:00Z" },
      { id: "no", kind: "semantic", key: "diet", value: "Vegan", status: "retracted" }
    ],
    now
  );

  assert.deepEqual(groups.active.map((memory) => memory.id), ["new"]);
  assert.deepEqual(groups.old.map((memory) => memory.id), ["old", "trip"]);
  assert.deepEqual(groups.rejected.map((memory) => memory.id), ["no"]);
});

test("an old memory says what replaced it, or when it ended", () => {
  const all = [
    { id: "old", kind: "semantic" as const, key: "location", value: "Bangalore", status: "superseded" },
    { id: "new", kind: "semantic" as const, key: "location", value: "Jaipur", supersedes_memory_id: "old", created_at: "2026-10-03T10:00:00Z" },
    { id: "trip", kind: "episodic" as const, key: "trip", value: "Wedding", valid_until: "2026-10-05T00:00:00Z" }
  ];

  assert.equal(oldMemoryNote(all[0], all), "Replaced by Jaipur on 3 Oct");
  assert.equal(oldMemoryNote(all[2], all), "Ended on 5 Oct");
});

test("an archived focus moves to old memories with when it was last mentioned", () => {
  const focus = { id: "f", kind: "semantic" as const, key: "study", value: "Transformers", status: "active", focus_state: "archived" as const, last_mentioned_at: "2026-09-01T10:00:00Z" };
  const fading = { id: "g", kind: "semantic" as const, key: "gym", value: "Marathon training", status: "active", focus_state: "fading" as const };
  const groups = partitionCanonicalMemories([focus, fading]);
  assert.deepEqual(groups.old.map((memory) => memory.id), ["f"]);
  assert.deepEqual(groups.active.map((memory) => memory.id), ["g"]);
  assert.equal(oldMemoryNote(focus, [focus]), "Not mentioned since 1 Sept");
});

test("memory keys read as plain labels", () => {
  assert.equal(memoryLabel("study_topic_current"), "Study topic (current)");
  assert.equal(memoryLabel("harry_potter_movies"), "Harry potter movies");
  assert.equal(memoryLabel("location"), "Location");
});

test("structured memory values become one short line per part", () => {
  assert.deepEqual(memoryValueLines({ likes: "Harry Potter movies", favorite_parts: "last two movies" }), [
    "Likes: Harry Potter movies",
    "Favorite parts: last two movies",
  ]);
  assert.deepEqual(memoryValueLines(["chai", "coffee"]), ["chai, coffee"]);
  assert.deepEqual(memoryValueLines("Jaipur"), ["Jaipur"]);
  assert.deepEqual(memoryValueLines(null), []);
});

test("says how a memory repeats", () => {
  assert.equal(memoryRepeatsLabel("yearly:03-12"), "Every year");
  assert.equal(memoryRepeatsLabel("monthly:5"), "Every month");
  assert.equal(memoryRepeatsLabel("weekly:tue,thu"), "Every Tue, Thu");
  assert.equal(memoryRepeatsLabel(null), "");
});

test("the review dialog only promises what happens", () => {
  const now = new Date("2026-12-24T10:00:00Z");
  const memory = { id: "m", kind: "semantic" as const, key: "home.city", value: "Pune" };
  const cases = [
    [{ ...memory, status: "active" }, "Omi will trust this more.", true],
    [{ ...memory, status: "active", focus_state: "archived" as const }, "Omi will use this again.", true],
    [{ ...memory, status: "active", valid_until: "2026-12-01T00:00:00Z" }, "It stays in your old memories.", false],
    [{ ...memory, status: "superseded" }, "It stays in your old memories.", false]
  ] as const;
  for (const [item, hint, canComeBack] of cases) {
    assert.equal(feelsRightHint(item, now), hint);
    assert.equal(notTrueNote(item, now).includes("bring it back"), canComeBack);
  }
  assert.equal(feelsRightHint({ ...memory, status: "retracted" }, now), "Omi will use this again.");
  assert.equal(feelsRightHint({ ...memory, status: "retracted", valid_until: "2026-12-01T00:00:00Z" }, now), "This has ended, so Omi can't use it again.");
  assert.equal(feelsRightHint({ ...memory, status: "retracted", allowed_uses: ["matching"] }, now), "Omi will keep it, still switched off in chats.");
  assert.equal(feelsRightHint({ ...memory, status: "retracted", allowed_uses: ["reply_context"] }, now), "Omi will use this again.");
  assert.equal(notTrueNote({ ...memory, status: "retracted" }, now), "");
});

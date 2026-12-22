import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { build, createServer, type Rollup } from "vite";

const configFile = path.resolve("apps/landing/vite.config.js");
const contactHtml = path.resolve("apps/landing/contact.html");

function assertFilled(html: string) {
  assert.match(html, /href="mailto:hello@omiryn\.com">hello@omiryn\.com<\/a>/);
  assert.match(html, /<html data-support-email="hello@omiryn\.com"/);
  assert.doesNotMatch(html, /%SUPPORT_EMAIL%/);
}

test("the landing build fills the support email in contact.html", async () => {
  const result = await build({
    configFile,
    logLevel: "silent",
    build: { write: false, rollupOptions: { input: { contact: contactHtml } } },
  });
  const outputs = (Array.isArray(result) ? result : [result]) as Rollup.RollupOutput[];
  const page = outputs.flatMap((out) => out.output).find((item) => item.fileName === "contact.html");
  assert.ok(page && page.type === "asset", "contact.html is in the build output");
  assertFilled(String(page.source));
});

test("the landing dev server fills the support email in contact.html", async () => {
  const server = await createServer({ configFile, logLevel: "silent", server: { middlewareMode: true, hmr: false } });
  try {
    assertFilled(await server.transformIndexHtml("/contact.html", readFileSync(contactHtml, "utf8")));
  } finally {
    await server.close();
  }
});

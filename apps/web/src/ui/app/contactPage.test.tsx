import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("contact page mails hello@omiryn.com", async () => {
  const server = await createServer({ root: "apps/web", configFile: false, esbuild: { jsx: "automatic" }, server: { middlewareMode: true, hmr: false }, appType: "custom" });
  try {
    const { ContactPage } = await server.ssrLoadModule("/src/ui/app/pages/ContactPage.tsx");
    const markup = renderToStaticMarkup(createElement(ContactPage, { user: null }));
    assert.match(markup, /href="mailto:hello@omiryn\.com"/);
  } finally {
    await server.close();
  }
});

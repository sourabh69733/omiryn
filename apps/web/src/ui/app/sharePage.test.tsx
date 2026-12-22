import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

// The app at a link address shows the visitor page at once: no sign-in screen, no loader that
// waits for a sign-in check.
async function appAt(pathname: string) {
  const server = await createServer({ root: "apps/web", configFile: false, esbuild: { jsx: "automatic" }, server: { middlewareMode: true, hmr: false }, appType: "custom" });
  const originalWindow = globalThis.window;
  globalThis.window = { location: { pathname, search: "", hash: "" }, matchMedia: () => ({ matches: false }) } as unknown as Window & typeof globalThis;
  try {
    const { App } = await server.ssrLoadModule("/src/ui/App.tsx");
    return renderToStaticMarkup(createElement(App));
  } finally {
    globalThis.window = originalWindow;
    await server.close();
  }
}

test("a link address opens the visitor page, not sign-in", async () => {
  const markup = await appAt("/s/made-up-token-0123456789abcdef");
  assert.match(markup, /Opening the link/);
  assert.match(markup, /Get your own/);
  // What happens to a question is said on the page itself, with a way to the policy.
  assert.match(markup, /sent to an AI model to be answered, and are deleted 30 days after this link ends/);
  assert.match(markup, /href="https:\/\/omiryn\.com\/privacy"/);
  assert.doesNotMatch(markup, /Continue with Google|boot-loader/);
});

test("an address that cannot be a link says the link does not work, without asking the server", async () => {
  const markup = await appAt("/s/nope");
  assert.match(markup, /This link doesn(&#x27;|')t work/);
  assert.doesNotMatch(markup, /Continue with Google|Opening the link/);
});

test("any other address is the app as before", async () => {
  const markup = await appAt("/");
  assert.match(markup, /boot-loader/);
  assert.doesNotMatch(markup, /Opening the link/);
});

import assert from "node:assert/strict";
import test from "node:test";
import { SUPPORT_EMAIL, withSupportEmail } from "../../../shared/support";

test("the support address is the branded one", () => {
  assert.equal(SUPPORT_EMAIL, "hello@omiryn.com");
});

test("withSupportEmail fills the placeholder and adds the data attribute", () => {
  const html = '<html lang="en"><body><a href="mailto:%SUPPORT_EMAIL%">%SUPPORT_EMAIL%</a></body></html>';
  const out = withSupportEmail(html);
  assert.equal(
    out,
    '<html data-support-email="hello@omiryn.com" lang="en"><body><a href="mailto:hello@omiryn.com">hello@omiryn.com</a></body></html>',
  );
  assert.doesNotMatch(out, /%SUPPORT_EMAIL%/);
});

test("html without a placeholder only gets the attribute", () => {
  const html = "<!DOCTYPE html>\n<html>\n<body><p>Hi</p></body></html>";
  assert.equal(withSupportEmail(html), '<!DOCTYPE html>\n<html data-support-email="hello@omiryn.com">\n<body><p>Hi</p></body></html>');
});

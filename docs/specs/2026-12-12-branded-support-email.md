# Spec: One branded support email, set in one place

Goal: Every support address the product shows comes from one constant that holds `hello@omiryn.com`, and the personal address is gone from apps/ and src/.
Serves: not stated (no docs/needs.md; this closes item 15 in docs/production-security-checklist.md)
Measured by: the guard test finds no personal address in shipped code; the web Contact page and the landing contact page show hello@omiryn.com
Not in scope: `ADMIN_EMAILS` in scripts/gcp/gcp-env.example (admin login), setting up the hello@omiryn.com mailbox, backend email sending, overriding the address with an env var
Checks (each is pass or fail):
  1. A new file `apps/shared/support.ts` exports `SUPPORT_EMAIL = "hello@omiryn.com"`. No other file under apps/ (dist and node_modules excluded) or src/ contains a hardcoded support address.
  2. The web ContactPage imports `SUPPORT_EMAIL` from apps/shared/support.ts, and its rendered markup has `href="mailto:hello@omiryn.com"`.
  3. `apps/shared/support.ts` exports `withSupportEmail(html)`. It replaces every `%SUPPORT_EMAIL%` with the address and adds `data-support-email="hello@omiryn.com"` to the `<html>` tag. HTML with no placeholder comes back unchanged except for the attribute.
  4. The landing vite config runs `withSupportEmail` in both dev and build. contact.html uses `%SUPPORT_EMAIL%` in the mailto link and in the link text. After `npm run landing:build`, dist/contact.html shows hello@omiryn.com and has no `%SUPPORT_EMAIL%` left.
  5. When a lead form fails to send, landing.js shows "You can also email <root.dataset.supportEmail>." If the attribute is missing, the sentence is left out. It never shows an empty address.
  6. A guard test fails if `sourabhsahu69733@gmail.com` shows up in any tracked file under apps/ or src/. scripts/gcp/gcp-env.example is allowed. The test builds the string from parts so the test file does not match itself.
Tests to write first:
  - apps/web/src/lib/supportEmail.test.ts (node:test, run by `web:test`): "withSupportEmail fills the placeholder and adds the data attribute" and "html without a placeholder only gets the attribute": proves check 3
  - apps/web/src/ui/app/contactPage.test.tsx (SSR with vite createServer, same as privacy.test.tsx): "contact page mails hello@omiryn.com": proves check 2
  - tests/test_support_email.py (pytest, uses `git ls-files`): `test_personal_address_not_in_shipped_code` and `test_landing_contact_uses_placeholder`: prove checks 1, 4 and 6
  - Check 5 has no landing JS test runner. Prove it by a manual try that turns off the API, or see Questions.
Files to touch:
  - apps/shared/support.ts: new; the one place for the address and the HTML helper
  - apps/web/src/ui/app/pages/ContactPage.tsx: drop the local constant and import the shared one
  - apps/landing/vite.config.js: new plugin with no `apply` limit that calls `withSupportEmail`
  - apps/landing/contact.html: use the placeholder on line 49
  - apps/landing/public/static/landing.js: line 169 reads `root.dataset.supportEmail`
  - apps/web/src/lib/supportEmail.test.ts, apps/web/src/ui/app/contactPage.test.tsx, tests/test_support_email.py: new tests
  - docs/production-security-checklist.md: leave line 15 open with a note: code ready, hello@omiryn.com mailbox does not exist yet, must not go live before it does; docs/progress.md: same note
Risks: none of the CLAUDE.md risky paths. Two things can break:
  - Web loads a file from outside its Vite root `apps/web`. Confirm Vite dev `fs.allow` accepts apps/shared, and that `web:check` (tsc, `include: ["src"]`) type-checks the imported file without errors.
  - `withSupportEmail` must run on build. The existing critical-CSS plugin is build-only and the routes plugin's HTML change is dev-only, so the new plugin needs neither limit.
  - hello@omiryn.com does not receive mail yet, so mail to it bounces. Build on this branch only; do not go live until the mailbox exists.
Questions for you: answered 2026-12-13: no env var override, one constant; apps/shared/ is OK; check 5 by hand; the mailbox does not exist yet (see Risks).

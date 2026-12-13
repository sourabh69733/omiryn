// The one place for the support address every app shows.
// The web app imports it; the landing build fills %SUPPORT_EMAIL% in its HTML
// and puts it on <html data-support-email> for landing.js.
export const SUPPORT_EMAIL = "hello@omiryn.com";

const PLACEHOLDER = /%SUPPORT_EMAIL%/g;

export function withSupportEmail(html: string): string {
  return html
    .replace(PLACEHOLDER, SUPPORT_EMAIL)
    .replace(/<html(?=[\s>])/i, `<html data-support-email="${SUPPORT_EMAIL}"`);
}

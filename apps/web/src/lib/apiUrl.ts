// Where the API lives. On its own, with nothing else imported, so a page that needs no sign-in
// (the visitor page of an "ask my AI" link) does not pull in the sign-in client.
const env = import.meta.env as { VITE_API_BASE_URL?: string } | undefined;
const apiBaseUrl = (env?.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");

export function apiUrl(input: string) {
  if (!apiBaseUrl || !input.startsWith("/")) return input;
  return `${apiBaseUrl}${input}`;
}

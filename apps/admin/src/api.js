function assertBackendRelativePath(path) {
  const target = String(path || "");
  if (!target.startsWith("/") || target.startsWith("//") || /^[a-z][a-z0-9+.-]*:/i.test(target)) {
    throw new TypeError("Admin API paths must be backend-relative.");
  }
}

export function buildApiUrl(baseUrl, path) {
  const base = String(baseUrl || "").trim().replace(/\/+$/, "");
  const target = String(path || "");

  assertBackendRelativePath(target);
  if (!base) return target;
  return `${base}/${target.replace(/^\/+/, "")}`;
}

export function createAdminFetch({
  apiBaseUrl,
  fetchImpl = globalThis.fetch,
  getAccessToken = async () => null,
  onUnauthorized = async () => {},
}) {
  return async function adminFetch(path, init = {}) {
    const url = buildApiUrl(apiBaseUrl, path);
    const headers = new Headers(init.headers);
    const accessToken = await getAccessToken();
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

    const response = await fetchImpl(url, {
      ...init,
      headers,
    });
    if (response.status === 401) await onUnauthorized();
    return response;
  };
}

export const SESSION_RESTORE_TIMEOUT_MS = 8000;

/**
 * The saved sign-in's access token, or null when there is none or it cannot be renewed in time.
 * A stale saved sign-in can leave Supabase retrying its renewal for a long time; rather than
 * hang on "Checking your session", give up, clear it, and let the page show the sign-in button.
 */
export async function restoreAccessToken(getSession, clearSession, timeoutMs = SESSION_RESTORE_TIMEOUT_MS) {
  let timer;
  const timedOut = new Promise((resolve) => {
    timer = setTimeout(() => resolve({ stale: true }), timeoutMs);
  });
  try {
    const result = await Promise.race([getSession().catch(() => ({ stale: true })), timedOut]);
    if (!result.stale && !result.error) return result.data?.session?.access_token || null;
    await clearSession();
    return null;
  } finally {
    clearTimeout(timer);
  }
}

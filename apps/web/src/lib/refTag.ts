// The `?ref=` tag on the link a person first opened, so the Growth page can count people by the
// place they came from. Kept in this browser, so it survives the trip through Google sign-in,
// and sent only on the sign-in steps and once after setup. Only short tags of letters, digits,
// dash and underscore are kept; anything else is dropped.

const REF_KEY = "omiryn.ref";
const REF_PATTERN = /^[A-Za-z0-9_-]{1,32}$/;

type RefStorage = Pick<Storage, "getItem" | "setItem">;

export function cleanRefTag(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const tag = value.trim();
  return REF_PATTERN.test(tag) ? tag : null;
}

function browserStorage(): RefStorage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** Keep the first valid tag this browser saw; a later link does not replace it. */
export function captureRefTag(search: string, storage: RefStorage | null = browserStorage()): string | null {
  if (!storage) return null;
  try {
    const kept = cleanRefTag(storage.getItem(REF_KEY));
    if (kept) return kept;
    const tag = cleanRefTag(new URLSearchParams(search).get("ref"));
    if (tag) storage.setItem(REF_KEY, tag);
    return tag;
  } catch {
    return null;
  }
}

export function storedRefTag(storage: RefStorage | null = browserStorage()): string | null {
  if (!storage) return null;
  try {
    return cleanRefTag(storage.getItem(REF_KEY));
  } catch {
    return null;
  }
}

/** `{ ref }` for event metadata, or nothing when there is no tag. */
export function refMetadata(storage: RefStorage | null = browserStorage()): { ref?: string } {
  const tag = storedRefTag(storage);
  return tag ? { ref: tag } : {};
}

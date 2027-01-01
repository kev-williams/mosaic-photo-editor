const KEY = "mosaic-token";

/** The key for this launch. The launcher opens /#token=..., which a browser never sends anywhere. It is
 *  kept for reloads of this tab and taken out of the address bar. */
export function readToken(): string {
  const found = new URLSearchParams(location.hash.slice(1)).get("token");
  if (found) {
    sessionStorage.setItem(KEY, found);
    history.replaceState(history.state, "", location.pathname + location.search);
    return found;
  }
  const inPage = document.querySelector<HTMLMetaElement>(`meta[name="${KEY}"]`)?.content; // Docker
  return inPage ?? sessionStorage.getItem(KEY) ?? "";
}

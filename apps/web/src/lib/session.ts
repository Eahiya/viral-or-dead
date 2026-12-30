import { fetchSession } from "./api";
import { useLoad } from "./load";

/** undefined while loading. "visitor" sees only the public pages. */
export type Who = "owner" | "visitor" | undefined;

/** Also says whether there is a login at all, because only then can someone log out. */
export function useSession(): { who: Who; login: boolean } {
  const [session] = useLoad(fetchSession);
  if (session === undefined) return { who: undefined, login: false };
  // While the API is down, the owner still needs the way to System status.
  if (session === "offline") return { who: "owner", login: false };
  return { who: session.logged_in ? "owner" : "visitor", login: session.login };
}

/** Where to go after the login. Only addresses on this site, whatever the link says. */
export function safeNext(next: string | null, origin: string): string {
  if (!next?.startsWith("/")) return "/";
  try {
    const url = new URL(next, origin);
    return url.origin === origin ? url.pathname + url.hash : "/";
  } catch {
    return "/";
  }
}

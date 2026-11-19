import { demoMode } from "./demoApi"
import { useEffect, useState } from "react"

export function navigate(path: string, replace = false) {
  const url = new URL(path, window.location.origin)
  if (url.origin !== window.location.origin) return
  if (demoMode) url.searchParams.set("demo", "1")
  window.history[replace ? "replaceState" : "pushState"]({}, "", url.pathname + url.search)
  window.dispatchEvent(new PopStateEvent("popstate"))
}
export function useRoute() {
  const [url, setUrl] = useState(() => window.location.pathname + window.location.search)
  useEffect(() => {
    const update = () => setUrl(window.location.pathname + window.location.search)
    window.addEventListener("popstate", update)
    return () => window.removeEventListener("popstate", update)
  }, [])
  return new URL(url, window.location.origin)
}
export function returnPath(value: string | null) {
  if (value === "/profile") return value
  if (!value || !value.startsWith("/projects") || value.startsWith("//")) return "/projects"
  try {
    const url = new URL(value, window.location.origin)
    return url.origin === window.location.origin && /^\/projects(?:\/[^/]+(?:\/(?:tasks(?:\/[^/]+)?|files|team|profile|records(?:\/[^/]+)?|memory))?)?\/?$/.test(url.pathname) ? url.pathname + url.search : "/projects"
  } catch { return "/projects" }
}

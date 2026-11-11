export type Person = { id: string; name: string; email?: string; role?: string; contactHours?: string; bio?: string }
export function parsePeople(value: unknown): Person[] {
  if (!Array.isArray(value)) return []
  return value.flatMap(item => {
    if (typeof item === "string") return [{ id: item, name: item, email: item }]
    if (!item || typeof item !== "object") return []
    if (item.status && item.status !== "ACTIVE") return []
    if (item.left_at || item.ended_at) return []
    const p = item.user || item
    const id = p.id ?? item.user_id ?? p.email
    if (id === undefined || id === null) return []
    return [{ id: String(id), name: typeof p.name === "string" ? p.name : String(p.email || id), email: typeof p.email === "string" ? p.email : undefined, role: typeof item.role === "string" ? item.role : undefined, contactHours: typeof item.contact_hours === "string" ? item.contact_hours : undefined, bio: typeof item.bio === "string" ? item.bio : undefined }]
  })
}

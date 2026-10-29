import type { Person } from "./people"
export type Project = {
  id: string
  name: string
  description: string
  code: string
  my_role: "LEADER" | "MEMBER"
  people: Person[]
  members: string[]
  memberCount: number
}

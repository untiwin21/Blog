export type Publication = {
  approved: boolean
  publishAt: Date
  review: {
    technical: boolean
    sourceRights: boolean
    editorial: boolean
    privacy: boolean
  }
  sources: string[]
}

export function canPublish(data: { draft?: boolean; publication?: Publication }, now = Date.now()) {
  const ticket = data.publication
  if (!ticket) return data.draft !== true
  return ticket.approved && ticket.publishAt.getTime() <= now &&
    Object.values(ticket.review).every(v => v === true) && ticket.sources.length > 0
}

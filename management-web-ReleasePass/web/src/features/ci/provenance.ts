import type { Artifact } from '@/types/phase-two'

/** GitHub's own diff between two built commits, when both come from the same repository. */
export function compareUrl(baseline: Artifact | null, proposed: Artifact) {
  const from = baseline?.ci, to = proposed.ci
  if (!from || !to || from.repository !== to.repository || from.commit_sha === to.commit_sha) return null
  // A rollback proposes the older build; GitHub only shows a diff from older to newer.
  const [older, newer] = from.built_at <= to.built_at ? [from, to] : [to, from]
  return `https://github.com/${to.repository}/compare/${older.commit_sha}...${newer.commit_sha}`
}

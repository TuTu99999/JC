export const releaseCardSessionEvent = 'releasepass:card-session-end'

export type CardSessionEnd = { handled: boolean; complete: () => void }

// Wait for the owned frame to submit release before authentication removes it.
// The event carries no credential or PIN and persists nothing in the browser.
export function releaseCardSession(): Promise<void> {
  return new Promise((resolve) => {
    const timer = window.setTimeout(resolve, 2000)
    const request: CardSessionEnd = {
      handled: false,
      complete: () => { window.clearTimeout(timer); resolve() },
    }
    window.dispatchEvent(new CustomEvent(releaseCardSessionEvent, { detail: request }))
    if (!request.handled) request.complete()
  })
}

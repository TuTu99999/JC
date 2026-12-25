type MutationBody = string | Blob | null

export interface MutationIntent {
  readonly key: string
  readonly body: MutationBody
  readonly contentType?: string
}

export function createMutationIntent(body: MutationBody, contentType?: string): MutationIntent {
  return Object.freeze({ key: crypto.randomUUID(), body, contentType })
}

export function createJsonMutationIntent(payload: unknown): MutationIntent {
  const body = JSON.stringify(payload)
  if (body === undefined) throw new TypeError('Mutation payload must be JSON serializable')
  return createMutationIntent(body, 'application/json')
}

export function mutationOptions(intent: MutationIntent): Pick<RequestInit, 'headers' | 'body'> {
  const headers = new Headers({ 'Idempotency-Key': intent.key })
  if (intent.contentType !== undefined) headers.set('Content-Type', intent.contentType)
  return { headers, body: intent.body }
}

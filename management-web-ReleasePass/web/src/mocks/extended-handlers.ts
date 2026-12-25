import { http, HttpResponse } from 'msw'
import type { Card, Me } from '@/types/phase-one'
import { accounts, cards } from './seed'
import { authenticated, failure, responseHeaders } from './http'
import { mockPhoto, mockProfileView } from './bridge-handlers'

const legacyUser = accounts.find(({ username }) => username === 'multi1')?.id

function supportedCard(request: Request, user: Me, card: Card | undefined, show: (card: Card) => Response | Promise<Response>) {
  if (!user.is_admin && card?.owner_id !== user.id) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc thẻ.')
  if (!card) return failure(request, 404, 'NOT_FOUND', 'Chưa có thẻ.')
  if (card.owner_id === legacyUser) return failure(request, 409, 'CARD_UPGRADE_REQUIRED', 'Thẻ cần được nâng cấp.')
  return show(card)
}

function ownCard(request: Request, show: (card: Card, user: Me) => Response | Promise<Response>) {
  return authenticated(request, (user) => {
    const card = cards.find((item) => item.owner_id === user.id)
    if (!card) return failure(request, 404, 'NOT_FOUND', 'Tài khoản chưa có thẻ.')
    return supportedCard(request, user, card, (item) => show(item, user))
  })
}

export const extendedHandlers = [
  http.get('/api/me/profile', ({ request }) => ownCard(request, async (card) =>
    HttpResponse.json(await mockProfileView(card), { headers: responseHeaders(request) }))),
  http.get('/api/me/profile/photo', ({ request }) => ownCard(request, (card) => mockPhoto(request, card))),
  http.get('/api/cards/:id/profile/photo', ({ request, params }) => authenticated(request, (user) =>
    supportedCard(request, user, cards.find(({ id }) => id === params.id), (card) => mockPhoto(request, card)))),
]

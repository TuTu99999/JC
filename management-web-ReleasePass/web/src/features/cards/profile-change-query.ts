import { useQuery } from '@tanstack/react-query'
import { cardsApi, type ProfileChange } from '@/api/endpoints/cards'
import { pollAllowed } from '@/features/handoff/polling'

export const changeLabels = {
  PENDING: 'Chờ chủ thẻ xác nhận PIN', COMPLETED: 'Đã áp dụng thay đổi hồ sơ',
  EXPIRED: 'Phiên sửa hồ sơ đã hết hạn', CANCELLED: 'Phiên sửa hồ sơ đã hủy',
}

export function useProfileChange(id: string, initial?: ProfileChange) {
  return useQuery({
    queryKey: ['profile-change', id], queryFn: ({ signal }) => cardsApi.change(id, signal), initialData: initial, gcTime: 0,
    refetchInterval: ({ state }) => state.data?.status === 'PENDING' && pollAllowed(state.error) ? 5000 : false,
    refetchIntervalInBackground: false,
  })
}

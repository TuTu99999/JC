import { expect, it } from 'vitest'
import { permissionInfo, sortPermissions } from './android-permissions'

it('labels platform permissions and flags only the sensitive ones', () => {
  expect(permissionInfo('android.permission.CAMERA')).toEqual({ name: 'android.permission.CAMERA', short: 'CAMERA', label: 'Máy ảnh', sensitive: true })
  expect(permissionInfo('android.permission.INTERNET')).toMatchObject({ short: 'INTERNET', label: 'Truy cập mạng', sensitive: false })
  expect(permissionInfo('android.permission.SOMETHING_NEW')).toMatchObject({ short: 'SOMETHING_NEW', label: undefined, sensitive: false })
  // A custom permission that merely ends like a platform one is not trusted as that one.
  expect(permissionInfo('com.vendor.CAMERA')).toMatchObject({ short: 'com.vendor.CAMERA', label: undefined, sensitive: false })
})

it('puts sensitive permissions first', () => {
  expect(sortPermissions(['android.permission.VIBRATE', 'android.permission.READ_SMS', 'android.permission.CAMERA']).map((item) => item.short))
    .toEqual(['CAMERA', 'READ_SMS', 'VIBRATE'])
})

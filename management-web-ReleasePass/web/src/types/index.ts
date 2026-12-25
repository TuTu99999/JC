import type { components, paths } from './generated/api'

export type ApiPaths = paths
export type ApiErrorCode = components['schemas']['ErrorCode']
export type ApiErrorResponse = components['schemas']['ErrorResponse']
export type ApiFieldError = components['schemas']['FieldError']
export type HealthResponse = paths['/health']['get']['responses'][200]['content']['application/json']

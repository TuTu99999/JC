import type { components } from './generated/api'

type Schemas = components['schemas']
export type AdminOverview = Schemas['AdminOverview']

export type User = Schemas['UserView']
export type UserDetail = Schemas['UserDetail']
export type WorkSummary = Schemas['ProjectWorkSummary']
export type ApkPolicy = Schemas['PolicyView']
export type Runner = Schemas['RunnerView']
export type RunnerToken = Schemas['RunnerTokenView']
export type CardKey = Schemas['CardKeyView']
export type AuditEvent = Schemas['AuditView']

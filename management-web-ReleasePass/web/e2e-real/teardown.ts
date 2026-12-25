import { spawnSync } from 'node:child_process'

export default function teardown() {
  const result = spawnSync('uv', [
    'run', '--directory', '../backend', '--no-sync', 'python', '../web/e2e-real/backend.py', 'cleanup',
  ], { stdio: 'inherit', timeout: 30_000 })
  if (result.error || result.status !== 0) throw new Error('Could not clean the Playwright test schema.')
}

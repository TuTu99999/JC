import { expect, it } from 'vitest'
import { reportFilename } from './report-filename'

it('uses the saved generation timestamp in Vietnam, including date rollover', () => {
  expect(reportFilename(4, Date.parse('2026-12-22T12:34:56Z') / 1000)).toBe('ReleasePass_Bao-cao-su-co_22-12-2026_19-34-56_v4.pdf')
  expect(reportFilename(2, Date.parse('2026-12-31T18:01:02Z') / 1000)).toBe('ReleasePass_Bao-cao-su-co_01-01-2027_01-01-02_v2.pdf')
})

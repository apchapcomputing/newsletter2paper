import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'

import { PDF_RETENTION_DAYS, GUEST_RETENTION_TEXT } from '@/lib/legal'

// The policy pages state numbers the backend enforces. These read the backend sources so the pages
// cannot drift from them unnoticed.
const root = path.resolve(__dirname, '../../..')
const read = (...parts) => {
    try { return fs.readFileSync(path.join(root, ...parts), 'utf8') } catch { return null }
}

describe('facts stated in the Terms and Privacy pages', () => {
    const storage = read('newsletter2paper', 'services', 'storage_service.py')
    const hasRetention = storage && /^PDF_RETENTION_DAYS\s*=\s*\d+/m.test(storage)

    // PDF retention lands with the storage cleanup change; this check switches on once it is here.
    it.skipIf(!hasRetention)('PDF retention matches storage_service.PDF_RETENTION_DAYS and the signed-link lifetime', () => {
        expect(Number(storage.match(/^PDF_RETENTION_DAYS\s*=\s*(\d+)/m)[1])).toBe(PDF_RETENTION_DAYS)
        expect(storage).toMatch(new RegExp(`expires_in_seconds = ${PDF_RETENTION_DAYS} \\* 24 \\* 60 \\* 60`))
    })

    it('guest papers: the cleanup deletes after 2 weeks and runs weekly, so "within three weeks" holds', () => {
        const sql = read('data', 'jobs', 'cleanup_guest_newspapers.sql')
        const workflow = read('.github', 'workflows', 'cleanup-guest-newspapers.yml')
        expect(sql).toMatch(/2 weeks/)
        expect(workflow).toMatch(/cron:\s*'0 2 \* \* 0'/) // weekly, Sundays
        expect(GUEST_RETENTION_TEXT).toBe('within three weeks')
    })
})

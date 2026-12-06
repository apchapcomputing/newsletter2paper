// Facts the Terms and Privacy pages state. Keep them in step with the code (tests/lib/legalFacts.test.js
// checks the numbers):
//   PDF_RETENTION_DAYS    newsletter2paper/services/storage_service.py (PDF_RETENTION_DAYS; the daily
//                         job is services/retention.py, and the signed links last as long)
//   GUEST_RETENTION_TEXT  data/jobs/cleanup_guest_newspapers.sql deletes guest issues older than 2
//                         weeks, and runs weekly (Sundays), so a guest paper lives 14 to 21 days
export const OPERATOR = 'Ashlyn Chapman (Minimap Studio)'
export const SERVICE = 'Newsletter2Paper'
export const LAST_UPDATED = 'December 6, 2026'
export const PDF_RETENTION_DAYS = 30
export const GUEST_RETENTION_TEXT = 'within three weeks'

// Shown until the owner has had the pages reviewed; flip to false to remove the banner.
export const LEGAL_DRAFT = true

// Set NEXT_PUBLIC_CONTACT_EMAIL to publish a contact address; until then the pages point to the
// feedback form linked from the footer.
export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || ''
export const FEEDBACK_URL = 'https://docs.google.com/forms/d/e/1FAIpQLScqMWrxF2SikunyJhR2VXkw2xfYAb950DT2bu0J8KtaTkcY7g/viewform?usp=sharing&ouid=112836351698515957727'

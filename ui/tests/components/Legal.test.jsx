import { describe, it, expect, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'

vi.hoisted(() => { process.env.NEXT_PUBLIC_CONTACT_EMAIL = '' })
vi.mock('@/lib/analytics', () => ({
    track: vi.fn(),
    consent: { status: () => null, accept: vi.fn(), decline: vi.fn() },
}))
vi.mock('@/contexts/useAuth', () => ({
    useAuth: () => ({ signInWithMagicLink: vi.fn(), signInWithProvider: vi.fn() }),
}))
// The pages import stylesheets; vitest has no PostCSS pipeline for them.
vi.mock('@/app/welcome/landing.css', () => ({}))
vi.mock('@/app/legal/legal.css', () => ({}))
vi.mock('next/link', () => ({
    default: ({ href, children, ...props }) => <a href={href} {...props}>{children}</a>,
}))

import TermsPage from '@/app/terms/page'
import PrivacyPage from '@/app/privacy/page'
import AuthModal from '@/app/components/AuthModal'
import AppFooter from '@/app/components/Footer'
import WelcomeFooter from '@/app/welcome/components/Footer'
import { PDF_RETENTION_DAYS, GUEST_RETENTION_TEXT } from '@/lib/legal'

describe('legal pages', () => {
    it('Terms covers personal use, paywalls, credit and the PDF link lifetime', () => {
        render(<TermsPage />)
        expect(screen.getByRole('heading', { level: 1, name: 'Terms of Service' })).toBeInTheDocument()
        expect(screen.getByText(/personal reading and printing/i)).toBeInTheDocument()
        expect(screen.getByText(/get around a paywall/i)).toBeInTheDocument()
        expect(screen.getByText(/credits the author and publication and links back/i)).toBeInTheDocument()
        expect(screen.getByText(new RegExp(`stop working ${PDF_RETENTION_DAYS} days`))).toBeInTheDocument()
        expect(screen.getByRole('link', { name: 'Privacy Policy' })).toHaveAttribute('href', '/privacy')
    })

    it('Privacy states retention and the analytics consent behaviour', () => {
        render(<PrivacyPage />)
        expect(screen.getByRole('heading', { level: 1, name: 'Privacy Policy' })).toBeInTheDocument()
        expect(screen.getByText(new RegExp(`${PDF_RETENTION_DAYS} days after it is made`))).toBeInTheDocument()
        expect(screen.getByText(new RegExp(`Guest papers: deleted ${GUEST_RETENTION_TEXT}`))).toBeInTheDocument()
        expect(screen.getByText(/Until you answer/)).toBeInTheDocument()
        expect(screen.getByText(/If you decline/)).toBeInTheDocument()
        expect(screen.getByText(/keyed to the account that owns the paper/i)).toBeInTheDocument()
    })

    it.each([['Terms', TermsPage], ['Privacy', PrivacyPage]])('the %s page says it is a draft until reviewed and points at the feedback form without a contact email', (_name, Page) => {
        render(<Page />)
        expect(screen.getByRole('note')).toHaveTextContent(/not yet been reviewed by a lawyer/i)
        expect(screen.getAllByRole('link', { name: /feedback form/i })[0]).toHaveAttribute('href', expect.stringContaining('docs.google.com/forms'))
    })
})

describe('where the policies are linked', () => {
    it('the app footer links Terms and Privacy', () => {
        render(<AppFooter />)
        expect(screen.getByRole('link', { name: 'Terms' })).toHaveAttribute('href', '/terms')
        expect(screen.getByRole('link', { name: 'Privacy' })).toHaveAttribute('href', '/privacy')
    })

    it('the landing footer links Terms and Privacy', () => {
        render(<WelcomeFooter />)
        expect(screen.getByRole('link', { name: 'Terms' })).toHaveAttribute('href', '/terms')
        expect(screen.getByRole('link', { name: 'Privacy' })).toHaveAttribute('href', '/privacy')
    })

    it('the sign-in dialog links both in a new tab, announced as such, before the sign-in buttons', () => {
        render(<AuthModal open onClose={() => { }} trigger="test" />)
        const dialog = screen.getByRole('dialog')
        const terms = within(dialog).getByRole('link', { name: /Terms of Service \(opens in a new tab\)/ })
        const privacy = within(dialog).getByRole('link', { name: /Privacy Policy \(opens in a new tab\)/ })
        expect(terms).toHaveAttribute('href', '/terms')
        expect(privacy).toHaveAttribute('href', '/privacy')
        for (const link of [terms, privacy]) expect(link).toHaveAttribute('target', '_blank')
        const signIn = within(dialog).getByRole('button', { name: /Continue with Google/i })
        expect(terms.compareDocumentPosition(signIn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    })
})

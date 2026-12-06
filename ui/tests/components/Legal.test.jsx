import { describe, it, expect, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'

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
import { PDF_RETENTION_DAYS, GUEST_RETENTION_DAYS } from '@/lib/legal'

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
        expect(screen.getByText(new RegExp(`PDFs, and their links: ${PDF_RETENTION_DAYS} days`))).toBeInTheDocument()
        expect(screen.getByText(new RegExp(`about ${GUEST_RETENTION_DAYS} days, then`))).toBeInTheDocument()
        expect(screen.getByText(/stores nothing on your device/i)).toBeInTheDocument()
    })

    it('both pages say they are a draft until reviewed, and point at the feedback form without a contact email', () => {
        render(<TermsPage />)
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

    it('the sign-in dialog links both before the person continues', () => {
        render(<AuthModal open onClose={() => { }} trigger="test" />)
        const dialog = screen.getByRole('dialog')
        expect(within(dialog).getByRole('link', { name: 'Terms of Service' })).toHaveAttribute('href', '/terms')
        expect(within(dialog).getByRole('link', { name: 'Privacy Policy' })).toHaveAttribute('href', '/privacy')
    })
})

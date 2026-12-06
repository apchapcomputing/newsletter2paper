import Link from 'next/link'

import Shell from '../welcome/Shell'
import { Logo } from '../welcome/components/Header'
import Footer from '../welcome/components/Footer'
import '../welcome/landing.css'
import './legal.css'
import { LAST_UPDATED, LEGAL_DRAFT } from '../../lib/legal'

// Shared frame for the Terms and Privacy pages: the landing page's masthead and footer around a
// single readable column.
export default function LegalPage({ title, children }) {
  return (
    <Shell className="lp">
      <header className="lp-wrap lp-head">
        <div className="lp-head__row">
          <Logo />
          <Link href="/" className="lp-legal__back">Back to the app</Link>
        </div>
        <div className="lp-rule2" />
      </header>
      <main className="lp-legal">
        <p className="lp-legal__updated">Last updated {LAST_UPDATED}</p>
        <h1>{title}</h1>
        {LEGAL_DRAFT && (
          <p className="lp-legal__draft" role="note">
            <b>Draft.</b> These terms are published as a plain-English working draft and have not yet been reviewed by a lawyer.
          </p>
        )}
        {children}
      </main>
      <Footer />
    </Shell>
  )
}

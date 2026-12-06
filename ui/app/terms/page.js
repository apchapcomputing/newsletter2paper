import Link from 'next/link'

import LegalPage from '../legal/LegalPage'
import Contact from '../legal/Contact'
import { GUEST_RETENTION_TEXT, OPERATOR, PDF_RETENTION_DAYS, SERVICE } from '../../lib/legal'

export const metadata = {
  title: 'Terms of Service | newsletter2paper',
  description: 'The rules for using Newsletter2Paper, which turns newsletters into printable PDFs.',
}

export default function TermsPage() {
  return (
    <LegalPage title="Terms of Service">
      <p>
        {SERVICE} is run by {OPERATOR} (&ldquo;we&rdquo;). By using the site, or by signing in, you agree to these terms.
        If you do not agree, please do not use it. How we handle personal data is in the{' '}
        <Link href="/privacy">Privacy Policy</Link>.
      </p>

      <h2>What the service does</h2>
      <p>
        You choose newsletters and blogs (Substack and other RSS feeds). We fetch their public posts, lay them out as a
        newspaper or essay PDF for you, and can email you a link to the PDF on a schedule you set. We only include full,
        publicly available articles: posts a publication marks as subscriber-only are left out.
      </p>

      <h2>Your reading, not republishing</h2>
      <ul>
        <li>The articles in a PDF belong to their authors and publishers. Each PDF credits the author and publication and links back to the original.</li>
        <li>PDFs are for your own personal reading and printing. Do not sell, publish or redistribute them or the articles in them.</li>
        <li>Do not use the service to get around a paywall. If an article needs a subscription you do not have, you may not use the service to print it.</li>
        <li>Only choose content you are entitled to read. You are responsible for how you use what you print.</li>
      </ul>

      <h2>Accounts and guest use</h2>
      <p>
        You can build and print a paper without an account. Guest papers are deleted {GUEST_RETENTION_TEXT}.
        To save papers or have them emailed on a schedule you sign in with an email link or a Google account.
        Keep your sign-in secure; you are responsible for what happens under your account.
      </p>

      <h2>Email delivery</h2>
      <ul>
        <li>We only send scheduled emails to your own sign-in address or to an address whose owner confirmed it by clicking a link we emailed them. Anyone who receives one can use the unsubscribe link in it to turn that delivery off.</li>
        <li>Delivery is automatic but not guaranteed. Feeds can be down, emails can be filtered or delayed, and we may pause a schedule that keeps failing.</li>
        <li>Emails contain a link to your PDF, not the PDF itself. The link and the file stop working {PDF_RETENTION_DAYS} days after the PDF is made; download anything you want to keep.</li>
      </ul>

      <h2>Paid features</h2>
      <p>
        Making and printing a paper is free. Some features, such as automatic scheduled delivery, may be offered for a fee. Prices and
        billing terms will be shown before you pay.
      </p>

      <h2>Acceptable use</h2>
      <p>Do not:</p>
      <ul>
        <li>overload the service or the sites it fetches from, or try to get around rate limits or access controls;</li>
        <li>use it to send email to people who have not agreed to receive it;</li>
        <li>use it to break the law or infringe anyone&rsquo;s rights;</li>
        <li>probe, scrape or attack the service, or interfere with other people&rsquo;s use of it.</li>
      </ul>

      <h2>Copyright concerns</h2>
      <p>
        If you are an author or publisher and want a feed or article excluded, or think something here infringes your
        rights, tell us through <Contact /> and name the publication or link. We will look at it promptly.
      </p>

      <h2>No warranty, and limits on our liability</h2>
      <p>
        The service is provided &ldquo;as is&rdquo;, without promises that it will be uninterrupted, error-free, or that a PDF will
        render every article perfectly. To the extent the law allows, we are not liable for indirect or consequential losses,
        and our total liability for anything arising from the service is limited to what you paid us in the 12 months before the
        claim (or zero if you paid nothing). Nothing here limits liability that cannot legally be limited.
      </p>

      <h2>Ending your use</h2>
      <p>
        You can stop using the service at any time and ask us to delete your account (see the Privacy Policy). We may suspend or
        end access if these terms are broken or to protect the service.
      </p>

      <h2>Changes</h2>
      <p>
        We may update these terms. The date at the top shows the latest version; if a change is significant we will say so on the
        site. Continuing to use the service after a change means you accept it.
      </p>

      <h2>Contact</h2>
      <p>Questions about these terms: <Contact />.</p>
    </LegalPage>
  )
}

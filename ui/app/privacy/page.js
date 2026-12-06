import Link from 'next/link'

import LegalPage from '../legal/LegalPage'
import Contact from '../legal/Contact'
import { GUEST_RETENTION_DAYS, OPERATOR, PDF_RETENTION_DAYS, SERVICE } from '../../lib/legal'

export const metadata = {
  title: 'Privacy Policy | newsletter2paper',
  description: 'What Newsletter2Paper collects, why, who handles it, and how long it is kept.',
}

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy Policy">
      <p>
        {SERVICE} is run by {OPERATOR}, who decides how your personal data is used (the &ldquo;controller&rdquo;). This page says what
        we collect, why, who helps us handle it, and what your choices are. The rules for using the service are in the{' '}
        <Link href="/terms">Terms of Service</Link>.
      </p>

      <h2>What we collect</h2>
      <ul>
        <li><b>Account.</b> If you sign in, your email address and the identifier your sign-in method gives us (an email link or Google). We do not see your Google password.</li>
        <li><b>Your papers.</b> The newsletters you pick, your layout and schedule settings, and the title you give a paper.</li>
        <li><b>Delivery.</b> The address a paper is emailed to, whether it has been confirmed, and a record of each delivery (when, whether it worked, and the link to the PDF).</li>
        <li><b>Generated PDFs.</b> The PDF itself, which contains the articles you chose.</li>
        <li><b>Guests.</b> A guest paper is tied to a random token kept in your browser, not to your identity.</li>
        <li><b>Usage and errors.</b> Product analytics and error reports, as described below.</li>
      </ul>
      <p>
        If you ask us to email a paper to someone else, we also hold that address so we can send them a confirmation link first and
        honour their unsubscribe.
      </p>

      <h2>Why we use it</h2>
      <ul>
        <li>To make and print your papers and send them when you ask (needed to provide the service).</li>
        <li>To keep delivery working, prevent abuse and fix bugs (our legitimate interest in running a reliable service).</li>
        <li>To understand which parts of the site are used so we can improve them (only with your consent for the browser, see below).</li>
      </ul>
      <p>We do not sell your data and we do not use it for advertising.</p>

      <h2>Analytics and cookies</h2>
      <p>
        We use PostHog (EU cloud) for product analytics. Until you accept on the banner, the site stores nothing on your device for
        analytics and does not recognise you between visits. If you accept, it sets an identifier, can link your activity to your
        account, and may record sessions to see where people get stuck. You can change your choice any time from{' '}
        <b>Privacy choices</b> in the footer.
      </p>
      <p>
        We never send email addresses, article text, feed addresses or paper titles to analytics. Our servers also record whether
        scheduled deliveries and emails worked, keyed to your account, so we can fix delivery problems; those records contain no
        article content. Error reports are scrubbed of email addresses and links before they are sent.
      </p>

      <h2>Who handles data for us</h2>
      <ul>
        <li><b>Supabase</b>: database, sign-in and file storage.</li>
        <li><b>Resend</b>: sends the emails (your address and the link to your PDF pass through it).</li>
        <li><b>PostHog</b>: analytics and error tracking (EU cloud).</li>
        <li><b>Vercel</b> and <b>DigitalOcean</b>: host the website and the service behind it.</li>
        <li><b>Google</b>: only if you choose to sign in with it.</li>
      </ul>
      <p>
        If we start taking payments, the payment provider will handle your card details; we will not see or store them, and we
        will update this page first.
      </p>

      <h2>How long we keep it</h2>
      <ul>
        <li>Generated PDFs, and their links: {PDF_RETENTION_DAYS} days, then they are deleted.</li>
        <li>Guest papers: about {GUEST_RETENTION_DAYS} days, then they are deleted.</li>
        <li>Account, papers and delivery records: until you ask us to delete them.</li>
        <li>Analytics: kept by PostHog according to our settings there; they are tied to your account only if you accepted analytics.</li>
      </ul>

      <h2>Your rights</h2>
      <p>
        You can ask to see, correct, export or delete the data we hold about you, to object to how we use it, and to withdraw
        consent at any time. If you are in the EU or UK you can also complain to your data protection authority. Contact us at{' '}
        <Contact />; we may need to check it is really you. If you are not the account owner but someone set up emails to you,
        the unsubscribe link in each email stops them straight away.
      </p>

      <h2>Children</h2>
      <p>The service is not aimed at children under 16 and we do not knowingly collect their data.</p>

      <h2>Changes</h2>
      <p>If we change how we use personal data we will update this page and the date at the top, and tell you on the site if the change matters.</p>

      <h2>Contact</h2>
      <p>Privacy questions or requests: <Contact />.</p>
    </LegalPage>
  )
}

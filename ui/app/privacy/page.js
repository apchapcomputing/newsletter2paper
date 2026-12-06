import Link from 'next/link'

import LegalPage from '../legal/LegalPage'
import Contact from '../legal/Contact'
import { GUEST_RETENTION_TEXT, OPERATOR, PDF_RETENTION_DAYS, SERVICE } from '../../lib/legal'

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
        <li><b>Account.</b> If you sign in, your email address and the identifier your sign-in method gives us (an email link or Google). With Google we also receive the name and picture Google shares. We do not see your Google password.</li>
        <li><b>Your papers.</b> The newsletters you pick, your layout and schedule settings, and the title you give a paper.</li>
        <li><b>Delivery.</b> The address a paper is emailed to, whether it has been confirmed, and a record of each delivery: when, whether it worked, any error, and the link to the PDF. When anyone opens the link in a delivery email we record that it was opened.</li>
        <li><b>Generated PDFs.</b> The PDF itself, which contains the articles you chose.</li>
        <li><b>Guests.</b> A guest paper is tied to a random token kept in your browser, not to your identity.</li>
        <li><b>Technical data.</b> Your IP address and browser details appear in the logs of our hosting and sign-in providers and of our own server, which also logs the addresses we send delivery emails to. Those logs are kept by each provider under its own retention rules.</li>
        <li><b>Usage and errors.</b> Product analytics and error reports, as described below.</li>
      </ul>
      <p>
        If you ask us to email a paper to someone else, we also hold that address so we can send them a confirmation link first and
        offer them an unsubscribe link.
      </p>

      <h2>Why we use it</h2>
      <ul>
        <li>To make and print your papers and send them when you ask (needed to provide the service).</li>
        <li>To keep delivery working, prevent abuse and fix bugs (our legitimate interest in running a reliable service).</li>
        <li>To understand which parts of the site are used so we can improve them.</li>
      </ul>
      <p>We do not sell your data and we do not use it for advertising.</p>

      <h2>What is stored on your device</h2>
      <p>
        Some storage is needed for the site to work: sign-in session cookies, and browser storage that keeps your selected
        newsletters, settings and guest token between visits. Analytics storage depends on your choice on the consent banner,
        which you can change any time from <b>Privacy choices</b> in the footer.
      </p>

      <h2>Analytics</h2>
      <p>We use PostHog (EU cloud) for product analytics and error reports.</p>
      <ul>
        <li><b>Until you answer</b>, nothing is sent.</li>
        <li><b>If you accept</b>, an identifier is stored on your device, your activity can be linked to your account, and some sessions may be recorded so we can see where people get stuck.</li>
        <li><b>If you decline</b>, no identifier is stored (only your choice is remembered), you are not linked to your account, and no sessions are recorded. Page visits, clicks and errors are still counted without an identifier, using a one-way hash of your IP address and browser details.</li>
      </ul>
      <p>
        The events we define never include email addresses, article text, feed addresses or paper titles, and error reports are
        scrubbed of email addresses and links. Automatic click tracking can, however, record the text and address of a link you
        click, such as an article link.
      </p>
      <p>
        Whatever you choose in the browser, our servers record whether scheduled deliveries and emails worked, and when a delivery
        link is opened, keyed to the account that owns the paper. These contain no article content.
      </p>

      <h2>Who handles data for us</h2>
      <ul>
        <li><b>Supabase</b>: database, sign-in and file storage.</li>
        <li><b>Resend</b>: sends the emails (the address, the paper&rsquo;s title in the subject, and the link to your PDF pass through it).</li>
        <li><b>PostHog</b>: analytics and error tracking (EU cloud).</li>
        <li><b>Vercel</b> and <b>DigitalOcean</b>: host the website and the service behind it.</li>
        <li><b>Google</b>: if you sign in with it, and for the feedback form linked in the footer.</li>
      </ul>
      <p>
        If we start taking payments, the payment provider will handle your card details; we will not see or store them, and we
        will update this page first.
      </p>

      <h2>How long we keep it</h2>
      <ul>
        <li>Generated PDFs: the link stops working and the file is deleted {PDF_RETENTION_DAYS} days after it is made.</li>
        <li>Guest papers: deleted {GUEST_RETENTION_TEXT}.</li>
        <li>Account, papers and delivery records (which include the now-expired PDF link): until you ask us to delete them.</li>
        <li>Browser analytics: kept by PostHog according to our settings there, linked to your account only if you accepted. Server-side delivery events are keyed to your account.</li>
      </ul>

      <h2>Your rights</h2>
      <p>
        You can ask to see, correct, export or delete the data we hold about you, to object to how we use it, and to withdraw
        consent at any time. Contact us at <Contact />; we may need to check it is really you. Deleting an account is handled by
        us by hand for now, so ask rather than expecting signing out or closing a sign-in account to remove your papers and
        delivery records. If you are in the EU or UK you can also complain to your data protection authority.
      </p>
      <p>
        If you are not the account owner but someone set up emails to you, use the unsubscribe link in any of them to turn that
        paper&rsquo;s automatic delivery off. If emails to you continue, tell us at <Contact /> and we will stop them.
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

import { CONTACT_EMAIL, FEEDBACK_URL } from '../../lib/legal'

// How to reach the operator: an email address once one is configured, the feedback form until then.
export default function Contact() {
  if (CONTACT_EMAIL) return <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>
  return <a href={FEEDBACK_URL} target="_blank" rel="noopener noreferrer">the feedback form (&ldquo;Feature request&rdquo; in the footer)</a>
}

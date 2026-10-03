import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { CREDIT_DISCLOSURE, LEGAL_ADDRESS, LEGAL_OPERATOR, SUPPORT_EMAIL, TERMS_VERSION, REFUND_POLICY_VERSION } from '../lib/legal';

export function SupportContact() {
  return SUPPORT_EMAIL
    ? <a className="text-amber-400 underline underline-offset-4 break-all" href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>
    : <span className="text-amber-300">TODO: RPForge operator must provide a support email.</span>;
}

const pages = {
  terms: {
    title: 'Terms of Service', version: TERMS_VERSION,
    sections: [
      ['About RPForge', 'RPForge provides AI tools that generate FiveM scripts and roleplay content, including script conversion and other generation features. RPForge is an independent service and is not affiliated with Rockstar Games or Cfx.re. These terms apply to your account, use of the service and purchases of RPForge Credits.'],
      ['Accounts', 'Provide accurate account information, keep your login credentials secure and use only payment methods you are authorised to use. You must have legal capacity to enter this agreement, or the authorisation of a parent or guardian where applicable. If you act for an organisation, you must have authority to bind it. Notify support if you suspect unauthorised access. Email verification is required before using paid generation features.'],
      ['AI output and your responsibilities', 'AI-generated scripts and content may contain errors, security issues or incompatibilities. Review and test outputs in a safe environment before deploying them to a live server. Automated validation does not guarantee that output is correct, unique or suitable for your purpose. You are responsible for your deployment decisions and for complying with platform rules and third-party licences. This does not reduce any statutory rights concerning defective digital content or services.'],
      ['RPForge Credits', `${CREDIT_DISCLOSURE} Credits are prepaid units used for RPForge services, not a subscription, deposit or investment. Credits do not expire. Each tool shows its credit cost before generation; costs vary by feature and model tier. Credits are reserved when generation starts and retained for delivered output; failed generations release the reserved credits. Your account balance combines purchased and any promotional credits. Any refund required by law or provided under the Refund Policy is a reversal of a purchase, not a cash-redemption facility.`],
      ['Payments and delivery', 'The purchase summary identifies your package, credit quantity, one-time total and currency before Stripe Checkout. Prices are based in EUR. If Stripe offers payment in your local currency, review the converted total in Stripe before paying; your bank may apply its own fees. Stripe processes payment details. Credits are added to your account after successful payment is confirmed, which may take a short time. Promotional credits, when offered, are subject to the displayed offer and availability when payment is confirmed.'],
      ['Immediate access, cancellation and refunds', 'Before checkout, you are asked to agree to these terms and the Refund Policy and to request immediate access to your credits. Using credits for a digital service may limit or end cancellation rights for that consumed service only where the legal requirements are met. Merely checking the box or receiving unused credits is not treated as a blanket waiver of mandatory rights. The Refund Policy explains unused credits, consumed services and technical errors.'],
      ['Acceptable use, fraud and abuse', 'Do not use RPForge for unlawful activity, malware, credential theft, infringement or harm to others. Do not bypass access controls, exploit billing errors, abuse promotions, disrupt the service or use stolen payment methods. We may investigate credible fraud or abuse and restrict access where proportionate and permitted by law. Raising a good-faith refund request, complaint or payment dispute is not abuse.'],
      ['Intellectual property', 'You retain any rights you hold in your inputs. You authorise RPForge and the providers needed to operate it to process those inputs to deliver the requested service. As between you and RPForge, you may use and modify generated output to the extent permitted by law and any applicable third-party rights or licences. AI output may not attract intellectual property protection and similar output may be generated for others. RPForge retains its rights in its application, branding and underlying technology. Do not submit material you lack permission to use.'],
      ['Availability and changes', 'Availability depends on infrastructure and AI providers; maintenance, outages and service changes may occur. We do not promise uninterrupted service or that every feature or model will remain available indefinitely. Material changes affecting paid services will be communicated as required by law. Changes to these terms do not retroactively remove rights attached to earlier purchases.'],
      ['Suspension and termination', 'We may suspend or terminate access for material breaches, fraud, security threats or legal requirements, with notice and an opportunity to resolve the issue when appropriate. You may request account closure through support. Treatment of unused paid credits remains subject to the Refund Policy and applicable law, including when RPForge discontinues a paid service. Suspension or closure does not automatically forfeit mandatory refund rights.'],
      ['Liability and consumer rights', 'To the extent permitted by applicable law, RPForge is not responsible for indirect or consequential loss arising from your use of generated output or service interruptions. No provision excludes liability that cannot lawfully be excluded, including for fraud, intentional misconduct or other protected liability. Nothing in these terms removes mandatory consumer guarantees, remedies for non-conforming digital services, cancellation rights or access to competent courts. Applicable mandatory law prevails over any conflicting term.'],
      ['Contact and related policies', 'For account, payment, legal or service questions, contact the operator below. The Refund Policy and Privacy Policy are available through the links on this page.'],
    ],
  },
  refund: {
    title: 'Refund Policy', version: REFUND_POLICY_VERSION,
    sections: [
      ['Scope', 'This policy applies to prepaid RPForge Credits purchased for use in RPForge. It forms part of the Terms of Service. Credits are virtual service units and do not have cash value; this does not prevent a refund of a purchase when required by law or appropriate under this policy.'],
      ['Unused credits and cancellation', 'Unused purchased credits may be eligible for a refund, including whenever applicable law requires one. Consumers in the EU/EEA generally have a 14-day withdrawal period for distance contracts, subject to the rules and exceptions for digital content and services. Other jurisdictions may provide additional rights. Contact support with a clear statement that you wish to cancel; no particular wording is required. Receiving credits in your account alone does not automatically remove your cancellation rights.'],
      ['Credits used for services', 'Credits already used for AI generation or other delivered RPForge services are generally non-refundable, except where applicable law requires otherwise. If you expressly request performance during a withdrawal period, the law may permit a proportionate charge for services supplied, or loss of withdrawal rights when the relevant conditions are met. We do not treat the checkout checkbox as an unconditional waiver. Rights relating to defective, misdescribed or undelivered services remain available.'],
      ['Technical errors and missing delivery', 'Failed generations normally release the credits reserved for them automatically. If credits were deducted because of a verified RPForge technical error and the service was not delivered, we may restore the affected credits or issue a refund where appropriate. Any remedies required by law remain available. Include the generation ID, approximate time and a description of the problem so we can verify the deduction and delivery records.'],
      ['How to request a refund', 'Contact support using the email below. Include your account email, purchase date, package, Stripe receipt or payment reference if available, and the reason for your request. Never send your full card number, security code or password. We review payment and credit-usage records and respond through your contact email. Approved refunds are returned through the original payment method where possible, within any legally required deadline; payment-provider processing time may vary.'],
      ['Fraud, abuse and payment disputes', 'We may decline requests based on verified fraud, abuse or chargeback abuse only to the extent permitted by law. A good-faith dispute or use of consumer rights is not abuse. Refunded credits may be removed from the balance to prevent duplicate benefit, subject to applicable law. Contact support if a payment or balance appears incorrect.'],
      ['Mandatory rights', 'This policy does not limit mandatory consumer rights, statutory withdrawal periods, guarantees or remedies. Where applicable law provides greater protection, that law applies. Nothing here states that all purchases are non-refundable under all circumstances.'],
    ],
  },
  privacy: {
    title: 'Privacy Policy', version: '2026-10-03',
    sections: [
      ['Who is responsible', 'The RPForge operator identified below is responsible for processing personal data through this service. Contact the support email below for privacy questions or requests.'],
      ['Account and security information', 'RPForge stores your email address, password hash if you use a password, account and verification status, credit balance, account creation date, and Google account identifier if you choose Google sign-in. Signup IP addresses are stored for abuse review. Request IP addresses are also used for rate limiting and security. We do not add IP tracking to purchase-consent records.'],
      ['Prompts, generated content and usage', 'We store generation inputs, outputs, user and generation identifiers, timestamps, selected models, token usage and credits charged. These records support generation history, billing, error investigation and evidence of service delivery. Avoid submitting passwords, secrets or unnecessary personal data in prompts or scripts. If you pair a FiveM server, we also store server identifiers, names, hashed pairing/authentication credentials and deployment status/history. If you rate a generated script or answer our feedback survey, we store your rating, answers and any comment you write, linked to your account (and, for a rating, to that generation). We may email you once to ask for feedback about RPForge; answering is optional.'],
      ['Payment and consent records', 'Stripe processes your payment information. RPForge stores purchase and package identifiers, credit quantities, quoted and paid amounts/currencies, payment status, Stripe Checkout Session, PaymentIntent and customer identifiers when available, purchase and fulfillment times, granted credits, and your checkout acceptance text, policy versions and acceptance time. These records link purchases to your account and help resolve refunds, fraud and payment disputes. RPForge does not store full card numbers or card security codes.'],
      ['Purposes and legal bases', 'We process account, prompt, payment and usage data to perform our contract with you and supply the requested service. Security, abuse prevention, troubleshooting and defending claims are based on legitimate interests, subject to your rights. Records needed for legal obligations are processed on that basis. Where processing requires consent, you may withdraw it without affecting prior lawful processing. Accepting purchase terms is not consent to unrelated marketing. Optional feedback you give us, and the one-time email asking for it, are processed on the basis of our legitimate interest in improving the service.'],
      ['Providers and sharing', 'Information is shared with providers as needed to operate RPForge: Stripe for payments; Anthropic for features powered by its AI models; the configured AI inference service for other generation features; Google if you use Google sign-in; and hosting (Vercel), database and configured transactional email providers (Resend or SendGrid). Prompts and relevant conversation or script context are sent to the provider delivering the selected feature. Necessary payment and service-delivery evidence may be shared with Stripe, payment networks, advisers or authorities for disputes or legal obligations.'],
      ['Browser storage and analytics', 'The application uses local storage for your login token, cached account details and language preference. Logging out removes the stored login token and account details. These support authentication and the interface and are not advertising cookies. We also use Vercel Web Analytics, which counts page views without cookies and without cross-site identifiers. To measure how long visits last, each browser tab keeps a random visit identifier in session storage (cleared when the tab closes) and periodically tells our server that the tab is open and in use; we store that identifier, the start time of the visit, last activity time and active duration, the pages of this site you open during the visit (the page address without query parameters) and the time spent on each, key actions such as starting a build or opening checkout, error messages shown to you, and your account identifier if you are signed in. We use this to understand where visitors run into problems. It never includes your prompts or generated scripts, and we do not store your IP address or browser details for this. Google sign-in, Stripe Checkout and hosting providers may process technical information under their own policies.'],
      ['Retention and security', 'Records are retained for the account and service purposes described above and as necessary for applicable accounting, legal, fraud-prevention and dispute requirements. Retention depends on the record type, account status and unresolved obligations or claims. RPForge uses password/token hashing, authenticated access and restricted administrative functions. No system can guarantee absolute security.'],
      ['International processing', 'Service providers may process information outside your country, including outside the EEA. Where data-protection law requires safeguards for international transfers, appropriate safeguards must apply, such as an adequacy decision or standard contractual clauses. Contact the operator for information about the safeguards applicable to your data.'],
      ['Your rights', 'Depending on applicable law, you may request access, correction, deletion, restriction, portability or object to processing, including processing based on legitimate interests. Some records may need to be retained for legal obligations or claims. Contact support to exercise your rights; we may need to verify your identity. You may complain to the data-protection authority in your place of residence, work or the alleged infringement.'],
      ['Updates', 'We will update this notice when relevant practices change and provide additional notice where required. The Last Updated date identifies this version.'],
    ],
  },
};

export default function Legal({ page }: { page: keyof typeof pages }) {
  const content = pages[page];
  // Title, description and canonical come from RouteSeo (src/lib/seo.ts).
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [content.title]);
  return (
    <article className="max-w-3xl mx-auto px-4 py-12 sm:py-16 text-gray-300 leading-relaxed">
      <h1 className="font-display text-3xl sm:text-4xl font-black text-white mb-3">{content.title}</h1>
      <p className="text-sm text-gray-400 mb-6">Last Updated: {content.version}</p>
      <nav aria-label="Legal policies" className="flex flex-wrap gap-x-6 gap-y-3 text-amber-400 underline underline-offset-4 mb-10">
        <Link to="/terms">Terms of Service</Link><Link to="/refund-policy">Refund Policy</Link><Link to="/privacy">Privacy Policy</Link>
      </nav>
      <div className="space-y-8">
        {content.sections.map(([heading, text]) => (
          <section key={heading}>
            <h2 className="font-display text-xl font-bold text-white mb-2">{heading}</h2>
            <p>{text}</p>
          </section>
        ))}
        <section className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5 space-y-2">
          <h2 className="font-display text-xl font-bold text-white">Operator and support</h2>
          <p><SupportContact /></p>
        </section>
      </div>
    </article>
  );
}

import type { BillingTranslations } from './types_billing'

// Billing copy shared by the thread and composer, spread into en.ts.
export const enBilling: BillingTranslations = {
  freePlanLimit: {
    title: "You've reached the free limit",
    body: time =>
      (time ? `Your free usage resets at ${time}. ` : '') +
      'The Nous server limit is unchanged. Continue with your own API key or a local model.',
    status: time => (time ? `Free limit reached · Resets at ${time}` : 'Free limit reached'),
    viewPlans: 'Use your own model',
    sendWhenResets: 'Send when it resets',
    sendsAt: time => `Sends at ${time}`,
    welcomeBack: 'Welcome back! Would you like me to send your previous prompt?',
    sendPrompt: 'Send previous prompt'
  },
  billingBlock: {
    titleNous: 'Out of Nous credits',
    titleProvider: provider => `Out of credits — ${provider}`,
    fallbackMessage: 'Your account is out of credits. Add credits to keep going.',
    openBilling: 'Open billing',
    addCredits: 'Add credits',
    dismiss: 'Dismiss'
  }
}

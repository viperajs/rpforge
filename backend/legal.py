"""Versioned checkout wording. Keep in sync with frontend-react/src/lib/legal.ts.

Retain released legal page source in version control when publishing a new version.
Acceptance is recorded by the server; never inferred for historical purchases.
"""

TERMS_VERSION = "2026-10-18"
REFUND_POLICY_VERSION = "2026-10-18"
CONSENT_TEXT = (
    "I agree to the Terms of Service and Refund Policy and request immediate access "
    "to the purchased digital credits. I understand that once credits are used, my "
    "right to cancel or receive a refund for the consumed digital service may be "
    "limited or lost, subject to applicable law."
)

# The monthly subscription's checkout box (2026-10-18): the same agreement plus
# the renewal and expiry a one-time pack doesn't have.
SUBSCRIPTION_CONSENT_TEXT = (
    "I agree to the Terms of Service and Refund Policy and request immediate access "
    "to the plan's digital credits. I understand that the plan renews every month at "
    "the price shown until I cancel it, that subscription credits I don't use expire "
    "at the end of each month except the carry-over described in the Terms, and that "
    "once credits are used, my right to cancel or receive a refund for the consumed "
    "digital service may be limited or lost, subject to applicable law."
)

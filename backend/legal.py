"""Versioned checkout wording. Keep in sync with frontend-react/src/lib/legal.ts.

Retain released legal page source in version control when publishing a new version.
Acceptance is recorded by the server; never inferred for historical purchases.
"""

TERMS_VERSION = "2026-10-18"
REFUND_POLICY_VERSION = "2026-10-18"
# Credits v2 (2027-01-01): the Terms describe usage-based credits, the three
# monthly plans and their rollover (one month's credits, once). A checkout on
# a server that has switched records this version; the site shows that text
# only once the server says it is live (frontend pages/Legal.tsx).
TERMS_VERSION_V2 = "2027-01-01"


def terms_version(v2_live: bool) -> str:
    """The Terms a checkout made now agrees to."""
    return TERMS_VERSION_V2 if v2_live else TERMS_VERSION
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

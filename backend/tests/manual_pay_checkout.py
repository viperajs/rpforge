"""Pay a Stripe test-mode Checkout page with the 4242 test card, headless.

Run with a Python that has Playwright (system python3 here); the subscription
simulation (manual_stripe_simulation.py) calls it as a subprocess:

    python3 tests/manual_pay_checkout.py <checkout_url> <return_url_prefix>

Exits 0 once Stripe sends the browser back to <return_url_prefix>. Test mode
only: a live checkout URL is refused.
"""
import sys

from playwright.sync_api import sync_playwright

url, back = sys.argv[1], sys.argv[2]
if "/c/pay/cs_test_" not in url:
    sys.exit("refusing: not a Stripe test-mode checkout URL")

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(locale="en-US")
    page.goto(url, wait_until="domcontentloaded")
    # A card payment method tab exists when several methods are offered.
    for sel in ('[data-testid="card-accordion-item-button"]', 'button:has-text("Card")'):
        if page.locator(sel).count():
            try:
                page.locator(sel).first.click(timeout=3000)
            except Exception:
                pass
            break
    page.wait_for_selector("#cardNumber", timeout=60000)
    page.fill("#cardNumber", "4242 4242 4242 4242")
    page.fill("#cardExpiry", "12 / 34")
    page.fill("#cardCvc", "123")
    if page.locator("#billingName").count():
        page.fill("#billingName", "Test Buyer")
    if page.locator("#billingCountry").count():
        page.select_option("#billingCountry", "BG")
    if page.locator("#billingPostalCode").count() and page.locator("#billingPostalCode").is_visible():
        page.fill("#billingPostalCode", "1000")
    # Stripe may offer to save the card with Link; leave that off.
    if page.locator("#enableStripePass").count():
        try:
            page.uncheck("#enableStripePass", timeout=2000)
        except Exception:
            pass
    page.locator('[data-testid="hosted-payment-submit-button"], .SubmitButton').first.click()
    page.wait_for_url(lambda u: u.startswith(back), timeout=120000)
    print("paid", page.url.split("?")[0])
    browser.close()

"""Consent, real endpoint contract, fulfillment evidence and race regression tests."""
import asyncio
import concurrent.futures
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from models import Base, Purchase, User, StripeEvent, Generation, get_db
from legal import TERMS_VERSION, REFUND_POLICY_VERSION, CONSENT_TEXT
from test_credits import make_session, make_user, checkout_event
import main
import pricing
import stripe_handler
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)


class PurchaseEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db)
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        # The checkout return URLs below must be on our frontend
        # (main._is_frontend_url); this deployment's frontend is example.com.
        self._frontend = patch.dict(os.environ, {"APP_FRONTEND_URL": "https://example.com"})
        self._frontend.start()
        # Pin the launch promo as ended so these run on regular prices whatever
        # today's date is (tests/test_pricing.py covers the launch-price path).
        self.old_promo_end = pricing.LAUNCH_PROMO_ENDS_AT
        pricing.LAUNCH_PROMO_ENDS_AT = pricing._parse_iso('2000-01-01T00:00:00Z')
        self.body = dict(pack='starter', amount=499, credits=10, currency='eur', terms_accepted=True,
                         terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION,
                         success_url='https://example.com/pricing?success=1',
                         cancel_url='https://example.com/pricing')

    def tearDown(self):
        main.app.dependency_overrides.clear()
        main.LAUNCH_BONUS_LIMIT = self.old_limit
        self._frontend.stop()
        pricing.LAUNCH_PROMO_ENDS_AT = self.old_promo_end
        self.db.close()
        self.engine.dispose()

    def start_purchase(self):
        with patch('stripe_handler.stripe.checkout.Session.create', return_value=SimpleNamespace(id='cs_new', url='https://checkout.stripe.com/test')) as create:
            response = self.client.post('/credits/purchase', json=self.body)
        self.assertEqual(response.status_code, 200, response.text)
        return self.db.query(Purchase).one(), create.call_args.kwargs

    def paid_event(self, purchase):
        event = checkout_event(self.user.id, 10)
        event['created'] = 1788861600
        event['data']['object']['id'] = 'cs_new'
        event['data']['object']['metadata']['purchase_id'] = purchase.id
        return event

    def test_missing_false_or_coerced_consent_never_contacts_stripe(self):
        for value in (None, False, 'true', 1):
            body = dict(self.body)
            if value is None:
                body.pop('terms_accepted')
            else:
                body['terms_accepted'] = value
            with patch('stripe_handler.stripe.checkout.Session.create') as create:
                response = self.client.post('/credits/purchase', json=body)
                self.assertIn(response.status_code, (400, 422))
                create.assert_not_called()
        self.assertEqual(self.db.query(Purchase).count(), 0)

    def test_stale_policy_or_price_blocked(self):
        for field, value in [('terms_version', 'old'), ('refund_policy_version', 'old'), ('amount', 1), ('amount', 500), ('currency', 'usd'), ('credits', 150)]:
            with patch('stripe_handler.stripe.checkout.Session.create') as create:
                response = self.client.post('/credits/purchase', json={**self.body, field: value})
                self.assertEqual(response.status_code, 409)
                create.assert_not_called()

    def test_checkout_and_complete_evidence(self):
        purchase, args = self.start_purchase()
        self.assertEqual(purchase.user_id, self.user.id)
        self.assertTrue(purchase.terms_accepted)
        self.assertEqual(purchase.terms_version, TERMS_VERSION)
        self.assertEqual(purchase.refund_policy_version, REFUND_POLICY_VERSION)
        self.assertEqual(purchase.consent_text, CONSENT_TEXT)
        self.assertIsNotNone(purchase.accepted_at)
        self.assertEqual(purchase.stripe_session_id, 'cs_new')
        self.assertEqual(purchase.payment_status, 'pending')
        self.assertEqual(purchase.credits_granted, 0)
        self.assertEqual(args['metadata']['purchase_id'], purchase.id)
        self.assertEqual(args['payment_intent_data']['metadata'], args['metadata'])
        self.assertEqual(args['line_items'][0]['price_data']['unit_amount'], 499)
        self.assertEqual(args['mode'], 'payment')
        self.assertEqual(args['payment_method_types'], ['card'])
        self.assertEqual(args['idempotency_key'], 'rpforge-purchase-' + purchase.id)
        event = self.paid_event(purchase)
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.db.refresh(purchase)
        self.assertEqual((purchase.pack, purchase.credits_purchased, purchase.amount, purchase.currency), ('starter', 10, 499, 'eur'))
        self.assertEqual((purchase.amount_paid, purchase.paid_currency, purchase.credits_granted), (499, 'eur', 10))
        self.assertEqual(purchase.stripe_payment_intent_id, 'pi_evt_1')
        self.assertEqual(purchase.stripe_customer_id, 'cus_1')
        self.assertEqual(purchase.payment_status, 'paid')
        self.assertIsNotNone(purchase.purchased_at)
        self.assertIsNotNone(purchase.granted_at)

    def test_different_event_same_session_grants_once(self):
        purchase, _ = self.start_purchase()
        event = self.paid_event(purchase)
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        event['id'] = 'evt_other'
        event['type'] = 'checkout.session.async_payment_succeeded'
        self.assertFalse(main._apply_credit_purchase(self.db, event))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 10)
        self.assertEqual(self.db.query(Purchase).count(), 1)

    def test_adaptive_pricing_keeps_base_and_presented_amounts(self):
        purchase, _ = self.start_purchase()
        event = self.paid_event(purchase)
        event['data']['object']['presentment_details'] = {
            'presentment_amount': 600, 'presentment_currency': 'usd',
        }
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.db.refresh(purchase)
        self.assertEqual((purchase.amount_paid, purchase.paid_currency), (499, 'eur'))
        self.assertEqual((purchase.presentment_amount, purchase.presentment_currency), (600, 'usd'))

    def test_unpaid_missing_status_and_no_payment_required_grant_nothing(self):
        for status in ('unpaid', 'no_payment_required', None):
            event = checkout_event(self.user.id, 10)
            event['data']['object']['payment_status'] = status
            self.assertFalse(main._apply_credit_purchase(self.db, event))
        self.assertEqual(self.user.credits, 0)
        self.assertEqual(self.db.query(StripeEvent).count(), 0)

    def test_unpaid_then_paid_is_fulfilled(self):
        purchase, _ = self.start_purchase()
        event = self.paid_event(purchase)
        event['data']['object']['payment_status'] = 'unpaid'
        self.assertFalse(main._apply_credit_purchase(self.db, event))
        event['data']['object']['payment_status'] = 'paid'
        self.assertTrue(main._apply_credit_purchase(self.db, event))

    def test_mismatched_amount_or_metadata_never_grants(self):
        purchase, _ = self.start_purchase()
        for field, value in [('amount_total', 1), ('currency', 'usd')]:
            event = self.paid_event(purchase)
            event['data']['object'][field] = value
            with self.assertRaises(RuntimeError):
                main._apply_credit_purchase(self.db, event)
            self.db.rollback()
        event = self.paid_event(purchase)
        event['data']['object']['metadata']['credits'] = '150'
        with self.assertRaises(RuntimeError):
            main._apply_credit_purchase(self.db, event)
        self.db.rollback()
        self.assertEqual(self.user.credits, 0)

    def test_legacy_checkout_has_unknown_consent(self):
        self.assertTrue(main._apply_credit_purchase(self.db, checkout_event(self.user.id, 10)))
        purchase = self.db.query(Purchase).one()
        self.assertIsNone(purchase.terms_accepted)
        self.assertIsNone(purchase.accepted_at)
        self.assertIsNone(purchase.terms_version)

    def test_stripe_failure_keeps_consent_but_grants_nothing(self):
        with patch('stripe_handler.stripe.checkout.Session.create', side_effect=RuntimeError('test timeout')):
            response = self.client.post('/credits/purchase', json=self.body)
        self.assertEqual(response.status_code, 500)
        purchase = self.db.query(Purchase).one()
        self.assertTrue(purchase.terms_accepted)
        self.assertEqual(purchase.credits_granted, 0)
        self.assertEqual(purchase.payment_status, 'pending')

    def test_transaction_rolls_back_all_evidence_and_balance(self):
        purchase, _ = self.start_purchase()
        with patch.object(self.db, 'commit', side_effect=RuntimeError('test database failure')):
            with self.assertRaises(RuntimeError):
                main._apply_credit_purchase(self.db, self.paid_event(purchase))
        self.db.rollback()
        self.db.refresh(purchase)
        self.assertIsNone(purchase.granted_at)
        self.assertEqual(self.user.credits, 0)
        self.assertEqual(self.db.query(StripeEvent).count(), 0)
        self.assertTrue(main._apply_credit_purchase(self.db, self.paid_event(purchase)))

    def test_purchase_then_usage_reuses_existing_generation_evidence(self):
        purchase, _ = self.start_purchase()
        main._apply_credit_purchase(self.db, self.paid_event(purchase))
        main._reserve_credits(self.db, self.user, cost=4)
        gen = main._save_generation(self.db, self.user, 'script', {}, {'files': []}, credits_cost=4)
        self.assertEqual((gen.user_id, gen.credits_charged), (purchase.user_id, 4))
        self.assertIsNotNone(gen.created_at)
        self.assertEqual(self.user.credits, 6)

    def test_catalog_has_currency(self):
        response = self.client.get('/credits/packs')
        self.assertEqual(response.json()['starter']['currency'], 'eur')

    def test_catalog_and_checkout_use_updated_prices_for_every_pack(self):
        catalog = self.client.get('/credits/packs').json()
        for pack, amount, credits in [('starter', 499, 10), ('builder', 1999, 50)]:
            with self.subTest(pack=pack):
                self.assertEqual(catalog[pack]['amount_cents'], amount)
                with patch('stripe_handler.stripe.checkout.Session.create', return_value=SimpleNamespace(id='cs_' + pack, url='https://checkout.stripe.com/test')) as create:
                    response = self.client.post('/credits/purchase', json={**self.body, 'pack': pack, 'amount': amount, 'credits': credits})
                self.assertEqual(response.status_code, 200, response.text)
                price = create.call_args.kwargs['line_items'][0]['price_data']
                self.assertEqual((price['unit_amount'], price['currency']), (amount, 'eur'))

    def test_the_retired_studio_pack_cannot_be_bought(self):
        with patch('stripe_handler.stripe.checkout.Session.create') as create:
            response = self.client.post('/credits/purchase', json={**self.body, 'pack': 'studio', 'amount': 5499, 'credits': 150})
        self.assertEqual(response.status_code, 400)
        create.assert_not_called()

    def test_frontend_versions_and_consent_match(self):
        source = (Path(__file__).resolve().parents[2] / 'frontend-react/src/lib/legal.ts').read_text()
        self.assertIn(f"TERMS_VERSION = '{TERMS_VERSION}'", source)
        self.assertIn(f"REFUND_POLICY_VERSION = '{REFUND_POLICY_VERSION}'", source)
        end = source.split("CONSENT_END = '", 1)[1].split("';", 1)[0]
        self.assertEqual('I agree to the Terms of Service and Refund Policy' + end, CONSENT_TEXT)


class PurchaseRaceTest(unittest.TestCase):
    def test_concurrent_distinct_events_same_session(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine('sqlite:///' + directory + '/test.db', connect_args={'check_same_thread': False})
            Base.metadata.create_all(engine)
            # Additive schema creation can run twice without changing balances.
            Base.metadata.create_all(engine)
            self.assertIn('purchases', inspect(engine).get_table_names())
            factory = sessionmaker(bind=engine)
            with factory() as db:
                user = make_user(db)
                user_id = user.id
                db.add(Purchase(id='race', user_id=user_id, pack='starter', credits_purchased=10,
                                amount=499, currency='eur', stripe_session_id='cs_race'))
                db.commit()
            barrier = threading.Barrier(2)
            old_limit = main.LAUNCH_BONUS_LIMIT
            main.LAUNCH_BONUS_LIMIT = 0
            def deliver(i):
                with factory() as db:
                    event = checkout_event(user_id, 10, event_id='evt_race_' + str(i))
                    event['data']['object']['id'] = 'cs_race'
                    event['data']['object']['metadata']['purchase_id'] = 'race'
                    barrier.wait()
                    return main._apply_credit_purchase(db, event)
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(deliver, range(2)))
                self.assertEqual(sorted(results), [False, True])
                with factory() as db:
                    self.assertEqual(db.get(User, user_id).credits, 10)
                    self.assertEqual(db.query(Purchase).one().credits_granted, 10)
            finally:
                main.LAUNCH_BONUS_LIMIT = old_limit
                engine.dispose()


if __name__ == '__main__':
    unittest.main(verbosity=2)

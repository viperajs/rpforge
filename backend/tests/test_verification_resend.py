"""Resending the verification email: login required, throttled, token never
in the response. Run directly:  python3 tests/test_verification_resend.py"""
import os
import sys
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.dirname(__file__))
from test_google_login import _client
from models import User
from auth import create_access_token
from rate_limit import login_limiter


class VerificationTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client()
        self.main.verification_resend_limiter.reset()
        login_limiter.reset()
        with self.Session() as db:
            user = User(email='verify@example.com', password_hash='unused', email_verified=False, credits=7)
            db.add(user)
            db.commit()
            self.uid = user.id
        self.headers = {'Authorization': 'Bearer ' + create_access_token({'sub': self.uid})}

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def test_requires_authentication(self):
        with patch.object(self.main, 'send_verification_email', new_callable=AsyncMock) as send:
            self.assertIn(self.client.post('/auth/resend-verification').status_code, (401, 403))
            send.assert_not_called()

    def test_resend_throttled_without_exposing_token(self):
        with patch.object(self.main, 'send_verification_email', new_callable=AsyncMock, return_value=True) as send:
            response = self.client.post('/auth/resend-verification', headers=self.headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {'ok': True, 'email_verified': False})
            send.assert_awaited_once()
            response = self.client.post('/auth/resend-verification', headers=self.headers)
            self.assertEqual(response.status_code, 429)
            self.assertIn('retry-after', response.headers)
        with self.Session() as db:
            user = db.get(User, self.uid)
            self.assertFalse(user.email_verified)
            self.assertEqual(user.credits, 7)

    def test_delivery_failure(self):
        with patch.object(self.main, 'send_verification_email', new_callable=AsyncMock, return_value=False):
            self.assertEqual(self.client.post('/auth/resend-verification', headers=self.headers).status_code, 503)

    def test_verified_account_does_not_send(self):
        with self.Session() as db:
            db.get(User, self.uid).email_verified = True
            db.commit()
        with patch.object(self.main, 'send_verification_email', new_callable=AsyncMock) as send:
            self.assertTrue(self.client.post('/auth/resend-verification', headers=self.headers).json()['email_verified'])
            send.assert_not_called()

    def test_google_verifies_matching_existing_accounts(self):
        for linked in (False, True):
            with self.subTest(linked=linked):
                with self.Session() as db:
                    user = db.get(User, self.uid)
                    user.email_verified = False
                    user.google_sub = 'G1' if linked else None
                    db.commit()
                claims = {'sub': 'G1', 'email': 'verify@example.com', 'email_verified': True}
                with patch.object(self.main, 'verify_google_id_token', return_value=claims):
                    response = self.client.post('/auth/google', json={'credential': 'mock'})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()['user']['email_verified'])
                # Google verifying the account grants the signup bonus — once:
                # the second pass re-verifies without a second grant.
                self.assertEqual(response.json()['user']['credits'], 7 + self.main.SIGNUP_FREE_CREDITS)

    def test_google_changed_email_does_not_verify_stored_address(self):
        with self.Session() as db:
            db.get(User, self.uid).google_sub = 'G1'
            db.commit()
        claims = {'sub': 'G1', 'email': 'different@example.com', 'email_verified': True}
        with patch.object(self.main, 'verify_google_id_token', return_value=claims):
            response = self.client.post('/auth/google', json={'credential': 'mock'})
        self.assertFalse(response.json()['user']['email_verified'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

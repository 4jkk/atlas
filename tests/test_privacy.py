import os
import unittest
from unittest.mock import Mock, patch

import keyring
from keyring.backends.null import Keyring

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request

from atlas.gmail import TOKEN, CredentialStoreError, GoogleConnection, protected_keyring
from atlas.model import ChatModel, validate_endpoint


class PrivacyTests(unittest.TestCase):
    def test_unprotected_keyring_is_rejected(self):
        with patch.object(keyring, "get_keyring", return_value=Keyring()):
            with self.assertRaises(CredentialStoreError):
                protected_keyring(keyring)

    def test_expired_google_credentials_refresh_with_protected_transport(self):
        connection = GoogleConnection.__new__(GoogleConnection)
        connection.client_id = "test-client"
        connection.credentials = Mock()
        connection.request = Request
        connection.refresh_error = RefreshError
        connection.transport_error = TransportError
        connection.save = Mock()
        credentials = connection.credentials.from_authorized_user_info.return_value
        credentials.client_id = connection.client_id
        credentials.token_uri = TOKEN
        credentials.refresh_token = "test-refresh-token"
        credentials.valid = False
        credentials.to_json.return_value = "{}"

        def refresh(request):
            self.assertFalse(request.session.trust_env)
            self.assertEqual(request.session.max_redirects, 0)

        credentials.refresh.side_effect = refresh
        account = {"credentials": {}, "scopes": []}
        self.assertIs(connection.authorized_credentials(account), credentials)
        credentials.refresh.assert_called_once()
        connection.save.assert_called_once_with(account)

    def test_local_model_default(self):
        with patch.dict(os.environ, {"ATLAS_MODEL": "test"}, clear=True):
            model = ChatModel.from_env()
            try:
                self.assertEqual(str(model.client.base_url), "http://127.0.0.1:8080/v1/")
            finally:
                model.client.close()

    def test_remote_requires_explicit_opt_in_and_tls(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                validate_endpoint("https://example.com/v1")
            with patch.dict(os.environ, {"ATLAS_ALLOW_REMOTE_MODEL": "1"}):
                validate_endpoint("https://example.com/v1")
                with self.assertRaises(ValueError):
                    validate_endpoint("http://example.com/v1")

    def test_embedded_credentials_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_endpoint("http://user:password@localhost:8080/v1")


if __name__ == "__main__":
    unittest.main()

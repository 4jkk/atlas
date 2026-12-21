import os
import unittest
from unittest.mock import patch

import keyring
from keyring.backends.null import Keyring

from atlas.gmail import CredentialStoreError, protected_keyring
from atlas.model import ChatModel, validate_endpoint


class PrivacyTests(unittest.TestCase):
    def test_unprotected_keyring_is_rejected(self):
        with patch.object(keyring, "get_keyring", return_value=Keyring()):
            with self.assertRaises(CredentialStoreError):
                protected_keyring(keyring)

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

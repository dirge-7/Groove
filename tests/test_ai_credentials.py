import os
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from PyQt5.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from common.ai import credentials as vault
from View.ai_playlist_interface.ai_model_config_dialog import AIModelConfigDialog, modelOptions
from common.config import config


class CredentialTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.store = {}
        self.url = 'https://example.invalid/v1'
        for item, value in [(config.aiBaseUrl, self.url), (config.aiModel, 'model')]:
            self.addCleanup(setattr, item, 'value', item.value)
            item.value = value
        for mock in (patch.object(config, 'save'), patch.object(vault, 'win32cred', True),
                     patch.object(vault, 'read_key', side_effect=lambda u: self.store.get(vault.target(u), '')),
                     patch.object(vault, 'update_key', side_effect=lambda u,k: self.store.update({vault.target(u):k})),
                     patch.dict(os.environ, GROOVE_LLM_API_KEY='env-test')):
            mock.start()
            self.addCleanup(mock.stop)

    def test_remember_replace_clear(self):
        for key in ('test-one', 'test-two'):
            d = AIModelConfigDialog('')
            d.apiKey.setText(key)
            d.remember.setChecked(True)
            d._save()
            self.assertTrue(d.result())
            self.assertEqual(d.sessionKey, '')
            self.assertEqual(modelOptions('').apiKey, key)
            self.assertNotIn(key, str(config.toDict()))
        d = AIModelConfigDialog('')
        self.assertTrue(d.remember.isChecked())
        self.assertEqual(d.apiKey.text(), '')
        d.clearKey.click()
        d.reject()
        self.assertEqual(modelOptions('').apiKey, 'test-two')
        d = AIModelConfigDialog('')
        d.clearKey.click()
        d._save()
        self.assertEqual(modelOptions('').apiKey, 'env-test')

    def test_change_address(self):
        self.store[vault.target(self.url)] = 'stored'
        d = AIModelConfigDialog('')
        self.assertEqual(d._options().apiKey, 'stored')
        d.apiKey.setText('replacement')
        d.baseUrl.setText('https://other.invalid')
        self.assertEqual(d._options().apiKey, 'env-test')
        self.assertFalse(d.remember.isChecked())

    def test_session_only(self):
        d = AIModelConfigDialog('temporary')
        d._save()
        self.assertEqual(modelOptions(d.sessionKey).apiKey, 'temporary')
        self.assertFalse(self.store)

    def test_write_failure(self):
        d = AIModelConfigDialog('')
        d.apiKey.setText('temporary')
        d.remember.setChecked(True)
        vault.update_key.side_effect = vault.VaultError()
        d._save()
        self.assertFalse(d.result())
        self.assertNotIn('temporary', d.status.text())

    def test_no_implicit_environment_save(self):
        d = AIModelConfigDialog('')
        d.remember.setChecked(True)
        d._save()
        self.assertFalse(d.result())
        self.assertFalse(self.store)


class WindowsCredentialAdapterTests(TestCase):
    def test_unicode_write_and_binary_read(self):
        with patch.object(vault, 'win32cred') as backend:
            vault.update_key('https://example.invalid', 'test-key')
            record = backend.CredWrite.call_args[0][0]
            self.assertEqual(record['CredentialBlob'], 'test-key')
            backend.CredRead.return_value = {'CredentialBlob': 'test-key'.encode('utf-16-le')}
            self.assertEqual(vault.read_key('https://example.invalid'), 'test-key')

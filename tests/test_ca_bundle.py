import os
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch

from app import ca_bundle
from app.poller import Poller
from app.tray import human_status
from main import _default_config, _build_states


class CertificateRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.folder.cleanup)
        self.config = patch('app.ca_bundle._config_dir', return_value=self.folder.name)
        self.config.start()
        self.addCleanup(self.config.stop)
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_recovers_without_extraction_directory(self):
        with patch('certifi.where', side_effect=OSError('extraction removed')):
            path = Path(ca_bundle.verification_bundle())
            original = path.read_bytes()
            for _ in range(100):
                path.unlink()
                recovered = ca_bundle.verification_bundle()
                self.assertEqual(Path(recovered).read_bytes(), original)
            context = ssl.create_default_context(cafile=recovered)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)

    def test_custom_ca_override_is_preserved(self):
        with patch.dict(os.environ, {'REQUESTS_CA_BUNDLE': 'corporate.pem'}):
            self.assertEqual(ca_bundle.verification_bundle(), 'corporate.pem')

    def test_poll_recovers_after_file_error(self):
        cfg = _default_config()
        states = _build_states(cfg) + _build_states(cfg)
        poller = Poller(cfg, states)
        states[0].has_data = True
        states[0].status = 'completed'
        states[0].conclusion = 'success'
        with patch('app.poller.requests.get') as get:
            response = get.return_value
            response.status_code = 200
            response.json.return_value = {'workflow_runs': []}
            get.side_effect = [OSError('missing CA file'), response, response, response]
            poller.poll_once()
            self.assertEqual(get.call_count, 2)
            self.assertEqual(states[0].conclusion, 'success')
            self.assertIn('missing CA file', human_status(states[0]))
            poller.poll_once()
            self.assertTrue(all(st.error is None for st in states))
            self.assertTrue(Path(get.call_args.kwargs['verify']).is_file())

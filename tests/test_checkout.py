import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agentpilot.checkout import Checkout


class CheckoutTests(unittest.TestCase):
    def test_validation_consent_and_single_use(self):
        with tempfile.TemporaryDirectory() as folder:
            checkout = Checkout()
            for url in ('http://github.com/a/b', 'https://github.com.evil/a/b', 'https://user:secret@github.com/a/b', 'https://github.com/a/../b', 'https://github.com/a/-bad', 'https://github.com/a/b?token=secret'):
                with self.subTest(url=url), self.assertRaises(ValueError): checkout.prepare(url, folder)
            plan = checkout.prepare('https://github.com/example/project', folder)
            self.assertEqual(plan['destination'], str(Path(folder).resolve() / 'project'))
            with self.assertRaises(ValueError): checkout.start(plan['id'], False)
            with self.assertRaises(ValueError): checkout.start('wrong', True)
            with patch('agentpilot.checkout.shutil.which', return_value='/usr/bin/git'), patch('agentpilot.checkout.subprocess.run') as run:
                checkout.start(plan['id'], True)
                deadline = time.monotonic() + 3
                while checkout.snapshot()['status'] == 'running' and time.monotonic() < deadline: time.sleep(.01)
                self.assertEqual(checkout.snapshot()['status'], 'finished')
                args = run.call_args.args[0]
                self.assertIn('credential.helper=', args)
                self.assertIn('http.followRedirects=false', args)
                self.assertIn('protocol.file.allow=never', args)
                self.assertEqual(run.call_args.kwargs['env']['GIT_CONFIG_GLOBAL'], os.devnull)
                self.assertEqual(run.call_args.kwargs['env']['GIT_TERMINAL_PROMPT'], '0')
            with self.assertRaises(ValueError): checkout.start(plan['id'], True)
            with self.assertRaises(ValueError): checkout.prepare('https://github.com/example/project', folder)

    def test_revocation_invalidates_prepared_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            checkout = Checkout(); plan = checkout.prepare('https://github.com/example/project', folder)
            checkout.revoke()
            with self.assertRaises(ValueError): checkout.start(plan['id'], True)
            self.assertFalse((Path(folder) / 'project').exists())

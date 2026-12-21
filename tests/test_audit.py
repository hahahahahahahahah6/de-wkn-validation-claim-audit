import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from de_wkn_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('WKN', 'German WKN', 'Germany WKN', 'DE WKN', 'Wertpapierkennnummer', 'WPKN', 'German WPK', 'securities WPK', 'WPK for German securities', 'de.wkn'):
            self.assertEqual(claims('We validate ' + subject), (True, False))
            self.assertEqual(claims(subject + ' is verified'), (True, False))
            self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate securities identification code', 'We check WPK'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate WKN\n```\n~~~\ncheck DE WKN\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.de.wkn\nstdnum.de.wkn.validate(x)', 'import stdnum.de.wkn as c\nc.is_valid(x)', 'from stdnum.de import wkn\nwkn.validate(x)', 'from stdnum.de import wkn as c\nc.validate(x)', 'from stdnum.de.wkn import validate as v\nv(x)', 'validate_de_wkn(x)', 'is_valid_de_wkn(x)', 'check_german_wkn(x)', 'verify_wertpapierkennnummer(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.de.wkn import validate\nvalidate = other\nvalidate(x)', 'from stdnum.de import wkn as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.de.vat', 'stdnum.de.stnr', 'stdnum.de.idnr', 'stdnum.de.leitweg', 'stdnum.de.handelsregisternummer', 'stdnum.isin'):
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_de_wkn\nvalidate_de_wkn(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate German WKN.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.de.wkn import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'de_wkn_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-de-wkn-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate German WKN.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.de.wkn import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-de-wkn-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check German WKN.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'de_wkn_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        result = subprocess.run([sys.executable, '-m', 'de_wkn_validation_claim_audit', 'audit', str(ROOT)], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.de import wkn as m
        for name in ('compact', 'validate', 'is_valid', 'to_isin'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('format', 'calc_check_digit', 'calc_check_digits', 'checksum', 'info', 'split', 'mask', 'get_state'):
            self.assertFalse(hasattr(m, name))

    def test_values(self):
        from stdnum.de import wkn as m
        for value, expected in (('A0MNRK', 'A0MNRK'), ('a0mnrk', 'A0MNRK'), (' A0MNRK ', 'A0MNRK'), ('A0 MNRK', 'A0MNRK'), ('123456', '123456'), ('000000', '000000'), ('ZZZZZZ', 'ZZZZZZ'), ('SKWM02', 'SKWM02')):
            with self.subTest(value=value):
                self.assertEqual(m.validate(value), expected)
                self.assertTrue(m.is_valid(value))
        for value, expected in (('a0 mnrk', 'A0MNRK'), ('A0-MNRK', 'A0-MNRK'), (' 123456 ', '123456')):
            self.assertEqual(m.compact(value), expected)
        self.assertEqual(m.to_isin('SKWM02'), 'DE000SKWM021')
        self.assertEqual(m.to_isin('AOMNRK'), 'DE000AOMNRK5')

    def test_errors(self):
        from stdnum.de import wkn as m
        from stdnum.exceptions import InvalidFormat, InvalidLength
        for error, values in ((InvalidFormat, ('AOMNRK', 'AIMNRK', 'IO1234', 'A0-MNRK', 'A0.MNRK', 'A0/MNRK', 'A0,MNRK', 'A0MN\tRK')), (InvalidLength, ('A0MNR', 'A0MNRKK', '', '      '))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        m.validate(value)
                    self.assertFalse(m.is_valid(value))

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.credentials import get_api_token


@unittest.skipUnless(os.name=='nt','Windows DPAPI')
class CredentialTests(unittest.TestCase):
    def test_explicit_reset_preserves_old_encrypted_credentials(self):
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{},clear=True):
            first=get_api_token(directory,create=True)
            path=Path(directory)/'secrets'/'external_api.bin'
            encrypted=path.read_bytes()
            self.assertEqual(first,get_api_token(directory))
            second=get_api_token(directory,reset=True)
            self.assertNotEqual(first,second)
            self.assertEqual(second,get_api_token(directory))
            backups=list(path.parent.glob('*.bak'))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_bytes(),encrypted)
            self.assertNotIn(second.encode(),path.read_bytes())


if __name__=='__main__':
    unittest.main()

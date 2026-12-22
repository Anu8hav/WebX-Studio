"""Offline archive regression: sibling layout, Linux modes and secret exclusion."""
import importlib.util
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('preparation',Path(__file__).with_name('prepare-deployment.py'))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PackagingTests(unittest.TestCase):
    def test_source_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'Webx-Studio'
            ai=Path(temp)/'Temp_Push/AI_Web'
            paths={root:['deploy/init-db.sh','backend/db/migrations/0001.sql','compose.azure.yaml'],
                   ai:['app/demo_quicknotes/frontend/package.json']}
            for repo, names in paths.items():
                for name in names:
                    p=repo/name
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_text('public source',encoding='utf-8')
            (root/'docs').mkdir()
            (root/'.env.mvp.ai').write_text('GEMINI_API_KEY=private-regression-secret',encoding='utf-8')
            def git(repo,*args):
                if args[0]=='status': return b''
                if args[0]=='diff': return b''
                if args[0]=='branch': return b'test\n'
                if args[0]=='rev-parse': return b'0'*40+b'\n'
                if args[0]=='ls-files':
                    return b'' if '--others' in args else ('\0'.join(paths[repo])+'\0').encode()
                raise AssertionError(args)
            with patch.multiple(module,ROOT=root,AI=ai,OUT=root/'deploy/.artifacts',
                                INVENTORY=root/'docs/inventory.md'), \
                 patch.object(module,'git',git), \
                 patch.object(module.subprocess,'run',return_value=SimpleNamespace(returncode=0)):
                module.main()
            with tarfile.open(next((root/'deploy/.artifacts').glob('*.tgz'))) as archive:
                entries=archive.getmembers()
                self.assertEqual(len(entries),4)
                self.assertTrue(all(e.mode==0o644 for e in entries))
                self.assertTrue(any(e.name.startswith('Temp_Push/AI_Web/') for e in entries))
                self.assertFalse(any('.env' in e.name for e in entries))
                self.assertTrue(all(b'private-regression-secret' not in archive.extractfile(e).read() for e in entries))


if __name__=='__main__':
    unittest.main()

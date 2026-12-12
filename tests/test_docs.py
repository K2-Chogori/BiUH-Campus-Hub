from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from tools import package


class Documentation(unittest.TestCase):
    def test_links_in_distributed_documents(self):
        for name in package.SOURCES:
            if not name.endswith('.md'):
                continue
            text=(package.ROOT/name).read_text(encoding='utf-8-sig')
            for target in re.findall(r'\]\(([^)]+)\)',text):
                if target.startswith(('https://','mailto:','#')):
                    continue
                path=(package.ROOT/name).parent/target.split('#')[0]
                self.assertIn(path.resolve().relative_to(package.ROOT).as_posix(),package.SOURCES,name)

    def test_public_archive_excludes_evidence(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.zip'
            with patch.object(package,'SOURCE_ZIP',path):
                package.package()
            with ZipFile(path) as z:
                names={p.removeprefix('Project_Files/') for p in z.namelist()}
            self.assertTrue({'LICENSE','DISCLAIMER.md','SECURITY.md','README.md','README.zh-CN.md'}<=names)
            self.assertFalse(names.intersection({"docs/AUDIT.md","docs/FIELD_TEST.md"}))
            self.assertFalse(any(n.startswith('results/') for n in names))
            self.assertFalse({'config.json','CODEX_COMPLETION_REPORT.md'} & names)

    def test_windows_notices_and_source(self):
        from tools.build_windows import include_project_files
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            include_project_files(folder)
            with ZipFile(folder/'Source.zip') as z:
                self.assertEqual(set(z.namelist()),{'Project_Files/'+p for p in package.SOURCES})
                for item in package.SOURCES:
                    self.assertEqual(z.read('Project_Files/'+item),(package.ROOT/item).read_bytes())
                for item in ('LICENSE','LICENSE.zh-CN.md','NOTICE.txt','SECURITY.md','DISCLAIMER.md'):
                    self.assertEqual(z.read('Project_Files/'+item),(folder/item).read_bytes())
            self.assertIn('Commercial use is prohibited',(folder/'LICENSE').read_text(encoding='utf-8'))
            self.assertIn('No closed-source derivatives',(folder/'LICENSE').read_text(encoding='utf-8'))
            self.assertIn('Source.zip',(folder/'README.md').read_text(encoding='utf-8'))

    def test_public_version_consistency(self):
        from tools.build_windows import VERSION,NAME
        for name in ('README.md','README.zh-CN.md','src/index.html','docs/RELEASE.md'):
            text=(package.ROOT/name).read_text(encoding='utf-8')
            self.assertIn('v'+VERSION,text)
            if name.startswith('README'):
                self.assertIn(NAME+'.zip',text)

    def test_security_address_exception_is_narrow(self):
        address='wzx0872'+'@'+'gmail.com'
        with TemporaryDirectory() as tmp,patch.object(package,'ROOT',Path(tmp)):
            path=Path(tmp)/'SECURITY.md'
            path.write_text(address)
            package.audit(['SECURITY.md'])
            path.write_text(address+' another'+'@'+'example.org')
            with self.assertRaises(ValueError):
                package.audit(['SECURITY.md'])
            (Path(tmp)/'README.md').write_text(address)
            with self.assertRaises(ValueError):
                package.audit(['README.md'])

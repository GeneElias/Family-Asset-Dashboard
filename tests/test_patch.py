import importlib.util,hashlib,json,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('patcher',Path(__file__).resolve().parent.parent/'scripts/macos/apply_patch.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class PatchTests(unittest.TestCase):
 def fixture(self,root,fail=False):
  target=root/'installed';payload=root/'payload'
  (target/'app').mkdir(parents=True);(target/'scripts/macos').mkdir(parents=True);(target/'.runtime').mkdir()
  (target/'app/main.py').write_text('old main');(target/'.env').write_text('keep config');(target/'.runtime/data').write_text('keep data')
  (target/'scripts/macos/manage.py').write_text("def install():\n "+("raise RuntimeError('fail')" if fail else 'return None')+"\ndef status(): pass\n")
  (payload/'app').mkdir(parents=True)
  for name in m.ALLOWED:(payload/name).write_text('new code')
  manifest=root/'manifest.json';manifest.write_text(json.dumps({name:hashlib.sha256((payload/name).read_bytes()).hexdigest() for name in m.ALLOWED}))
  return target,payload,manifest
 def test_update_preserves_data_and_config(self):
  with tempfile.TemporaryDirectory() as tmp:
   target,payload,manifest=self.fixture(Path(tmp));m.apply(target,payload,manifest)
   self.assertEqual((target/'app/main.py').read_text(),'new code');self.assertEqual((target/'.env').read_text(),'keep config');self.assertEqual((target/'.runtime/data').read_text(),'keep data')
 def test_failed_start_rolls_back(self):
  with tempfile.TemporaryDirectory() as tmp:
   target,payload,manifest=self.fixture(Path(tmp),True)
   with self.assertRaises(RuntimeError):m.apply(target,payload,manifest)
   self.assertEqual((target/'app/main.py').read_text(),'old main');self.assertFalse((target/'app/deepseek.py').exists())
 def test_checksum_failure_prevents_changes(self):
  with tempfile.TemporaryDirectory() as tmp:
   target,payload,manifest=self.fixture(Path(tmp));(payload/'app/main.py').write_text('changed')
   with self.assertRaises(RuntimeError):m.apply(target,payload,manifest)
   self.assertEqual((target/'app/main.py').read_text(),'old main')
 def test_account_feature_variant_preserves_existing_data(self):
  with tempfile.TemporaryDirectory() as tmp:
   target,payload,manifest=self.fixture(Path(tmp))
   for name in m.ACCOUNT_PATCH:
    p=payload/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('new account feature')
   manifest.write_text(json.dumps({name:hashlib.sha256((payload/name).read_bytes()).hexdigest() for name in m.ACCOUNT_PATCH}))
   m.apply(target,payload,manifest)
   self.assertTrue((target/'app/accounts.py').exists());self.assertEqual((target/'.runtime/data').read_text(),'keep data')
if __name__=='__main__':unittest.main()

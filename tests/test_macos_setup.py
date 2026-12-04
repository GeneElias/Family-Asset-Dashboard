import importlib.util,plistlib,sqlite3,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('mac_manager',Path(__file__).resolve().parent.parent/'scripts/macos/manage.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class MacSetupTests(unittest.TestCase):
 def test_shell_safe_roundtrip_and_preservation(self):
  original='# comment\nOTHER_SETTING=untouched\nDEEPSEEK_API_KEY=old\nDEEPSEEK_API_KEY=duplicate\n'
  secret="special'key # with spaces $ and `quotes`"
  rendered=m.render_config(original,{'DEEPSEEK_API_KEY':secret,'APP_PORT':'3100'})
  self.assertIn('OTHER_SETTING=untouched',rendered);self.assertEqual(rendered.count('DEEPSEEK_API_KEY='),1)
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'.env';path.write_text(rendered);loaded=m.read_config(path)
   self.assertEqual(loaded['DEEPSEEK_API_KEY'],secret);self.assertEqual(loaded['APP_PORT'],'3100')
 def test_launchagent_uses_quoted_free_argument_paths_and_no_secret(self):
  root=Path('/Users/example/Applications/Family Asset Dashboard')
  data=m.plist_data(root);roundtrip=plistlib.loads(plistlib.dumps(data))
  self.assertEqual(roundtrip['ProgramArguments'],['/bin/bash',str(root/'start.sh')])
  self.assertEqual(roundtrip['WorkingDirectory'],str(root));self.assertEqual(roundtrip['KeepAlive'],{'SuccessfulExit':False})
  self.assertNotIn('DEEPSEEK_API_KEY',roundtrip['EnvironmentVariables'])
 def test_validated_restore_never_overwrites_existing_data(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);folder=root/'.mac-migration';folder.mkdir();source=folder/'family.sqlite3'
   with sqlite3.connect(source) as c:
    for name in ['holdings','snapshots','loans','loan_snapshots','settings']:c.execute('CREATE TABLE '+name+'(test_value TEXT)')
    c.execute("INSERT INTO holdings VALUES('keep me')")
   self.assertEqual(m.restore_if_fresh(root),'restored')
   target=root/'.runtime/family.sqlite3'
   with sqlite3.connect(target) as c:c.execute("INSERT INTO holdings VALUES('local change')")
   self.assertEqual(m.restore_if_fresh(root),'existing')
   with sqlite3.connect(target) as c:self.assertEqual(c.execute('SELECT count(*) FROM holdings').fetchone()[0],2)
 def test_invalid_database_does_not_create_target(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'.mac-migration').mkdir();(root/'.mac-migration/family.sqlite3').write_bytes(b'not a database')
   with self.assertRaises(sqlite3.DatabaseError):m.restore_if_fresh(root)
   self.assertFalse((root/'.runtime/family.sqlite3').exists())
 def test_no_migration_is_normal(self):
  with tempfile.TemporaryDirectory() as tmp:self.assertEqual(m.restore_if_fresh(Path(tmp)),'none')
if __name__=='__main__':unittest.main()

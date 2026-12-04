import importlib.util,tempfile,unittest,sqlite3,plistlib,json,hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('migration',ROOT/'scripts/macos/migrate.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
spec=importlib.util.spec_from_file_location('manager_helpers',ROOT/'scripts/macos/manage.py');helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)

class MigrationTests(unittest.TestCase):
 def fixture(self,base):
  source=base/'Old App';target=base/'Program'/'FamilyAssetDashboard';payload=base/'payload'
  for directory in [source/'app',source/'scripts/macos',source/'.runtime/ocr',source/'.venv/bin',payload/'app',payload/'scripts/macos']:directory.mkdir(parents=True)
  for name in ['app/main.py','scripts/macos/manage.py']:(source/name).write_text('old code');(payload/name).write_text('new code')
  (source/'.venv/bin/python').write_text('old environment')
  (source/'.runtime/ocr/chi_sim.traineddata').write_bytes(b'fixture model')
  (source/'.env').write_text(helper.render_config('',{'APP_PASSWORD':'test password','DEEPSEEK_API_KEY':'synthetic-key','APP_DATA_DIR':str(source/'.runtime'),'OCR_TESSDATA_DIR':str(source/'.runtime/ocr'),'APP_PORT':'3000'}))
  with sqlite3.connect(source/'.runtime/family.sqlite3') as c:
   for t in m.TABLES:c.execute('CREATE TABLE '+t+'(sample TEXT)');c.execute('INSERT INTO '+t+" VALUES('fixture')")
  manifest=base/'manifest.json';manifest.write_text(json.dumps({n:hashlib.sha256((payload/n).read_bytes()).hexdigest() for n in ['app/main.py','scripts/macos/manage.py']}))
  agent=base/'agent.plist';agent.write_bytes(plistlib.dumps({'WorkingDirectory':str(source)}));state={'root':source}
  class Service:
   def __init__(self,root,fail=False):self.root=root;self.fail=fail
   read_config=staticmethod(helper.read_config);render_config=staticmethod(helper.render_config)
   def service(self):return 'fake'
   def agent_path(self):return agent
   def port(self):return 3000
   def launchctl(self,action,*args,**kwargs):
    if action=='print':return SimpleNamespace(returncode=0 if state['root'] is not None else 1)
    if action=='bootout':state['root']=None
    return SimpleNamespace(returncode=0)
   def install(self):
    if self.fail and self.root==target:raise RuntimeError('synthetic failure')
    state['root']=self.root;agent.write_bytes(plistlib.dumps({'WorkingDirectory':str(self.root)}))
   def status(self):pass
  def prepare(root):(root/'.venv/bin').mkdir(parents=True);(root/'.venv/bin/python').write_text('new environment')
  return source,target,payload,manifest,Service,prepare,state
 def test_success_preserves_data_and_rewrites_paths(self):
  with tempfile.TemporaryDirectory() as d:
   source,target,payload,manifest,Service,prepare,state=self.fixture(Path(d));original=(source/'.env').read_text()
   with patch.object(m,'manager',side_effect=lambda root:Service(root)),patch.object(m,'prepare_environment',side_effect=prepare),patch.object(m,'in_use',return_value=False):m.migrate(source,target,payload,manifest)
   self.assertEqual((source/'.env').read_text(),original);self.assertEqual(m.counts(source/'.runtime/family.sqlite3'),m.counts(target/'.runtime/family.sqlite3'))
   config=helper.read_config(target/'.env');self.assertEqual(config['APP_DATA_DIR'],str(target/'.runtime'));self.assertEqual(config['OCR_TESSDATA_DIR'],str(target/'.runtime/ocr'));self.assertEqual(config['DEEPSEEK_API_KEY'],'synthetic-key')
   self.assertEqual(state['root'],target);self.assertEqual((target/'.venv/bin/python').read_text(),'new environment');self.assertEqual((target/'.runtime/ocr/chi_sim.traineddata').read_bytes(),b'fixture model')
 def test_failed_new_service_restores_old_location(self):
  with tempfile.TemporaryDirectory() as d:
   source,target,payload,manifest,Service,prepare,state=self.fixture(Path(d))
   with patch.object(m,'manager',side_effect=lambda root:Service(root,True)),patch.object(m,'prepare_environment',side_effect=prepare),patch.object(m,'in_use',return_value=False):
    with self.assertRaises(RuntimeError):m.migrate(source,target,payload,manifest)
   self.assertTrue(source.exists());self.assertFalse(target.exists());self.assertEqual(state['root'],source)
 def test_existing_destination_and_overlapping_paths_are_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   source,target,payload,manifest,*_=self.fixture(Path(d));target.mkdir(parents=True)
   with self.assertRaises(RuntimeError):m.paths(source,target)
   with self.assertRaises(RuntimeError):m.paths(source,source/'child')
 def test_release_rejects_changed_payload(self):
  with tempfile.TemporaryDirectory() as d:
   source,target,payload,manifest,*_=self.fixture(Path(d));(payload/'app/main.py').write_text('changed')
   with self.assertRaises(RuntimeError):m.release(payload,manifest)
 def test_macos_status_prints_hostname_and_ip(self):
  import io
  from contextlib import redirect_stdout
  out=io.StringIO()
  with patch.object(helper,'port',return_value=3000),patch.object(helper,'urlopen',side_effect=OSError),patch.object(helper.subprocess,'check_output',side_effect=['Sample-Mac\n','interface: en0\n','192.168.1.8\n']),redirect_stdout(out):helper.status()
  self.assertIn('http://Sample-Mac.local:3000',out.getvalue());self.assertIn('http://192.168.1.8:3000',out.getvalue())
if __name__=='__main__':unittest.main()

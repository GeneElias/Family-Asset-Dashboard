import os,tempfile,unittest
from pathlib import Path
TEMP=tempfile.TemporaryDirectory()
os.environ['APP_DATA_DIR']=TEMP.name
os.environ['APP_PASSWORD']='isolated-test-password'
os.environ['SESSION_SECRET']='isolated-test-session'
os.environ['APP_SEED_FILE']=str(Path(__file__).resolve().parent.parent/'app/seed.json')
os.environ['APP_SEED_LOANS_FILE']=str(Path(__file__).resolve().parent.parent/'app/seed-loans.json')
for key in ('DEEPSEEK_API_KEY','FEISHU_APP_ID','FEISHU_APP_SECRET','FEISHU_APP_TOKEN','FEISHU_TABLE_ID'):os.environ.pop(key,None)
from fastapi.testclient import TestClient
from app import main as m

class PublicTests(unittest.TestCase):
 def setUp(self):
  self.c=TestClient(m.app);self.c.headers['X-Requested-With']='FamilyDashboard';self.c.post('/api/login',json={'password':'isolated-test-password'}).raise_for_status()
 def test_01_empty_release_preserves_auth(self):
  with TestClient(m.app) as other:
   self.assertEqual(other.get('/healthz').json(),{'status':'ok'});self.assertEqual(other.get('/api/dashboard').status_code,401)
  result=self.c.get('/api/dashboard').json();self.assertEqual(result['assets'],[]);self.assertEqual(result['loans'],[])
 def test_02_confirmation_is_persistent_and_idempotent(self):
  r=self.c.post('/api/manual',json={'data':{'bank':'测试银行','account':'0001','owner':'家人甲','product':'测试产品','type':'活期存款','currency':'CNY','amount':'123.45','rate':'1','asset_date':'2026-01-01','maturity_date':'2027-01-01','liquidity':'高'}});r.raise_for_status();did=r.json()['id']
  self.c.post('/api/drafts/'+did+'/confirm',json={}).raise_for_status();self.assertTrue(self.c.post('/api/drafts/'+did+'/confirm',json={}).json()['duplicate'])
  m.init();rows=self.c.get('/api/dashboard').json()['assets'];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['estimate'],123.45);self.assertEqual(rows[0]['maturity_date'],'2027-01-01')
 def test_03_missing_key_does_not_fake_recognition(self):
  cfg=self.c.get('/api/config').json();self.assertFalse(cfg['deepseek']);self.assertFalse(cfg['vision'])
 def test_04_workbook_mapping(self):
  from app.connections import aligned_fields
  fields=aligned_fields({'业务ID':'test','类型':'资产','机构':'测试银行','账号尾号':'0001','类别':'基金','币种':'USD','原币金额':10,'人民币估值':70,'资产日期':'2026-01-01'})
  self.assertEqual(fields['金融机构'],'测试银行');self.assertEqual(fields['币别'],'美元');self.assertEqual(fields['金额'],70);self.assertNotIn('人民币估值',fields)
if __name__=='__main__':unittest.main()

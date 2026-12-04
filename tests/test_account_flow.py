import os,tempfile,unittest,io
from pathlib import Path
from unittest.mock import patch
from PIL import Image
TEMP=tempfile.TemporaryDirectory();os.environ['APP_DATA_DIR']=TEMP.name;os.environ['APP_PASSWORD']='test-password';os.environ['SESSION_SECRET']='test-session'
os.environ['APP_SEED_FILE']=str(Path(__file__).resolve().parent.parent/'app/seed.json');os.environ['APP_SEED_LOANS_FILE']=str(Path(__file__).resolve().parent.parent/'app/seed-loans.json')
from fastapi.testclient import TestClient
from app import main as m
class AccountFlowTests(unittest.TestCase):
 def test_selection_batch_and_confirmation_remain_separate(self):
  c=TestClient(m.app);c.headers['X-Requested-With']='FamilyDashboard';c.post('/api/login',json={'password':'test-password'}).raise_for_status()
  d={'bank':'测试银行','account':'1234','owner':'家人甲','product':'测试持仓','type':'活期存款','currency':'CNY','amount':'10','asset_date':'2026-01-01','rate':'1'}
  did=c.post('/api/manual',json={'data':d}).json()['id'];c.post('/api/drafts/'+did+'/confirm',json={}).raise_for_status();hid=c.get('/api/dashboard').json()['assets'][0]['id']
  def image(color):
   out=io.BytesIO();Image.new('RGB',(40,80),color).save(out,format='PNG');return out.getvalue()
  r=c.post('/api/uploads',data={'account_id':hid},files=[('files',('a.png',image('white'),'image/png')),('files',('b.png',image('blue'),'image/png'))]);r.raise_for_status();ids=[a['id'] for a in r.json()['files']]
  uploads=c.get('/api/uploads').json();self.assertTrue(all(a['account_context']['bank']=='测试银行' for a in uploads if a['id'] in ids))
  async def fake(*args):return {'items':[{'amount':'20','currency':'CNY'}]}
  with patch.dict(os.environ,{'DEEPSEEK_API_KEY':'test-only'}),patch.object(m,'extract_text',return_value='余额20.00，缺少机构与尾号'),patch.object(m,'completion',fake):c.post('/api/uploads/'+ids[0]+'/recognize',json={'consent':True}).raise_for_status()
  uploaded=next(a for a in c.get('/api/uploads').json() if a['id']==ids[0]);draft=uploaded['drafts'][0]['data'];self.assertEqual(draft['bank'],'测试银行');self.assertEqual(draft['owner'],'家人甲');self.assertEqual(draft['account'],'1234');self.assertIn('非截图识别',draft['evidence']);self.assertEqual(draft['amount'],'20');self.assertEqual(len(c.get('/api/dashboard').json()['assets']),1)
  # Manual entry from a preselected account uses the same identity without a model call.
  did=c.post('/api/uploads/'+ids[1]+'/drafts',json={'data':{}}).json()['id'];uploads=c.get('/api/uploads').json();manual=next(d for u in uploads for d in u['drafts'] if d['id']==did);self.assertEqual(manual['data']['bank'],'测试银行')
  # An explicit post-upload account choice also enriches an empty pending draft.
  u=c.post('/api/uploads',files=[('files',('c.png',image('red'),'image/png'))]).json()['files'][0]['id'];did=c.post('/api/uploads/'+u+'/drafts',json={'data':{}}).json()['id'];c.put('/api/uploads/'+u+'/account',json={'holding_id':hid}).raise_for_status()
  row=next(a for a in c.get('/api/uploads').json() if a['id']==u);self.assertEqual(row['drafts'][0]['data']['owner'],'家人甲')
if __name__=='__main__':unittest.main()

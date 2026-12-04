import unittest
from app.accounts import profiles,enrich
from pydantic import BaseModel
from fastapi import HTTPException
class Draft(BaseModel):
 bank:str='';account:str='';owner:str='';amount:str='10.00';evidence:str='';currency:str='CNY'
class AccountTests(unittest.TestCase):
 def known(self):return profiles([{'id':'one','bank':'测试银行','account':'1234','owner':'甲'},{'id':'two','bank':'测试银行','account':'1234','owner':'甲'}])
 def test_unique_tail_fills_identity_without_changing_money(self):
  result=enrich(Draft(account='****1234'),self.known());self.assertEqual(result.bank,'测试银行');self.assertEqual(result.owner,'甲');self.assertEqual(result.amount,'10.00');self.assertEqual(result.account,'1234');self.assertIn('非截图识别',result.evidence)
 def test_shared_account_multiple_products_do_not_create_ambiguity(self):self.assertEqual(len(self.known()),1)
 def test_same_tail_at_different_bank_is_ambiguous(self):
  known=self.known()+[{'id':'other','bank':'另一家银行','account':'1234','owner':'乙'}];self.assertEqual(enrich(Draft(account='1234'),known).bank,'')
 def test_no_tail_and_no_selection_never_guesses(self):self.assertEqual(enrich(Draft(),self.known()).bank,'')
 def test_selected_profile_fills_missing_tail_and_bank(self):
  result=enrich(Draft(),self.known(),self.known()[0]);self.assertEqual(result.account,'1234');self.assertEqual(result.bank,'测试银行');self.assertEqual(result.amount,'10.00')
 def test_selection_conflict_does_not_overwrite(self):
  for d in [Draft(bank='另一家银行'),Draft(account='5678'),Draft(owner='乙')]:
   with self.assertRaises(HTTPException):enrich(d,self.known(),self.known()[0])
if __name__=='__main__':unittest.main()

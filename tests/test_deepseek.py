import asyncio,json,unittest
from unittest.mock import patch
import httpx
from fastapi import HTTPException
from app.deepseek import decode_reply,request_json

def reply(content,finish='stop'):
 return httpx.Response(200,json={'choices':[{'message':{'content':content},'finish_reason':finish}]})
class DeepSeekTests(unittest.TestCase):
 def test_plain_and_complete_fenced_json(self):
  for content in ['{"items":[]}','```json\n{"items":[]}\n```','\ufeff{"items":[]}']:
   self.assertEqual(decode_reply(reply(content)),{'items':[]})
 def test_truncation_is_explicit_even_if_prefix_is_valid(self):
  with self.assertRaises(HTTPException) as e:decode_reply(reply('{"items":[]}',finish='length'))
  self.assertIn('截断',e.exception.detail)
 def test_missing_body_and_wrong_envelope_are_distinct(self):
  with self.assertRaises(HTTPException) as e:decode_reply(reply(None))
  self.assertIn('为空',e.exception.detail)
  with self.assertRaises(HTTPException) as e:decode_reply(httpx.Response(200,json={'data':{}}))
  self.assertIn('choices/message',e.exception.detail)
 def test_no_json_fragment_guessing_or_amount_repair(self):
  for content in ['结果如下 {"items":[]}','{"items":[{"amount":12.','```json\n{"items":[]}']:
   with self.assertRaises(HTTPException):decode_reply(reply(content))
 def test_html_response_has_useful_error_without_raw_body(self):
  with self.assertRaises(HTTPException) as e:decode_reply(httpx.Response(200,text='<html>private-debug-details</html>'))
  self.assertIn('非 JSON',e.exception.detail);self.assertNotIn('private-debug-details',e.exception.detail)
 def test_request_has_budget_and_disables_reasoning(self):
  original=httpx.AsyncClient;seen=[]
  def handler(req):seen.append(json.loads(req.content));return reply('{"items":[]}')
  def client(**kwargs):return original(transport=httpx.MockTransport(handler),**kwargs)
  with patch('app.deepseek.httpx.AsyncClient',client):result=asyncio.run(request_json([{'role':'user','content':'synthetic'}],'test-only','https://example.test','deepseek-flash'))
  self.assertEqual(result,{'items':[]});self.assertEqual(seen[0]['thinking'],{'type':'disabled'});self.assertGreaterEqual(seen[0]['max_tokens'],8192)
 def test_network_timeout_does_not_claim_invalid_json(self):
  original=httpx.AsyncClient
  def handler(req):raise httpx.ReadTimeout('secret-proxy-diagnostic')
  def client(**kwargs):return original(transport=httpx.MockTransport(handler),**kwargs)
  with patch('app.deepseek.httpx.AsyncClient',client):
   with self.assertRaises(HTTPException) as e:asyncio.run(request_json([],'test-only','https://example.test','deepseek-flash'))
  self.assertEqual(e.exception.status_code,504);self.assertIn('超时',e.exception.detail);self.assertNotIn('secret-proxy',e.exception.detail)
 def test_non_object_and_filter_rejected(self):
  for r in [reply('[]'),reply('{}','content_filter')]:
   with self.assertRaises(HTTPException):decode_reply(r)
if __name__=='__main__':unittest.main()

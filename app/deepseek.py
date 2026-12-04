"""DeepSeek JSON adapter. Never logs prompts, financial text, keys or raw responses."""
import json,re,logging
import httpx
from fastapi import HTTPException

log=logging.getLogger('family.deepseek')
MAX_TOKENS=8192
TIMEOUT=180

def decode_reply(response):
    try:body=response.json()
    except ValueError:raise HTTPException(502,'DeepSeek 接口返回了非 JSON 数据，可能是代理或网页响应。请检查 API 地址与本机网络代理；未写入余额。')
    try:
        choice=body['choices'][0]
        message=choice['message']
        finish=choice.get('finish_reason')
        content=message.get('content')
    except (KeyError,IndexError,TypeError,AttributeError):
        raise HTTPException(502,'DeepSeek 响应缺少 choices/message，接口格式不兼容；未写入余额。')
    if finish=='length':
        log.warning('DeepSeek generation truncated; content_chars=%d',len(content) if isinstance(content,str) else 0)
        raise HTTPException(502,'DeepSeek 输出被长度限制截断，未得到完整 JSON。请裁剪截图或减少单张明细后重试；未写入余额。')
    if finish=='content_filter' or message.get('refusal'):
        raise HTTPException(502,'DeepSeek 未返回可用的识别结果；请使用其他截图或手动录入，未写入余额。')
    if finish not in (None,'stop'):
        raise HTTPException(502,'DeepSeek 未正常完成生成，请稍后重试；未写入余额。')
    if not isinstance(content,str) or not content.strip():
        raise HTTPException(502,'DeepSeek 返回的正文为空，未生成资产 JSON。请核对模型配置或稍后重试；未写入余额。')
    text=content.strip().lstrip('\ufeff').strip()
    # Accept only a complete code fence. Never extract a guessed fragment or repair numbers.
    fenced=re.fullmatch(r'```(?:json)?\s*\n?([\s\S]*?)\n?```',text,re.IGNORECASE)
    if fenced:text=fenced.group(1).strip()
    try:result=json.loads(text)
    except (ValueError,TypeError):
        log.warning('DeepSeek invalid JSON; content_chars=%d',len(content))
        raise HTTPException(502,'DeepSeek 返回的内容不是完整有效的 JSON，未写入余额。请重试或手动填写确认单。')
    if not isinstance(result,dict):raise HTTPException(502,'DeepSeek 返回的 JSON 顶层不是对象，未写入余额。')
    return result

async def request_json(messages,key,base,model):
    # Extraction needs no reasoning trace. Disable it so the JSON gets the output budget.
    body={'model':model,'messages':messages,'temperature':0,'response_format':{'type':'json_object'},'thinking':{'type':'disabled'},'max_tokens':MAX_TOKENS}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT,connect=20),follow_redirects=False) as client:
            response=await client.post(base.rstrip('/')+'/chat/completions',headers={'Authorization':'Bearer '+key},json=body)
    except httpx.TimeoutException:raise HTTPException(504,'DeepSeek 生成请求超时。模型列表检查通过也可能发生生成超时，请稍后重试或裁剪截图；未写入余额。')
    except httpx.ProxyError:raise HTTPException(502,'连接 DeepSeek 的本机代理失败，请检查 Mac 的代理设置；未写入余额。')
    except httpx.ConnectError as exc:
        reason=str(exc).lower()
        if 'certificate' in reason or 'ssl' in reason:
            raise HTTPException(502,'DeepSeek HTTPS 证书验证失败，请检查 Mac 的证书和代理设置；未写入余额。')
        raise HTTPException(502,'无法连接 DeepSeek，请检查 Mac 网络、API 地址和代理设置；未写入余额。')
    except httpx.HTTPError:raise HTTPException(502,'DeepSeek 网络连接中断，未取得完整响应；未写入余额，可稍后重试。')
    if response.status_code!=200:
        hints={400:'请检查模型名和 API 参数兼容性',401:'请检查 API Key',402:'请检查账户可用额度',403:'请检查账户权限及服务可用地区',429:'请求过于频繁，请稍后重试'}
        raise HTTPException(502,f"DeepSeek 服务返回 HTTP {response.status_code}，{hints.get(response.status_code,'请稍后重试或检查服务状态')}；未写入余额。")
    return decode_reply(response)

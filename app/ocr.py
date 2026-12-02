"""Local screenshot text extraction. No network calls, shell execution or raw text logging."""
import os,shutil,subprocess
from pathlib import Path
from fastapi import HTTPException

DEFAULT=Path(__file__).resolve().parent.parent/'.runtime/ocr'
def options():
    binary=shutil.which('tesseract')
    configured=os.getenv('OCR_TESSDATA_DIR')
    folder=Path(configured) if configured else DEFAULT
    extra=['--tessdata-dir',str(folder)] if configured or (folder/'chi_sim.traineddata').is_file() else []
    return binary,extra

def ocr_status():
    binary,extra=options()
    if not binary:return {'status':'error','message':'缺少本地 Tesseract，请先运行 OCR 安装步骤，无需额外 API Key。'}
    try:
        r=subprocess.run([binary,*extra,'--list-langs'],capture_output=True,text=True,timeout=5)
        if r.returncode or not {'chi_sim','eng'}.issubset(set(r.stdout.split())):
            return {'status':'error','message':'本地 OCR 缺少中英文字库，请运行 scripts/install_ocr.sh。'}
    except (OSError,subprocess.TimeoutExpired):return {'status':'error','message':'本地 OCR 无法启动，请检查安装。'}
    return {'status':'ok','message':'本地中文/英文 OCR 已就绪。截图在本服务器提取文字，仅文字发送给 DeepSeek；仍需样本验证识别效果。'}

def extract_text(image):
    status=ocr_status()
    if status['status']!='ok':raise HTTPException(503,status['message'])
    binary,extra=options()
    try:
        result=subprocess.run([binary,'stdin','stdout',*extra,'-l','chi_sim+eng','--psm','11'],input=image,capture_output=True,timeout=40)
        if result.returncode:raise HTTPException(502,'本地 OCR 处理失败，请重试或手动录入。')
        text=result.stdout.decode('utf-8').strip()
    except (OSError,subprocess.TimeoutExpired):raise HTTPException(502,'本地 OCR 超时或无法运行，请重试或手动录入。')
    if len(text)<5:raise HTTPException(422,'截图未提取到足够文字，请使用更清晰截图或手动录入。')
    if len(text)>20000:raise HTTPException(422,'截图文字过多，请裁剪为单个账户页面后重试。')
    return text

"""Apply a narrow verified application patch, preserving .env and .runtime data."""
import argparse,hashlib,importlib.util,json,os,plistlib,shutil,sys,tempfile
from pathlib import Path
ALLOWED=('app/deepseek.py','app/main.py')
ACCOUNT_PATCH=('app/accounts.py','app/deepseek.py','app/main.py','app/static/index.html','app/static/app.js','app/static/app.css')

def verify(payload,manifest):
    hashes=json.loads(manifest.read_text())
    if set(hashes) not in (set(ALLOWED),set(ACCOUNT_PATCH)):raise RuntimeError('修复包文件清单不符合预期，未更新任何文件。')
    for name,expected in hashes.items():
        path=payload/name
        if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise RuntimeError('修复包校验失败，未更新任何文件。')
    return ACCOUNT_PATCH if set(hashes)==set(ACCOUNT_PATCH) else ALLOWED

def apply(target,payload,manifest):
    names=verify(payload,manifest)
    if not (target/'scripts/macos/manage.py').is_file() or not (target/'app/main.py').is_file():raise RuntimeError('请选择原来的栖家安装目录，不是本修复包目录。')
    spec=importlib.util.spec_from_file_location('family_mac_service',target/'scripts/macos/manage.py');service=importlib.util.module_from_spec(spec);spec.loader.exec_module(service)
    if hasattr(service,'agent_path') and service.agent_path().exists():
        registered=plistlib.loads(service.agent_path().read_bytes()).get('WorkingDirectory')
        if registered and Path(registered).resolve()!=target:raise RuntimeError('后台已迁移到其他目录，请选择当前安装目录，不要更新旧备份。')
    folder=target/'.runtime/update-backups';folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    backup=Path(tempfile.mkdtemp(prefix='deepseek-',dir=folder));existing=[]
    for name in names:
        dst=target/name
        if dst.exists():
            old=backup/name;old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,old);existing.append(name)
    try:
        # Write the new dependency first, then atomically replace its caller.
        for name in names:
            dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True);temporary=dst.with_name(dst.name+'.patch-tmp')
            shutil.copy2(payload/name,temporary);os.replace(temporary,dst)
        service.install()
    except Exception:
        for name in names:
            dst=target/name
            if name in existing:shutil.copy2(backup/name,dst)
            else:dst.unlink(missing_ok=True)
        try:service.install()
        except Exception:print('旧代码已恢复，但后台重启仍失败；请查看原安装目录的日志。')
        raise RuntimeError('更新未通过启动检查，已恢复旧代码；原配置和数据库未覆盖。')
    print('应用更新已安装，后台已重启。原密钥、资产和上传记录保持不变。')
    service.status()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--target',required=True,type=Path);p.add_argument('--payload',required=True,type=Path);p.add_argument('--manifest',required=True,type=Path);args=p.parse_args()
    if sys.platform!='darwin':raise SystemExit('请在你的 MacBook 上运行修复脚本。')
    try:apply(args.target.resolve(),args.payload.resolve(),args.manifest.resolve())
    except (OSError,ValueError,RuntimeError) as e:raise SystemExit(str(e))

# 栖家 · 家庭资产看板

手机优先的单家庭资产应用：批量截图上传、本地中英文 OCR + DeepSeek 整理、人工核对、余额历史、手动贷款、飞书多维表格同步。

**GitHub Pages 无法运行识别后端。** 手机真实测试需要运行 Python 服务，通过 Cloud 私有预览或自己的 HTTPS 服务器访问。

## MacBook 一键安装

解压后双击 **安装并启动.command**。脚本安装必要依赖，在终端安全输入凭据，再注册登录后台服务。

[Mac 安装、手机访问与迁移指南](docs/MAC.md)

公共源码不含数据；私有迁移包仅通过用户自己的聊天下载，不上传 GitHub。

## 本地运行

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
bash scripts/install_ocr.sh
./start.sh
```

OCR 安装脚本要求系统先安装 Tesseract。Docker 镜像已包含中英文字库。服务器配置参考 .env.example；首次启动自动生成家庭口令，也可安全设置 APP_PASSWORD。

新部署是空账本，公开仓库不含用户财务样本、截图、数据库或密钥。

[部署与手机测试指南](docs/DEPLOYMENT.md)

## 验证

```bash
python -m unittest discover -s tests -p 'test_public.py' -v
```

`/healthz` 为健康检查。真实模型和飞书调用需要自己的凭据；CI 不会调用收费模型或写入外部表格。

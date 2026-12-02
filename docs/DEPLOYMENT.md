# 部署与手机测试

GitHub 仓库保存代码。GitHub Pages 只能托管静态页面，无法运行 Python、Tesseract 或保存服务端密钥，不能独立提供截图识别功能。

## 当前 Cloud 私有预览

环境所有者在 **Edit Environment → HTTP Previews** 添加 `3000`，选择 **Apply to this chat**。服务在该端口运行后，使用平台生成的实际地址访问，适用于所有者手机试用。链接需要平台身份认证，不是公共长期网站。不要把 Cloud 内部 localhost 当作手机地址。

## Docker / 长期服务器

使用 Python 3.12。镜像内已安装本地中英文 OCR，不调用其他视觉供应商。

```bash
docker build -t family-asset-dashboard .
docker run --env-file /your/private/settings.env -p 3000:3000 -v family-data:/var/data family-asset-dashboard
```

通过你自己的反向代理或托管平台提供 HTTPS。对外服务设置 COOKIE_SECURE=true；本机纯 HTTP 测试需要 COOKIE_SECURE=false。`APP_PASSWORD` 是登录口令；不要复用 API Key。

必填配置：

- APP_PASSWORD：家庭访问口令，服务器安全设置中填写。
- DEEPSEEK_API_KEY：服务器安全设置中填写。
- DEEPSEEK_MODEL：默认 deepseek-flash，需确认账户能使用此模型。

飞书同步可选配置：FEISHU_APP_ID、FEISHU_APP_SECRET、FEISHU_APP_TOKEN、FEISHU_TABLE_ID。应用必须有多维表格 API 权限和目标文档编辑授权。截图仅在本服务器 OCR；提取文字经用户同意后发送给 DeepSeek。

## 数据与备份

公开仓库没有账户、真实余额、截图或数据库，新部署默认空账本。当前私有环境的数据仍在其 .runtime 目录；若要迁移真实数据，需要停服务后将私有数据目录安全迁移到目标持久卷，不经过 GitHub。JSON 导出不包含原图和会话密钥，不能代替全量备份。

本应用当前支持本地确认后单向同步飞书，不会自动把已有飞书记录拉回一个新建的空数据库。手机测试可以直接上传一张截图，核对识别结果后再决定是否入账。

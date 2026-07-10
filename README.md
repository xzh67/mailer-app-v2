# Mailer v2

自托管邮件发送系统，支持多用户、多SMTP配置、群发、附件。

## 功能

- 用户注册/登录
- 管理员后台
- 多SMTP配置管理
- 邮件群发（HTML/文本）
- 附件支持
- 发送记录

## 部署

```bash
docker build -t mailer-v2 .
docker run -p 5000:5000 -e SECRET_KEY=your-secret mailer-v2
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| SECRET_KEY | dev-secret | 加密密钥 |
| PORT | 5000 | 端口 |
| ADMIN_CODE | admin2024 | 管理员邀请码 |

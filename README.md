# svc-dashboard 本地发布仓库

本目录用于本地测试插件/主题仓库的发布与更新流程。它本身是一个独立 Git 仓库，不配置远端，也不自动推送。

## 目录结构

```text
registry/
  index.json        # 仓库清单：plugins 与 themes 两段
  plugins/          # 插件模板 JSON（一个文件一个模板）
  themes/           # 主题 JSON
  README.md
  .gitignore
```

## index.json 格式

```json
{
  "plugins": [
    {
      "id": "disk_usage",
      "file": "disk_usage.json",
      "name": "磁盘空间",
      "version": "1.1.0",
      "description": "",
      "category": "",
      "sha256": "<文件内容 sha256>",
      "url": "plugins/disk_usage.json"
    }
  ],
  "themes": [
    {
      "id": "ink",
      "file": "ink.json",
      "name": "Ink",
      "version": "",
      "description": "",
      "sha256": "<文件内容 sha256>",
      "url": "themes/ink.json"
    }
  ]
}
```

- `url` 为相对仓库根目录的路径；程序会拼成 `<repo>/plugins/xxx.json` 或 `<repo>/themes/xxx.json` 下载。
- `sha256` 与文件实际内容一致，启用强制校验时用于校验。

## 本地测试

在项目根目录启动一个静态文件服务：

```powershell
python -m http.server 8790 --directory registry
```

然后在看板「配置 → 仓库」里添加：

```text
http://127.0.0.1:8790
```

点击「浏览插件」「浏览主题」或「检查更新」，即可验证仓库读取。测试完成后可移除该仓库地址，避免静态服务停止后出现读取错误。

## 发布前检查

本仓库内容直接来自本机插件与主题，可能包含本机路径、内网地址或接口信息。推送到任何远端前必须逐项审查并脱敏，尤其注意：

- `C:\Users\<用户名>\...` 等个人路径
- `192.168.x.x`、`10.x.x.x` 等内网地址
- token / API key / 设备序列号 / 主机名
- 任何真实凭据或可识别个人的信息

# svc-dashboard

本仓库同时存放 svc-dashboard 的程序代码（后续加入）与插件/主题仓库内容。

## 目录结构

```text
svc-dashboard/
  README.md
  .gitignore
  registry/
    index.json        # 仓库清单：plugins 与 themes 两段
    plugins/          # 插件模板 JSON（23 个，一个文件一个模板）
    themes/           # 主题 JSON（9 套）
```

## registry 说明

`registry/index.json` 是插件与主题的清单，`url` 相对 `registry/` 根目录，例如 `plugins/disk_usage.json`、`themes/ink.json`。程序会拼成 `<repo>/registry/plugins/xxx.json` 或 `<repo>/registry/themes/xxx.json` 下载。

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
      "name": "墨黑",
      "version": "1.0.0",
      "description": "",
      "sha256": "<文件内容 sha256>",
      "url": "themes/ink.json"
    }
  ]
}
```

- `sha256` 与文件实际内容一致，启用强制校验时用于校验。
- 新增或修改插件、主题后需同步更新 `index.json`。

## 本地测试

在仓库根目录启动静态文件服务：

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

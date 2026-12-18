# VLESS Encryption 一键安装脚本

版本：`v26.12.18`

## 使用

以 **root** 在使用 apt、dnf 或 yum 的 Linux 交互终端运行，需 Bash、`curl` 和 systemd。

**安装或重装会覆盖整个 Xray 配置，请先备份。**

```bash
curl -fsSLo vless-encryption.sh https://raw.githubusercontent.com/yahuisme/vless-encryption/main/install.sh && bash vless-encryption.sh
```

选择 `1` 安装。VLESS Encryption 本身加密；叠加 REALITY 可增加 TLS 外观，需填写服务器能访问且支持 TLS 1.3 的目标域名（443），无需自有域名或证书。

在防火墙和云安全组放行所选 TCP 端口（默认 `443`），再导入链接。客户端及其内核须支持 VLESS Encryption、`encryption` 参数和 Vision；仅支持普通 VLESS/REALITY 不够。

## 管理

再次运行 `bash vless-encryption.sh` 进入菜单。配置：`/usr/local/etc/xray/config.json`；链接：`/root/xray_vless_link.txt`（含凭据，请勿公开）；日志：`journalctl -u xray -f --no-pager`。

重装或切换模式后须重新导入链接。脚本自动补装 OpenSSL；1.1.1 至 3.4 仅核对 ML-KEM 密钥对标识，完整公钥比对和导出现有 ML-DSA-65 验证公钥需支持相应算法的 OpenSSL 3.5+。

**卸载会删除 Xray、配置、日志及客户端信息，也会删除本地安装脚本。输入 `y` 或 `Y` 确认，回车取消。**

参数及无交互安装：`bash vless-encryption.sh --help`。核心缺失但保留原服务和配置时，重装需 `python3`。恢复失败时，保留脚本报出的备份目录，手动恢复后再重试。

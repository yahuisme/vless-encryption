# VLESS Encryption 一键安装脚本

版本：`v26.12.25`

## 使用

适用于使用 apt、dnf 或 yum 的 Linux 系统。以 **root** 在交互终端运行，需 Bash、`curl` 和 systemd。

**安装或重装会覆盖整个 Xray 配置，请先备份。**

```bash
curl -fsSLo vless-encryption.sh https://raw.githubusercontent.com/yahuisme/vless-encryption/main/install.sh && bash vless-encryption.sh
```

1. 选择 `1` 安装。VLESS Encryption 本身提供加密。若同时启用 REALITY，须填写服务器可通过 443 端口访问且支持 TLS 1.3 的目标域名，无需自有域名或证书。
2. 在防火墙和云安全组放行所选 TCP 端口（默认 `443`）。
3. 确认客户端及其内核支持 VLESS Encryption、`encryption` 参数和 Vision，再导入链接。仅支持普通 VLESS/REALITY 的客户端不适用。

## 管理

在下载目录执行 `bash vless-encryption.sh` 返回菜单。重装或切换模式后须重新导入链接。 **配置和链接包含凭据，请勿公开。**

| 项目 | 位置或命令 |
| --- | --- |
| 配置文件 | `/usr/local/etc/xray/config.json` |
| 客户端信息 | `/root/xray_vless_link.txt` |
| 查看日志 | `journalctl -u xray -f --no-pager` |
| 参数与非交互安装 | `bash vless-encryption.sh --help` |

核心缺失但保留原服务和配置时，重装需 `python3`。恢复失败时，保留脚本报出的备份目录，手动恢复后再重试。

脚本会自动补装 OpenSSL。1.1.1 至 3.4 仅核对 ML-KEM 密钥对标识，完整公钥比对和导出现有 ML-DSA-65 验证公钥需支持相应算法的 OpenSSL 3.5+。

### 卸载

**卸载会删除 Xray、配置、日志及客户端信息，也会删除本地安装脚本。输入 `y` 或 `Y` 确认，回车取消。**

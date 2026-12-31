# VLESS Encryption 一键安装脚本

版本：`v26.12.31`

用于部署 VLESS Encryption，可选 REALITY。客户端必须支持 VLESS Encryption、`encryption` 参数和 Vision。仅支持普通 VLESS 或 REALITY 的客户端无法使用。

## 安装

支持采用 apt、dnf 或 yum 的 Linux 系统。请以 **root** 在交互终端运行，需 Bash、`curl` 和 systemd。

**安装和重装都会覆盖整个 Xray 配置。** 如果已有其他协议，请先备份 `/usr/local/etc/xray/`，不要在同一实例上交替使用不同的 Xray 安装脚本。

```bash
curl -fsSLo vless-encryption.sh https://raw.githubusercontent.com/yahuisme/vless-encryption/main/install.sh && bash vless-encryption.sh
```

在主菜单选 `1`，再选择模式：

- `1` **VLESS Encryption**：协议本身提供加密，无需填写域名。
- `2` **VLESS Encryption + REALITY**：SNI 填服务器能通过 TCP `443` 访问、支持 TLS 1.3 的目标域名，无需自有域名或证书。

在防火墙和云安全组放行所选 TCP 端口（默认 `443`），再将链接导入客户端。非交互安装使用 `install` 子命令，指定 `--sni` 即启用 REALITY。

## 管理

在下载目录运行 `bash vless-encryption.sh`。选 `6` 修改配置，选 `7` 查看订阅。重装或切换模式后请重新导入链接。**配置和链接含凭据，请勿公开。**

导出订阅时，若 `::` 监听启用了 `sockopt.v6only`，脚本只使用公网 IPv6 地址。无法取得匹配地址时，查看订阅会保留原链接文件。

| 项目 | 位置或命令 |
| --- | --- |
| 配置文件 | `/usr/local/etc/xray/config.json` |
| 订阅链接 | `/root/xray_vless_link.txt` |
| 最近日志 | `journalctl -u xray -n 50 --no-pager` |
| 参数说明 | `bash vless-encryption.sh --help` |

脚本会补装缺失的 OpenSSL。OpenSSL 1.1.1 至 3.4 仅核对 ML-KEM 密钥对标识；完整比对公钥或导出已有的 ML-DSA-65 验证公钥，需要支持相应算法的 OpenSSL 3.5+。

若核心缺失但仍有服务和配置，重装需 `python3`。恢复失败时，请保留提示中的备份目录，手动恢复后再重试。

### 卸载

**卸载会删除 Xray、整个配置目录、日志、客户端信息及本地安装脚本。** 菜单选 `4`，输入 `y` 或 `Y` 确认，回车取消。

# VLESS Encryption 一键安装脚本

版本：`v26.12.04`

一键安装和管理 Xray 的 **VLESS Encryption**，可选叠加 **REALITY**。客户端及其内核须支持 VLESS Encryption、链接中的 `encryption` 参数和 Vision；仅支持普通 VLESS/REALITY 的客户端不适用。

## 使用

需要 **root、Bash、curl、systemd**，依赖安装支持 apt、dnf 或 yum；在交互终端运行：

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/yahuisme/vless-encryption/main/install.sh)
```

选择 `1` 安装，再选择模式：

- **VLESS Encryption**：自身加密，不加 TLS 外层，`security=none` 不代表明文，无需 SNI。
- **VLESS Encryption + REALITY**：增加 TLS 外观；SNI 目标须从服务器可达、支持 TLS 1.3（443），无需自有域名或证书。

两种模式均使用 Vision，默认端口 `443`、UUID 自动生成。安装后导入节点链接，并在服务器防火墙及云安全组放行所选 **TCP 端口**。

## 管理

再次运行上方命令，按菜单更新、重启、卸载、修改配置 / 切换模式或查看订阅与日志。

- 配置：`/usr/local/etc/xray/config.json`；节点链接：`/root/xray_vless_link.txt`。
- 保存配置时会清除本地缓存的链接文件；如未能自动重新生成，可稍后用菜单 `7` 重试。客户端已导入的链接是否仍可用，取决于连接参数是否改变。
- 客户端参数：`/root/xray_encryption_info.txt`、`/root/xray_reality_info.txt`；含连接凭据，请勿公开。
- 默认日志：`journalctl -u xray -f --no-pager`，按 Ctrl+C 退出。安装器不会预建日志文件或修改已有日志文件的权限。若更新或重装提示日志目标不可写，请修正配置中的日志路径或恢复 Xray 服务用户的写入权限后重试。
- 核心缺失但仍有原服务和配置时，重装需要 `python3` 校验保留的配置。
- **安装或重装会覆盖整个 Xray 配置。请先备份，完成后重新导入节点。**
- 修改只适用于首个入站为 VLESS Encryption（RAW/TCP + Vision）的配置，其他入站不变；写回时也会迁移 Freedom 出站的旧域名策略。回车保留当前参数；更换 SNI 会将目标改为该域名的 443 端口，需更新客户端节点。
- REALITY 配置已有 `mldsa65Seed` 时，订阅自动附带官方 `pqv` 验证公钥；客户端须支持 ML-DSA-65，默认不启用。
- 保留模式时保留加密密钥；**切换模式按默认 `mlkem768/native` 重生密钥，必须重新导入节点。**
- 重装、更新和修改配置保留原运行状态，失败时尝试回滚。重装和更新保留服务文件及原自启状态；若安装路径或受管文件为符号链接，先检查并处理链接，脚本不会写入其目标。
- **卸载会删除 Xray、配置、日志和客户端信息（含自定义内容），也会删除从磁盘运行的本地安装脚本。输入 `y` 或 `Y` 确认，回车取消。**

<details>
<summary>无交互安装与参数</summary>

不带 `--sni` 安装 VLESS Encryption，添加 `--sni www.sega.com` 则安装 REALITY 模式；均覆盖已有配置，不询问重装确认：

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/yahuisme/vless-encryption/main/install.sh) install --port 12345
```

- `--port` 默认 `443`，`--uuid` 不填自动生成。
- `--sni` 无默认值；交互式 REALITY 安装默认 `www.sega.com`。
- `--short-id` 默认 `20220701`，须为 2–16 位偶数长度十六进制，仅与 `--sni` 同用。
- `--auth` 默认 `mlkem768`（后量子认证），可选 `x25519`（密钥更短、非后量子认证）；两者均使用 `mlkem768x25519plus` 后量子密钥交换。
- `--mode` 默认 `native`（原始格式），可选 `xorpub`（混淆公钥部分）、`random`（全随机外观），客户端须与服务端一致。

一般保持默认认证和外观即可。在首次命令末尾加 `--help` 或 `install --help` 查看帮助。

</details>

回滚失败时，当前菜单只允许查看日志或退出。保留报出的 `/tmp/xray-rollback.*` 或 `/tmp/xray-install-rollback.*`，按快照恢复并核对服务状态后再重试。重新运行不会接续恢复。请勿并发运行。

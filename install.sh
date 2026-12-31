#!/usr/bin/env bash
# ==============================================================================
# Xray VLESS Encryption 极简一键安装脚本
# 系统支持: Debian 10+ / Ubuntu 20.04+
# 版本: v26.12.31
# ==============================================================================

set -euo pipefail

SCRIPT_VERSION="v26.12.31"
XRAY_BIN="/usr/local/bin/xray"
XRAY_CONFIG="/usr/local/etc/xray/config.json"
XRAY_INSTALL_URL="https://raw.githubusercontent.com/XTLS/Xray-install/e741a4f56d368afbb9e5be3361b40c4552d3710d/install-release.sh"
XRAY_INSTALL_SHA256="7f70c95f6b418da8b4f4883343d602964915e28748993870fd554383afdbe555"
ENCRYPTION_INFO="/root/xray_encryption_info.txt"
REALITY_INFO="/root/xray_reality_info.txt"       # public_key|sni|short_id
SUBSCRIPTION_INFO="/root/xray_vless_link.txt"
AUTH_MODE="mlkem768"
TRAFFIC_MODE="native"
INSTALL_MODE=""
REALITY_SHORT_ID_SET=false
ROLLBACK_DIR=""
INSTALL_ROLLBACK_DIR=""
RECOVERY_PENDING=false
STAGED_FILES=()

trap 'on_exit $?' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

C_RESET='\033[0m'; C_BOLD='\033[1m'
C_RED='\033[91m'; C_GREEN='\033[92m'; C_YELLOW='\033[93m'
C_BLUE='\033[94m'; C_CYAN='\033[96m'; C_MAGENTA='\033[95m'

color_enabled() {
    local fd="${1:-1}"
    [ -n "${NO_COLOR:-}" ] && return 1
    [ "${TERM:-}" = dumb ] && return 1
    [ "$fd" = 2 ] && [ -t 2 ] && return 0
    [ "$fd" = 1 ] && [ -t 1 ]
}
cecho() {
    local color="$1" message="$2" fd="${3:-1}"
    if color_enabled "$fd"; then
        printf '%b%s%b\n' "$color" "$message" "$C_RESET" >&"$fd"
    else
        printf '%s\n' "$message" >&"$fd"
    fi
}
info() { cecho "$C_YELLOW" "[!] $1" 2; }
success() { cecho "$C_GREEN" "[✔] $1" 2; }
warning() { cecho "$C_YELLOW" "[⚠] $1" 2; }
error() {
    cecho "$C_RED" "[✖] $1" 2
}
section_title() { cecho "$C_MAGENTA$C_BOLD" "◆ $1" 1; }

require_root_and_dependencies() {
    [ "$(id -u)" = 0 ] || { error "必须以 root 用户运行此脚本。"; exit 1; }
    local pm=""
    if command -v apt-get >/dev/null 2>&1; then pm=apt
    elif command -v dnf >/dev/null 2>&1; then pm=dnf
    elif command -v yum >/dev/null 2>&1; then pm=yum
    else error "仅支持 apt、dnf 或 yum 系统。"; exit 1; fi
    local tool missing
    local -a tools=(curl jq sha256sum pgrep ss setpriv openssl)
    for tool in "${tools[@]}"; do
        command -v "$tool" >/dev/null 2>&1 && continue
        info "正在安装依赖与进程、端口检查工具..."
        if [ "$pm" = apt ]; then
            if ! apt-get -o DPkg::Lock::Timeout=600 update ||
               ! apt-get -o DPkg::Lock::Timeout=600 install -y curl jq coreutils util-linux procps iproute2 openssl; then
                error "APT 依赖安装失败。"; return 1
            fi
        else
            "$pm" install -y curl jq coreutils util-linux procps-ng iproute openssl || { error "依赖安装失败。"; return 1; }
        fi
        for missing in "${tools[@]}"; do
            command -v "$missing" >/dev/null 2>&1 || { error "依赖安装失败，请检查 $missing。"; return 1; }
        done
        break
    done
}

# 0=占用，1=空闲，2=无法确认。
port_in_use() {
    local port="$1" listeners occupied
    if listeners=$(ss -H -lntu "sport = :$port" 2>/dev/null); then
        [[ -n $listeners ]]
        return
    fi
    if listeners=$(netstat -tuln 2>/dev/null) &&
       occupied=$(awk -v p=":$port" '$4 ~ p"$" {print "occupied"; exit}' <<< "$listeners"); then
        [[ -n $occupied ]]
        return
    fi
    return 2
}

check_port() {
    local status
    if port_in_use "$1"; then
        error "端口 $1 已被占用，请选择其他端口。"
        return 1
    else
        status=$?
        [ "$status" -eq 1 ] && return 0
        error "无法查询 TCP/UDP 监听状态，请检查 ss 或 netstat。"
        return 1
    fi
}

# 停服期间，旧配置的端口可能已被其他服务使用。
current_port() {
    [[ -f $XRAY_CONFIG ]] && [[ $(xray_active_state) == true ]] || return 0
    jq -r '.inbounds[0].port // empty' "$XRAY_CONFIG" 2>/dev/null || true
}

valid_port() { [ "${#1}" -le 5 ] && [[ "$1" =~ ^([1-9][0-9]*|0)$ ]] && [ "$1" -ge 1 ] && [ "$1" -le 65535 ]; }
valid_sni() {
    local label
    local -a sni_labels
    [[ "$1" =~ ^[A-Za-z0-9.-]+$ ]] || return 1
    [ "${#1}" -le 253 ] || return 1
    [[ "$1" != .* && "$1" != *. && "$1" != *..* ]] || return 1
    IFS='.' read -r -a sni_labels <<< "$1"
    for label in "${sni_labels[@]}"; do
        [ "${#label}" -ge 1 ] && [ "${#label}" -le 63 ] || return 1
        [[ "$label" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$ ]] || return 1
    done
    [ "${#sni_labels[@]}" -ge 2 ]
}
valid_short_id() { [[ "$1" =~ ^([0-9A-Fa-f]{2}){1,8}$ ]]; }
valid_uuid() { [[ "$1" =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]]; }
valid_auth() { [ "$1" = mlkem768 ] || [ "$1" = x25519 ]; }
valid_appearance() { [ "$1" = native ] || [ "$1" = xorpub ] || [ "$1" = random ]; }

service_account() {
    local user group
    user=$(systemctl show -p User xray 2>/dev/null) || return 1
    group=$(systemctl show -p Group xray 2>/dev/null) || return 1
    [[ "$user" = User=* && "$group" = Group=* && "$user$group" != *$'\n'* ]] || return 1
    user=${user#User=}; group=${group#Group=}
    user=${user:-root}; group=${group:-$(id -gn "$user")}
    id "$user" >/dev/null 2>&1 && getent group "$group" >/dev/null 2>&1 || return 1
    printf '%s:%s\n' "$user" "$group"
}

# 停止后必须确认 inactive，查询失败或服务仍在切换时保留现场。
stop_xray_unit() {
    local state
    systemctl stop xray && state=$(systemctl show -p ActiveState xray) &&
        [[ $state == ActiveState=inactive ]]
}

xray_active_state() {
    local state
    if state=$(systemctl show -p ActiveState xray 2>/dev/null); then
        case "$state" in
            ActiveState=active) printf 'true\n'; return 0 ;;
            ActiveState=inactive|ActiveState=failed) printf 'false\n'; return 0 ;;
        esac
    fi
    error "无法确认 Xray 服务运行状态，或服务正在切换状态。"
    return 1
}

normalize_official_writes() {
    local script="$1" content anchors
    # shellcheck disable=SC2016 # 固定上游源码，仅匹配字面量，不展开变量。
    local -a writes=(
        '    install -m 755 "${TMP_DIRECTORY}/$NAME" "/usr/local/bin/$NAME"'
        '    install -m 644 "${TMP_DIRECTORY}/$NAME" "${DAT_PATH}/$NAME"'
        '  install_file xray'
        '  install -d "$DAT_PATH"'
        '  install -m 644 "${dir_tmp}"/${file_dlc} "${DAT_PATH}"/${file_site}'
        '  install -m 644 "${dir_tmp}"/${file_ip} "${DAT_PATH}"/${file_ip}'
        '    install -d "$JSON_PATH"'
        '    echo "{}" >"${JSON_PATH}/config.json"'
        "  mkdir -p '/etc/systemd/system/xray.service.d'"
        "  mkdir -p '/etc/systemd/system/xray@.service.d/'"
        '  cat >/etc/systemd/system/xray.service <<EOF'
        '  cat >/etc/systemd/system/xray@.service <<EOF'
        '  chmod 644 /etc/systemd/system/xray.service /etc/systemd/system/xray@.service'
        $'ExecStart=/usr/local/bin/xray run -config ${JSON_PATH}/config.json" > \\\n      \'/etc/systemd/system/xray.service.d/10-donot_touch_single_conf.conf\''
        $'ExecStart=/usr/local/bin/xray run -config ${JSON_PATH}/%i.json" > \\\n      \'/etc/systemd/system/xray@.service.d/10-donot_touch_single_conf.conf\''
        '  systemctl daemon-reload'
        '    systemctl enable xray'
    )
    # 以字面量匹配单行或跨两行的写入点；全部恰好出现一次才发布。
    printf -v anchors '%s\034' "${writes[@]}"
    content=$(ANCHORS="$anchors" awk '
        BEGIN {
            n = split(ENVIRON["ANCHORS"], keys, "\034")
            for (i = 1; i < n; i++) required[keys[i]] = 1
        }
        {
            pair = previous "\n" $0
            previous = $0
            if ($0 in required) { seen[$0]++; $0 = $0 " || exit 1" }
            else if (pair in required) { seen[pair]++; $0 = $0 " || exit 1" }
            print
        }
        END { for (k in required) if (seen[k] != 1) exit 1 }
    ' "$script") || return 1
    printf '%s\n' "$content" > "$script"
}

run_official_installer() {
    local script_file log_file rc=0
    script_file=$(mktemp) || { error "无法创建官方安装程序临时文件。"; return 1; }
    log_file=$(mktemp) || { rm -f -- "$script_file"; error "无法创建安装日志。"; return 1; }
    trap 'rm -f -- "${script_file:-}" "${log_file:-}"; trap - RETURN' RETURN
    # 只复用当前安装事务已校验、已处理的内存副本，不信任磁盘缓存。
    if [[ $1 == install-geodata && -n ${official_payload:-} ]]; then
        printf '%s\n' "$official_payload" > "$script_file" || return 1
    else
        if ! curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 --connect-timeout 10 --max-time 120 "$XRAY_INSTALL_URL" > "$script_file"; then
            error "下载官方 Xray 安装脚本失败。"; return 1
        fi
        if ! printf '%s  %s\n' "$XRAY_INSTALL_SHA256" "$script_file" | sha256sum -c --status; then
            error "官方安装脚本校验失败，已拒绝执行。"; return 1
        fi
        # 摘要校验后，仅改写固定源码末尾的停止状态判断；其他 return/exit 原样保留。
        local source_text stopped_tail
        source_text=$(<"$script_file")
        stopped_tail=$'    [[ "$XRAY_RUNNING" -eq \'1\' ]] && start_xray\n  else\n'
        if [[ $source_text != *"$stopped_tail"* || ${source_text#*"$stopped_tail"} == *"$stopped_tail"* ]]; then
            error "官方安装脚本末尾语义不匹配，已拒绝执行。"; return 1
        fi
        printf '%s\n' "${source_text/"$stopped_tail"/$'    if [[ "$XRAY_RUNNING" -eq \'1\' ]]; then start_xray; fi\n  else\n'}" > "$script_file" || return 1
        normalize_official_writes "$script_file" || { error "官方安装脚本写入检查未匹配，已拒绝执行。"; return 1; }
        if [[ $1 == install && -v official_payload ]]; then
            official_payload=$(<"$script_file") || return 1
        fi
    fi
    DAT_PATH=/usr/local/share/xray JSON_PATH=/usr/local/etc/xray JSONS_PATH='' \
        bash "$script_file" "$@" >"$log_file" 2>&1 || rc=$?
    if [ "$rc" -ne 0 ]; then
        error "官方 Xray 安装程序执行失败，以下为末尾日志："
        tail -n 30 "$log_file" >&2 || true
        return "$rc"
    fi
}

latest_xray_version() {
    local tag
    tag=$(curl --fail --silent --show-error --location \
        --connect-timeout 10 --max-time 30 \
        -H 'Accept: application/vnd.github+json' \
        -H 'User-Agent: vless-encryption-installer' \
        https://api.github.com/repos/XTLS/Xray-core/releases/latest \
        | jq -r '.tag_name // empty') || return 1
    tag=${tag#v}
    [[ "$tag" =~ ^[0-9]+\.[0-9]+\.[0-9]+([.-][0-9A-Za-z.-]+)?$ ]] || return 1
    printf '%s\n' "$tag"
}

xray_executable() {
    [[ -f "$XRAY_BIN" && ! -L "$XRAY_BIN" && -x "$XRAY_BIN" ]]
}

current_xray_version() {
    local output version
    xray_executable || return 1
    output=$("$XRAY_BIN" version 2>/dev/null) || return 1
    version=$(awk 'NR==1 {if ($1 == "Xray") print $2; exit}' <<< "$output")
    version=${version#v}
    [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+([.-][0-9A-Za-z.-]+)?$ ]] || return 1
    printf '%s\n' "$version"
}

extract_vlessenc_value() {
    local output="$1" section="$2" field="$3"
    awk -v section="$section" -v field="$field" '
        $0 == section { inside=1; next }
        inside && /^Authentication:/ { exit }
        inside && $0 ~ ("\"" field "\":[[:space:]]*\"") {
            value=$0; sub(/^[^"]*"[^"]*":[[:space:]]*"/, "", value); sub(/".*$/, "", value); print value; exit
        }
    ' <<< "$output"
}

validate_encryption_token() {
    local token="$1" expected_rtt="$2" prefix mode rtt segment valid_key=false
    local -a fields

    [[ "$token" != *$'\n'* && "$token" != *. ]] || return 1
    IFS='.' read -r -a fields <<< "$token"
    [ "${#fields[@]}" -ge 4 ] || return 1
    prefix=${fields[0]}; mode=${fields[1]}; rtt=${fields[2]}
    [ "$prefix" = mlkem768x25519plus ] && valid_appearance "$mode" && [ "$rtt" = "$expected_rtt" ] || return 1

    # Xray accepts optional short dot-separated padding fields. All segments
    # (padding or key) must be URL-safe Base64 characters; key fields differ
    # by direction/authentication mode.
    for segment in "${fields[@]:3}"; do
        [ -n "$segment" ] || return 1
        [[ "$segment" =~ ^[A-Za-z0-9_-]+$ ]] || return 1
        if [ "${#segment}" -lt 20 ]; then
            continue
        fi
        # Unpadded base64url: check both the length and unused low bits.
        case ${#segment} in
            43) [[ $segment == *[AEIMQUYcgkosw048] ]] || return 1 ;;
            86) [[ $rtt != 0rtt && $segment == *[AQgw] ]] || return 1 ;;
            1579) [[ $rtt == 0rtt && $segment == *[AEIMQUYcgkosw048] ]] || return 1 ;;
            *) return 1 ;;
        esac
        valid_key=true
    done
    [ "$valid_key" = true ]
}

derive_public_key() {
    # Feed PKCS#8 DER on stdin; never put private material in process arguments.
    local header size padding='='
    case $1 in
        x25519) header='\x30\x2e\x02\x01\x00\x30\x05\x06\x03\x2b\x65\x6e\x04\x22\x04\x20'; size=32 ;;
        mlkem768) header='\x30\x54\x02\x01\x00\x30\x0b\x06\x09\x60\x86\x48\x01\x65\x03\x04\x04\x02\x04\x42\x80\x40'; size=1184; padding='==' ;;
        mldsa65) header='\x30\x34\x02\x01\x00\x30\x0b\x06\x09\x60\x86\x48\x01\x65\x03\x04\x03\x12\x04\x22\x80\x20'; size=1952 ;;
        *) return 1 ;;
    esac
    { printf '%b' "$header" && printf '%s%s' "$2" "$padding" | tr '_-' '/+' | base64 -d; } |
        openssl pkey -inform DER -passin pass: -pubout -outform DER 2>/dev/null |
        tail -c "$size" | base64 -w0 | tr '/+' '_-' | tr -d '='
}

match_mlkem_key() {
    local derived version
    version=$(openssl version) || return 1
    if [[ $version =~ ^OpenSSL[[:space:]](1\.1\.1|3\.[0-4]\.) ]]; then
        # Before OpenSSL 3.5 only check the FIPS 203 key identifier:
        # rho = SHA3-512(d || 0x03)[:32], the last 32 bytes of ek.
        derived=$({ printf '%s==' "$1" | tr '_-' '/+' | base64 -d | head -c 32 && printf '\003'; } |
            openssl dgst -sha3-512 -binary | head -c 32 | base64 -w0 | tr '/+' '_-') || return 1
        [[ ${#derived} == 44 && $derived == "${2:1536}=" ]]
    else
        derived=$(derive_public_key mlkem768 "$1") || return 1
        [[ $derived == "$2" ]]
    fi
}

validate_encryption_pair() {
    local decryption="$1" encryption="$2" timing private public derived i=3
    local -a server client
    IFS=. read -r -a server <<< "$decryption"
    IFS=. read -r -a client <<< "$encryption"
    timing=${server[2]:-}
    [[ "$timing" =~ ^[0-9]+(-[0-9]+)?s?$ ]] &&
        validate_encryption_token "$decryption" "$timing" &&
        validate_encryption_token "$encryption" 0rtt &&
        [[ "${server[1]}" == "${client[1]}" ]] && xray_executable || return 1

    # Padding may differ by direction; authentication keys must match in order.
    while (( i < ${#client[@]} && ${#client[i]} < 20 )); do (( ++i )); done
    for private in "${server[@]:3}"; do
        (( ${#private} >= 20 )) || continue
        public=${client[i]:-}
        if [[ ${#private} == 43 ]]; then
            derived=$(derive_public_key x25519 "$private") || return 1
            [[ ${#public} == 43 && $public == "$derived" ]] || return 1
        else
            [[ ${#public} == 1579 ]] && match_mlkem_key "$private" "$public" || return 1
        fi
        (( ++i ))
    done
    (( i == ${#client[@]} ))
}

generate_encryption_pair() {
    local out section decryption encryption
    xray_executable || { error "Xray 核心缺失、路径异常或不可执行。"; return 1; }
    out=$("$XRAY_BIN" vlessenc 2>/dev/null) || { error "生成 VLESS Encryption 配置失败。"; return 1; }
    [ -n "$out" ] || { error "生成 VLESS Encryption 配置失败。"; return 1; }
    if [ "$AUTH_MODE" = mlkem768 ]; then section="Authentication: ML-KEM-768, Post-Quantum"; else section="Authentication: X25519, not Post-Quantum"; fi
    decryption=$(extract_vlessenc_value "$out" "$section" decryption)
    encryption=$(extract_vlessenc_value "$out" "$section" encryption)
    if ! validate_encryption_token "$decryption" 600s ||
       ! validate_encryption_token "$encryption" 0rtt; then
        error "无法解析或校验 Xray 生成的 VLESS Encryption 密钥串。"
        return 1
    fi
    decryption=$(awk -F. -v m="$TRAFFIC_MODE" 'BEGIN{OFS="."}{$2=m;print}' <<< "$decryption")
    encryption=$(awk -F. -v m="$TRAFFIC_MODE" 'BEGIN{OFS="."}{$2=m;print}' <<< "$encryption")
    printf '%s|%s\n' "$decryption" "$encryption"
}

validate_reality_key() {
    [[ $1 =~ ^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$ ]]
}

generate_reality_keys() {
    local out private public
    xray_executable || { error "Xray 核心缺失、路径异常或不可执行。"; return 1; }
    out=$("$XRAY_BIN" x25519 2>/dev/null) || { error "生成 REALITY 密钥对失败。"; return 1; }
    private=$(awk '/^(PrivateKey:|Private key:)/ {print $NF; exit}' <<< "$out")
    public=$(awk '/^(Password|PublicKey:|Public key:)/ {print $NF; exit}' <<< "$out")
    if ! validate_reality_key "$private" || ! validate_reality_key "$public"; then
        error "无法解析或校验 REALITY 密钥对。"
        return 1
    fi
    printf '%s|%s\n' "$private" "$public"
}

write_config() {
    local port="$1" uuid="$2" decryption="$3" encryption="$4" mode="$5" private="${6:-}" public="${7:-}" sni="${8:-}" short_id="${9:-}"
    local tmp account enc_tmp reality_tmp snapshot merged path config_dir was_active
    local preserve="${10:-false}"
    cleanup_staged_files || warning "部分临时文件未能清理。"
    if [ -n "$ROLLBACK_DIR" ] && [ -d "$ROLLBACK_DIR" ]; then
        error "存在未完成恢复，请先处理快照：$ROLLBACK_DIR"; return 1
    fi
    for path in "$XRAY_CONFIG" "$ENCRYPTION_INFO" "$REALITY_INFO" "$SUBSCRIPTION_INFO"; do
        if [[ -L "$path" || ( -e "$path" && ! -f "$path" ) ]]; then
            error "配置或客户端信息不是普通文件，未写入：$path"; return 1
        fi
    done
    validate_encryption_pair "$decryption" "$encryption" || {
        error "VLESS Encryption 服务端与客户端密钥无效或不匹配，未修改配置。"; return 1
    }
    if [ "$mode" = reality ]; then
        validate_reality_key "$private" && validate_reality_key "$public" && valid_sni "$sni" && valid_short_id "$short_id" || return 1
    fi
    account=$(service_account) || { error "无法确定 Xray systemd 服务账户。"; return 1; }
    was_active=${11:-$(xray_active_state)} || return 1

    config_dir=${XRAY_CONFIG%/*}
    if [ -L "$config_dir" ]; then error "配置目录为符号链接，未修改：$config_dir"; return 1; fi
    if [ ! -d "$config_dir" ]; then install -d -m 0755 "$config_dir" || return 1; fi
    tmp=$(mktemp "${XRAY_CONFIG}.tmp.XXXXXX.json") || return 1
    STAGED_FILES+=("$tmp")
    chmod 600 "$tmp" || { rm -f "$tmp"; return 1; }
    if ! printf '%s\n' "$uuid" "$decryption" "$private" "$sni" "$short_id" |
        jq -Rne --argjson port "$port" --arg mode "$mode" '
          [inputs] as [$uuid, $decryption, $private, $sni, $sid] |
          {log:{loglevel:"warning"},inbounds:[{listen:"::",port:$port,protocol:"vless",
            settings:{users:[{id:$uuid,flow:"xtls-rprx-vision"}],decryption:$decryption},
            streamSettings:(if $mode == "reality" then {method:"raw",security:"reality",
              realitySettings:{show:false,target:($sni+":443"),xver:0,serverNames:[$sni],privateKey:$private,shortIds:[$sid]}}
              else {method:"raw",security:"none"} end)}],
            outbounds:[{protocol:"freedom",settings:{},streamSettings:{sockopt:{domainStrategy:"UseIPv4v6"}}}]}' > "$tmp"; then
        rm -f "$tmp"; return 1
    fi
    if [ "$preserve" = true ]; then
        if ! jq -se 'length == 1 and (.[0] | type == "object" and (.inbounds | type == "array" and length > 0))' "$XRAY_CONFIG" >/dev/null; then
            rm -f "$tmp"; error "现有配置必须为包含入站的单个 JSON 对象，未修改配置。"; return 1
        fi
        merged=$(mktemp "${XRAY_CONFIG}.tmp.XXXXXX.json") || { rm -f "$tmp"; return 1; }
        STAGED_FILES+=("$merged")
        # Only update owned parameters; preserve listeners, clients and user extensions.
        if ! jq --slurpfile new "$tmp" '
          .inbounds[0] |= (
            .port = $new[0].inbounds[0].port |
            .settings.decryption = $new[0].inbounds[0].settings.decryption |
            .settings.users = (.settings.clients // .settings.users) | del(.settings.clients) |
            .settings.users[0].id = $new[0].inbounds[0].settings.users[0].id |
            .streamSettings |= (
              .method = (.method // .network // "raw" | ascii_downcase) |
              if .method == "tcp" then .method = "raw" else . end |
              if .rawSettings == null and .tcpSettings != null then .rawSettings = .tcpSettings else . end |
              del(.network, .tcpSettings)) |
            if $new[0].inbounds[0].streamSettings.security == "reality" then
              if (.streamSettings.security // "" | ascii_downcase) == "reality" then
                .streamSettings.security = "reality" |
                .streamSettings.realitySettings |= (
                  .target = (.target // .dest) | del(.dest, .publicKey, .password) |
                  if .serverNames[0] != $new[0].inbounds[0].streamSettings.realitySettings.serverNames[0] then
                    .target = $new[0].inbounds[0].streamSettings.realitySettings.target |
                    .serverNames[0] = $new[0].inbounds[0].streamSettings.realitySettings.serverNames[0]
                  else . end |
                  .shortIds[0] = $new[0].inbounds[0].streamSettings.realitySettings.shortIds[0])
              else
                .streamSettings = ((.streamSettings // {}) * $new[0].inbounds[0].streamSettings)
              end
            else
              if (.streamSettings.security // "" | ascii_downcase) == "reality" then
                .streamSettings |= (del(.realitySettings) | .security = "none")
              else . end
            end) |
          if .outbounds != null then .outbounds |= map(
            if (.protocol // "" | ascii_downcase) == "freedom" then
              (if (.targetStrategy // "" | ascii_downcase) != "" and (.targetStrategy | ascii_downcase) != "asis" then .targetStrategy
               elif (.settings.targetStrategy // "") != "" then .settings.targetStrategy
               else .settings.domainStrategy // "" end) as $strategy |
              if ($strategy | ascii_downcase) != "" and ($strategy | ascii_downcase) != "asis" then
                .streamSettings.sockopt.domainStrategy = $strategy
              else . end |
              del(.targetStrategy, .settings.targetStrategy, .settings.domainStrategy)
            else . end)
          else . end' "$XRAY_CONFIG" > "$merged"; then
            rm -f "$tmp" "$merged"; return 1
        fi
        mv -Tf "$merged" "$tmp" || { rm -f "$tmp" "$merged"; return 1; }
    fi
    if ! jq -e '
        .inbounds[0].port as $port |
        all(.inbounds[1:][]; .port == null or
            (.port | tostring | split(",") |
             all(.[] | gsub("^[[:space:]]+|[[:space:]]+$"; "") | select(length > 0);
                split("-") | if length == 1 then (.[0] | tonumber) != $port
                elif length == 2 then $port < (.[0] | tonumber) or $port > (.[1] | tonumber)
                else error("invalid port range") end)))' "$tmp" >/dev/null; then
        rm -f "$tmp"; error "端口与保留的入站冲突或配置无效，未修改配置。"; return 1
    fi
    chown "$account" "$tmp" || { rm -f "$tmp"; return 1; }
    # Xray 校验错误可能包含完整私钥，不回显原始输出。
    if ! test_xray_config "$tmp" "$account" >/dev/null 2>&1; then
        error "Xray 配置校验失败，未替换现有配置。请检查入站参数和服务账户权限。"
        rm -f "$tmp"; return 1
    fi
    # 比较迁移后的配置和客户端材料；确实无变化时保留现有订阅和快照。
    if [[ $preserve == true && -f $XRAY_CONFIG && -f $ENCRYPTION_INFO && $(<"$ENCRYPTION_INFO") == "$encryption" ]] &&
       { [[ $mode == reality && -f $REALITY_INFO && $(<"$REALITY_INFO") == "$public|$sni|$short_id" ]] ||
         [[ $mode != reality && ! -e $REALITY_INFO ]]; }; then
        local equal
        equal=$(jq -s 'length == 2 and .[0] == .[1]' "$XRAY_CONFIG" "$tmp") || { rm -f "$tmp"; return 1; }
        if [[ $equal == true ]]; then
            cleanup_staged_files || warning "部分临时文件未能清理。"
            config_unchanged=true
            return 0
        fi
    fi
    snapshot=$(mktemp -d /tmp/xray-rollback.XXXXXX) || { rm -f "$tmp"; return 1; }
    STAGED_FILES+=("$snapshot")
    if ! chmod 700 "$snapshot" ||
       ! { [ ! -f "$XRAY_CONFIG" ] || cp -p "$XRAY_CONFIG" "$snapshot/config.json"; } ||
       ! { [ ! -f "$ENCRYPTION_INFO" ] || cp -p "$ENCRYPTION_INFO" "$snapshot/encryption.info"; } ||
       ! { [ ! -f "$REALITY_INFO" ] || cp -p "$REALITY_INFO" "$snapshot/reality.info"; } ||
       ! { [ ! -f "$SUBSCRIPTION_INFO" ] || cp -p "$SUBSCRIPTION_INFO" "$snapshot/subscription.info"; }; then
        rm -rf "$snapshot"; rm -f "$tmp"
        error "无法创建配置快照，未替换现有配置。"; return 1
    fi
    if [ "$was_active" = true ] && ! touch "$snapshot/was-active"; then
        rm -rf "$snapshot"; rm -f "$tmp"; return 1
    fi
    enc_tmp=$(mktemp "${ENCRYPTION_INFO}.tmp.XXXXXX") || { rm -rf "$snapshot"; rm -f "$tmp"; return 1; }
    STAGED_FILES+=("$enc_tmp")
    if ! chmod 600 "$enc_tmp" || ! printf '%s\n' "$encryption" > "$enc_tmp"; then
        rm -rf "$snapshot"; rm -f "$tmp" "$enc_tmp"; return 1
    fi
    if [ "$mode" = reality ]; then
        reality_tmp=$(mktemp "${REALITY_INFO}.tmp.XXXXXX") || { rm -rf "$snapshot"; rm -f "$tmp" "$enc_tmp"; return 1; }
        STAGED_FILES+=("$reality_tmp")
        if ! chmod 600 "$reality_tmp" || ! printf '%s|%s|%s\n' "$public" "$sni" "$short_id" > "$reality_tmp"; then
            rm -rf "$snapshot"; rm -f "$tmp" "$enc_tmp" "$reality_tmp"; return 1
        fi
    else
        reality_tmp=""
    fi
    # Only a config commit invalidates a link. Arm the outer backup here so
    # a core-only update or an early install failure never touches it.
    if [ -n "$INSTALL_ROLLBACK_DIR" ] && [ -f "$snapshot/subscription.info" ] &&
       ! mv -Tf -- "$snapshot/subscription.info" "$INSTALL_ROLLBACK_DIR/subscription.info"; then
        rm -rf -- "$snapshot"; rm -f -- "$tmp" "$enc_tmp" "$reality_tmp"
        error "无法保存订阅回滚材料，未替换配置。"; return 1
    fi
    ROLLBACK_DIR="$snapshot"
    if ! rm -f "$SUBSCRIPTION_INFO" || ! mv -Tf "$tmp" "$XRAY_CONFIG" ||
       ! mv -Tf "$enc_tmp" "$ENCRYPTION_INFO" ||
       ! { if [ "$mode" = reality ]; then mv -Tf "$reality_tmp" "$REALITY_INFO"; else rm -f "$REALITY_INFO"; fi; }; then
        error "提交配置或客户端信息失败。"
        rm -f "$tmp" "$enc_tmp" "$reality_tmp"
        if [ -z "$INSTALL_ROLLBACK_DIR" ]; then rollback_config || return 1; fi
        return 1
    fi
    # The caller still needs to apply or roll back the committed config.
    cleanup_staged_files || warning "部分临时文件未能清理。"
}

valid_ipv6() {
    local ip="$1" part tail left right count=0
    local -a parts
    [[ "$ip" != :* || "$ip" == ::* ]] && [[ "$ip" != *: || "$ip" == *:: ]] || return 1
    if [[ "$ip" == *.* ]]; then
        tail=${ip##*:}
        valid_ipv4 "$tail" || return 1
        ip=${ip%:*}:0:0
    fi
    [[ "$ip" =~ ^[0-9A-Fa-f:]+$ && "$ip" != *:::* ]] || return 1
    if [[ "$ip" == *::* ]]; then
        left=${ip%%::*}; right=${ip#*::}
        [[ "$right" != *::* ]] || return 1
        ip=${left:+$left:}$right
    else
        [[ "$ip" != :* && "$ip" != *: ]] || return 1
        left=full
    fi
    IFS=: read -r -a parts <<< "$ip"
    for part in "${parts[@]}"; do
        [[ "$part" =~ ^[0-9A-Fa-f]{1,4}$ ]] || return 1
        count=$((count + 1))
    done
    if [ "$left" = full ]; then [ "$count" = 8 ]; else [ "$count" -lt 8 ]; fi
}

valid_ipv4() {
    local octet
    local -a octets
    [[ "$1" =~ ^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$ ]] || return 1
    IFS=. read -r -a octets <<< "$1"
    for octet in "${octets[@]}"; do [ "$octet" -le 255 ] || return 1; done
}

cache_public_ip() {
    local ip="$1" file="$2" temporary
    [ -d "${file%/*}" ] || return 0
    temporary=$(mktemp "${file}.tmp.XXXXXX") || return 0
    if ! printf '%s\n' "$ip" > "$temporary" || ! mv -Tf -- "$temporary" "$file"; then
        rm -f -- "$temporary"
    fi
    return 0
}

public_ip() {
    local ip endpoint cache_file="/usr/local/etc/xray/.public-ip" expired required="${1:-}"
    if [[ -L ${cache_file%/*} ]]; then
        error "配置目录为符号链接，未读取或写入公网 IP 缓存。"; return 1
    fi
    # 缓存 1 天；不读取链接，不把失败请求的残缺输出当成地址。
    if [ -f "$cache_file" ] && [ ! -L "$cache_file" ] &&
       expired=$(find "$cache_file" -mmin +1440 2>/dev/null) && [ -z "$expired" ]; then
        ip=$(<"$cache_file")
        if { [[ "$required" != 6 ]] && valid_ipv4 "$ip"; } ||
           { [[ "$required" != 4 && "$ip" = \[*\] ]] && valid_ipv6 "${ip:1:${#ip}-2}"; }; then
            printf '%s\n' "$ip"; return
        fi
    fi
    for endpoint in https://api-ipv4.ip.sb/ip https://api.ipify.org https://ip.seeip.org; do
        [[ "$required" != 6 ]] || break
        if ip=$(curl -4fs --max-time 5 "$endpoint" 2>/dev/null) && valid_ipv4 "$ip"; then
            cache_public_ip "$ip" "$cache_file"
            printf '%s\n' "$ip"; return
        fi
    done
    for endpoint in https://api-ipv6.ip.sb/ip https://api64.ipify.org; do
        [[ "$required" != 4 ]] || break
        if ip=$(curl -6fs --max-time 5 "$endpoint" 2>/dev/null) && valid_ipv6 "$ip"; then
            cache_public_ip "[$ip]" "$cache_file"
            printf '[%s]\n' "$ip"; return
        fi
    done
    return 1
}

link_config() {
    jq -ces '
      if length == 1 then .[0].inbounds[0] else empty end |
      select((.protocol // "" | ascii_downcase) == "vless") |
      (.settings.clients // .settings.users)[0] as $user |
      (if $user.flow == null or $user.flow == "" then .settings.flow else $user.flow end) as $flow |
      (.streamSettings.method // .streamSettings.network // "raw" | ascii_downcase) as $method |
      (.streamSettings.security // "" | ascii_downcase | if . == "" then "none" else . end) as $security |
      select(($method == "tcp" or $method == "raw") and
             ($security == "none" or $security == "reality") and
             $flow == "xtls-rprx-vision" and $user.id and .port and
             (.settings.decryption | type == "string" and length > 0 and . != "none")) |
      {uuid: $user.id, port, security: $security, decryption: .settings.decryption,
       family: ((.listen // "::") as $listen |
                if $listen == "::" or $listen == "" then
                  if .streamSettings.sockopt.v6only == true then "6" else "" end
                elif ($listen | contains(":")) then "6" else "4" end),
       reality: .streamSettings.realitySettings}' "$XRAY_CONFIG" 2>/dev/null
}

reality_verify_key() {
    local seed verify
    seed=$(jq -r '.reality.mldsa65Seed // empty' <<< "$1") || return 1
    [[ -n $seed ]] || return 0
    validate_reality_key "$seed" || { error "ML-DSA-65 种子无效。"; return 1; }
    verify=$(derive_public_key mldsa65 "$seed") || { error "导出 ML-DSA-65 验证公钥需要支持该算法的 OpenSSL 3.5+。"; return 1; }
    [[ "$verify" =~ ^[A-Za-z0-9_-]{2602}[AEIMQUYcgkosw048]$ ]] || { error "无法推导 ML-DSA-65 验证公钥。"; return 1; }
    printf '%s' "$verify"
}

show_subscription() {
    local cfg address uuid port encryption security public sni sid link title verify
    if [ ! -f "$XRAY_CONFIG" ] || [ ! -f "$ENCRYPTION_INFO" ]; then
        error "缺少配置或客户端信息。"
        return 1
    fi
    cfg=$(link_config) || {
        error "首个入站不是可导出的 VLESS Encryption（RAW/TCP + Vision）配置。"
        return 1
    }
    local fields decryption required
    fields=$(jq -r '[.uuid, .port, .decryption, .security, .family] | @tsv' <<< "$cfg") || return 1
    IFS=$'\t' read -r uuid port decryption security required <<< "$fields"
    encryption=$(<"$ENCRYPTION_INFO") || return 1
    if ! valid_port "$port" || ! valid_uuid "$uuid" || ! validate_encryption_pair "$decryption" "$encryption"; then
        error "客户端加密信息或配置参数无效，或与服务端不匹配，未生成订阅链接。"; return 1
    fi
    if ! address=$(public_ip "$required") ||
       [[ ( "$required" == 4 && "$address" == *:* ) || ( "$required" == 6 && "$address" != *:* ) ]]; then
        error "无法获取与入站监听匹配的公网 IP，未生成订阅。"; return 1
    fi
    if [ "$security" = reality ]; then
        [ -f "$REALITY_INFO" ] || { error "缺少 REALITY 客户端信息。"; return 1; }
        IFS='|' read -r public sni sid < "$REALITY_INFO" || return 1
        local private derived
        private=$(jq -r '.reality.privateKey // empty' <<< "$cfg") || return 1
        validate_reality_key "$private" || { error "REALITY 私钥无效，未生成订阅。"; return 1; }
        derived=$(derive_public_key x25519 "$private") || { error "无法推导 REALITY 公钥。"; return 1; }
        if ! validate_reality_key "$derived" || [ "$derived" != "$public" ]; then
            error "REALITY 客户端公钥与配置私钥不对应，请先修改配置修复。"; return 1
        fi
        if ! validate_reality_key "$public" || ! valid_sni "$sni" || ! valid_short_id "$sid"; then
            error "REALITY 客户端信息无效，请先修改配置修复。"; return 1
        fi
        if ! jq -e --arg sni "$sni" --arg sid "$sid" '
            (.reality.serverNames | index($sni)) != null and
            (.reality.shortIds | map(ascii_downcase) | index($sid | ascii_downcase)) != null' <<< "$cfg" >/dev/null; then
            error "REALITY 客户端 SNI 或 Short ID 与配置不一致。"; return 1
        fi
        verify=$(reality_verify_key "$cfg") || return 1
        title=VLESS-E-REALITY
        link="security=reality&sni=${sni}&sid=${sid}&fp=chrome&pbk=${public}${verify:+&pqv=$verify}&flow=xtls-rprx-vision&type=tcp"
    else
        title=VLESS-E
        link="flow=xtls-rprx-vision&type=tcp&security=none"
    fi
    local host
    host=$(hostname) || return 1
    title=$(uri_encode "$host $title") || return 1
    # Validated tokens use only URI-unreserved characters.
    link="vless://${uuid}@${address}:${port}?encryption=${encryption}&${link}#${title}"
    local sub_tmp
    sub_tmp=$(mktemp "${SUBSCRIPTION_INFO}.tmp.XXXXXX") || return 1
    if ! chmod 600 "$sub_tmp" || ! printf '%s\n' "$link" > "$sub_tmp" || ! mv -Tf "$sub_tmp" "$SUBSCRIPTION_INFO"; then
        rm -f "$sub_tmp"
        error "保存订阅链接失败。"; return 1
    fi
    print_divider
    cecho "$C_CYAN" " --- VLESS 订阅信息 --- "
    echo " 模式: $([ "$security" = reality ] && echo 'VLESS Encryption + REALITY' || echo 'VLESS Encryption')"
    echo " 地址: $address"; echo " 端口: $port"; echo " UUID: $uuid"
    echo " 传输: tcp | 安全: $security"
    echo " 流控: xtls-rprx-vision"
    [ "$security" = reality ] || echo " security=none：无 TLS 外层，仍由 VLESS Encryption 加密。"
    echo " 客户端 encryption: $encryption"
    [ "$security" != reality ] || { echo " SNI: $sni"; echo " Short ID: $sid"; echo " PublicKey: $public"; echo " 指纹: chrome"; }
    print_divider; cecho "$C_GREEN" " 订阅链接（已保存到 $SUBSCRIPTION_INFO）："; echo; cecho "$C_GREEN" "$link"; print_divider
}

print_step() { cecho "$C_BLUE" "  [$1/$2] $3" 2; }
print_divider() { cecho "$C_CYAN" "────────────────────────────────────" 1; }

# xray-dual 同款菜单项：彩色编号 + 两列对齐
menu_item() { # <颜色> <编号> <说明>
    local color="$1" num="$2" label="$3"
    if color_enabled 1; then
        printf "  %b%-2s%b %-35s\n" "$color" "$num" "$C_RESET" "$label"
    else
        printf "  %-2s %-35s\n" "$num" "$label"
    fi
}

# 带颜色的默认值文本（NO_COLOR/非 tty 时纯文本，供 read -p 使用）
prompt_default() {
    if color_enabled 2; then printf '%b%s%b' "$C_CYAN" "$1" "$C_RESET"; else printf '%s' "$1"; fi
}

xray_status_line() {
    local version mode cfg
    if ! xray_executable; then
        if [[ -e "$XRAY_BIN" || -L "$XRAY_BIN" ]]; then cecho "$C_RED" " Xray 状态: 核心路径异常" 1
        else cecho "$C_RED" " Xray 状态: 未安装" 1; fi
        return
    fi
    version=$(current_xray_version) || version=未知
    local state_text state_color active
    if ! active=$(xray_active_state 2>/dev/null); then
        state_text="状态未知"; state_color="$C_YELLOW"
    elif [[ $active == true ]]; then
        state_text="运行中"; state_color="$C_GREEN"
    else
        state_text="未运行"; state_color="$C_YELLOW"
    fi
    if ! cfg=$(link_config); then
        mode="缺失或非受管 VLESS Encryption 配置"
    elif [ "$(jq -r '.security' <<< "$cfg")" = reality ]; then
        mode="VLESS Encryption + REALITY"
    else
        mode="VLESS Encryption"
    fi
    if color_enabled 1; then
        printf ' Xray 状态: %b已安装%b | %b%s%b | 版本: %b%s%b\n' \
            "$C_GREEN" "$C_RESET" "$state_color" "$state_text" "$C_RESET" "$C_CYAN" "$version" "$C_RESET"
    else
        printf ' Xray 状态: 已安装 | %s | 版本: %s\n' "$state_text" "$version"
    fi
    cecho "$C_CYAN" " 当前配置: $mode" 1
}

xray_pids() {
    local candidates rc pid exe
    if candidates=$(pgrep -x xray); then :; else
        rc=$?; [ "$rc" -eq 1 ] && return 0; return 2
    fi
    for pid in $candidates; do
        [[ "$pid" =~ ^[1-9][0-9]*$ ]] || return 2
        if ! exe=$(readlink "/proc/$pid/exe"); then
            [ ! -d "/proc/$pid" ] && continue
            return 2
        fi
        if [[ "$exe" = "$XRAY_BIN" || "$exe" = "$XRAY_BIN (deleted)" ]]; then printf '%s\n' "$pid"; fi
    done
}

stop_xray_processes() {
    local pids pid exe attempt
    pids=$(xray_pids) || return 1
    for pid in $pids; do
        if ! exe=$(readlink "/proc/$pid/exe"); then
            [ ! -d "/proc/$pid" ] && continue
            return 1
        fi
        [[ "$exe" = "$XRAY_BIN" || "$exe" = "$XRAY_BIN (deleted)" ]] || continue
        if ! kill -TERM "$pid"; then [ ! -d "/proc/$pid" ] || return 1; fi
    done
    for ((attempt=0; attempt<5; attempt++)); do
        pids=$(xray_pids) || return 1
        [ -z "$pids" ] && return 0
        sleep 1
    done
    return 1
}

has_xray_residue() {
    local path pids
    for path in "$XRAY_BIN" "$XRAY_CONFIG" "$ENCRYPTION_INFO" "$REALITY_INFO" "$SUBSCRIPTION_INFO" \
        /usr/local/etc/xray /usr/local/share/xray /var/log/xray \
        /etc/systemd/system/xray.service /etc/systemd/system/xray@.service \
        /etc/systemd/system/xray.service.d /etc/systemd/system/xray@.service.d; do
        if [ -e "$path" ] || [ -L "$path" ]; then return 0; fi
    done
    pids=$(xray_pids) || return 0
    [ -n "$pids" ]
}

uninstall_xray() {
    local confirm was_active units
    if ! has_xray_residue; then
        info "Xray 未安装，无需卸载。"
        return 0
    fi
    echo
    cecho "$C_YELLOW" "  即将卸载 Xray，清除 Xray 的全部配置和日志。"
    cecho "$C_YELLOW" "  这不仅限于本脚本生成的文件；成功后还会删除本脚本，操作不可恢复。"
    read -r -p "  确定继续？[y/N]: " confirm || { error "读取确认失败，已取消卸载。"; return 2; }
    if [[ ! "$confirm" =~ ^[yY]$ ]]; then info "已取消卸载。"; return 0; fi
    print_step 1 3 "正在停止并卸载 Xray..."
    was_active=$(xray_active_state) || return 1
    if [ -f /etc/systemd/system/xray.service ] || [ "$was_active" = true ]; then
        stop_xray_unit || { error "停止 Xray 失败，已中止卸载。"; return 1; }
        systemctl disable xray || { error "禁用 Xray 失败，已中止卸载。"; return 1; }
    fi
    stop_xray_processes || { error "无法确认 Xray 残留进程已停止，已中止卸载。"; return 1; }
    if [[ -f "$XRAY_BIN" && -d "$(dirname "$XRAY_CONFIG")" &&
          -f /etc/systemd/system/xray.service && -f /etc/systemd/system/xray@.service &&
          -d /etc/systemd/system/xray.service.d && -d /etc/systemd/system/xray@.service.d ]]; then
        # 官方 --purge 会删除共享的 logrotate@ 模板，配置和日志由下方清理。
        if ! run_official_installer remove; then error "Xray 卸载失败。"; return 1; fi
    else
        info "安装文件不完整，仅清理残留。"
    fi
    print_step 2 3 "正在清除配置和客户端信息..."
    if ! rm -rf /usr/local/etc/xray /usr/local/share/xray /var/log/xray \
            /etc/systemd/system/xray.service.d /etc/systemd/system/xray@.service.d ||
       ! rm -f "$XRAY_BIN" /etc/systemd/system/xray.service /etc/systemd/system/xray@.service \
            "$ENCRYPTION_INFO" "$REALITY_INFO" "$SUBSCRIPTION_INFO"; then
        error "残留文件清理失败，保留本脚本以便重试。"; return 1
    fi
    systemctl daemon-reload || { error "systemd 重载失败。"; return 1; }
    print_step 3 3 "正在确认卸载结果..."
    stop_xray_processes || { error "仍有 Xray 残留进程。"; return 1; }
    units=$(systemctl list-unit-files --no-legend 2>/dev/null) || { error "无法确认 systemd 卸载结果，保留本脚本以便重试。"; return 1; }
    if [ -e "$XRAY_BIN" ] || [ -L "$XRAY_BIN" ] || awk '{print $1}' <<< "$units" | grep -qx 'xray.service'; then
        error "仍检测到 Xray 文件或服务，请使用菜单 5 查看日志。"
        return 1
    fi

    if [ -f "${0:-}" ] && ! rm -f -- "$0"; then
        error "本脚本删除失败，请手动删除 $0"; return 1
    fi
    success "Xray、配置、客户端信息及本脚本已清除。"
}

restore_file() {
    local source="$1" target="$2" temporary
    temporary=$(mktemp "${target}.restore.XXXXXX") || return 1
    if ! cp -pP --remove-destination "$source" "$temporary" || ! mv -Tf "$temporary" "$target"; then
        rm -f "$temporary"
        return 1
    fi
}

cleanup_staged_files() {
    local path
    local -a remaining=()
    for path in "${STAGED_FILES[@]:-}"; do
        [ -n "$path" ] || continue
        [[ "$path" != "$ROLLBACK_DIR" && "$path" != "$INSTALL_ROLLBACK_DIR" ]] || continue
        [[ -e "$path" || -L "$path" ]] || continue
        rm -rf -- "$path" || remaining+=("$path")
    done
    STAGED_FILES=("${remaining[@]}")
    [ "${#remaining[@]}" -eq 0 ]
}

on_exit() {
    local status="${1:-1}" was_active=false failed=false
    trap - EXIT INT TERM

    if [ "${RECOVERY_PENDING:-false}" = true ]; then
        failed=true
    else
        if [ -n "$INSTALL_ROLLBACK_DIR" ]; then
            restore_install_snapshot || failed=true
        elif [ -n "$ROLLBACK_DIR" ]; then
            [ ! -f "$ROLLBACK_DIR/was-active" ] || was_active=true
            RECOVERY_PENDING=true
            if stop_xray_unit && stop_xray_processes && rollback_config true; then
                if "$was_active"; then restart_xray || failed=true; fi
                if ! "$failed"; then clear_rollback; fi
            else
                failed=true
            fi
        fi
    fi
    cleanup_staged_files || warning "部分临时文件未能清理。"
    if "$failed"; then
        error "退出恢复未完成，请检查保留材料：${INSTALL_ROLLBACK_DIR:-${ROLLBACK_DIR:-$XRAY_CONFIG}}"
        [ "$status" -ne 0 ] || status=1
    fi
    exit "$status"
}

rollback_config() {
    if [ -z "$ROLLBACK_DIR" ] || [ ! -d "$ROLLBACK_DIR" ]; then return 0; fi
    RECOVERY_PENDING=true
    error "正在恢复上一次可用配置..."
    local failed=false
    if [ -f "$ROLLBACK_DIR/config.json" ]; then restore_file "$ROLLBACK_DIR/config.json" "$XRAY_CONFIG" || failed=true; else rm -f "$XRAY_CONFIG" || failed=true; fi
    if [ -f "$ROLLBACK_DIR/encryption.info" ]; then restore_file "$ROLLBACK_DIR/encryption.info" "$ENCRYPTION_INFO" || failed=true; else rm -f "$ENCRYPTION_INFO" || failed=true; fi
    if [ -f "$ROLLBACK_DIR/reality.info" ]; then restore_file "$ROLLBACK_DIR/reality.info" "$REALITY_INFO" || failed=true; else rm -f "$REALITY_INFO" || failed=true; fi
    if [ -f "$ROLLBACK_DIR/subscription.info" ]; then restore_file "$ROLLBACK_DIR/subscription.info" "$SUBSCRIPTION_INFO" || failed=true; else rm -f "$SUBSCRIPTION_INFO" || failed=true; fi
    if [ -f "$XRAY_CONFIG" ] && ! test_xray_config "$XRAY_CONFIG" >/dev/null 2>&1; then failed=true; fi
    if [ "$failed" = true ]; then
        error "配置回滚失败，请手动恢复；快照保留在 $ROLLBACK_DIR"
        return 1
    fi
    if [ "${1:-false}" != true ]; then clear_rollback; fi
    success "配置回滚完成。"
}
clear_rollback() {
    local dir="$ROLLBACK_DIR"
    ROLLBACK_DIR="" RECOVERY_PENDING=false
    [ -z "$dir" ] || rm -rf -- "$dir" || warning "未能清理配置快照：$dir"
}

xray_enabled_state() {
    local state
    state=$(systemctl show -p UnitFileState xray 2>/dev/null) || return 1
    case "$state" in
        UnitFileState=enabled|UnitFileState=enabled-runtime|UnitFileState=disabled|UnitFileState=static|UnitFileState=indirect|UnitFileState=linked|UnitFileState=linked-runtime|UnitFileState=alias)
            printf '%s\n' "${state#UnitFileState=}" ;;
        *) error "无法确认 Xray 服务启用状态。"; return 1 ;;
    esac
}

restore_enablement() {
    local desired current
    [ -f "$INSTALL_ROLLBACK_DIR/enablement" ] || return 0
    desired=$(< "$INSTALL_ROLLBACK_DIR/enablement")
    current=$(xray_enabled_state) || return 1
    [ "$desired" != "$current" ] || return 0
    case "$desired" in
        enabled) systemctl disable xray && systemctl enable xray || return 1 ;;
        enabled-runtime) systemctl disable xray && systemctl enable --runtime xray || return 1 ;;
        disabled) systemctl disable xray || return 1 ;;
        *) error "服务启用状态已改变，请按快照手动恢复：$desired"; return 1 ;;
    esac
    current=$(xray_enabled_state) && [ "$desired" = "$current" ]
}

begin_install_snapshot() {
    local dir geo was_active enabled=''
    if { [ -n "$INSTALL_ROLLBACK_DIR" ] && [ -d "$INSTALL_ROLLBACK_DIR" ]; } ||
       { [ -n "$ROLLBACK_DIR" ] && [ -d "$ROLLBACK_DIR" ]; }; then
        error "存在未完成恢复，请先处理快照：${INSTALL_ROLLBACK_DIR:-$ROLLBACK_DIR}"; return 1
    fi
    was_active=$(xray_active_state) || return 1
    case "${1:-}" in
        update) validate_retained_file_logs "$XRAY_CONFIG" || return 1 ;;
        reinstall)
            if [[ ( "$was_active" == true || ! -f "$XRAY_BIN" ) && ( -e "$XRAY_CONFIG" || -L "$XRAY_CONFIG" ) ]]; then
                validate_retained_file_logs "$XRAY_CONFIG" allow_comments || return 1
            fi ;;
    esac
    if [ -f /etc/systemd/system/xray.service ]; then enabled=$(xray_enabled_state) || return 1; fi
    dir=$(mktemp -d /tmp/xray-install-rollback.XXXXXX) || return 1
    STAGED_FILES+=("$dir")
    if ! chmod 700 "$dir" ||
       ! { [[ ! -e "$XRAY_BIN" && ! -L "$XRAY_BIN" ]] || cp -pP "$XRAY_BIN" "$dir/xray"; } ||
       ! { [[ ! -e "$XRAY_CONFIG" && ! -L "$XRAY_CONFIG" ]] || cp -pP "$XRAY_CONFIG" "$dir/config.json"; } ||
       ! { [[ ! -e "$ENCRYPTION_INFO" && ! -L "$ENCRYPTION_INFO" ]] || cp -pP "$ENCRYPTION_INFO" "$dir/encryption.info"; } ||
       ! { [[ ! -e "$REALITY_INFO" && ! -L "$REALITY_INFO" ]] || cp -pP "$REALITY_INFO" "$dir/reality.info"; }; then
        rm -rf "$dir"
        return 1
    fi
    if ! { [ -d /usr/local/etc/xray ] || touch "$dir/config-dir-absent"; } ||
       ! { [ -d /usr/local/share/xray ] || touch "$dir/geo-dir-absent"; } ||
       ! { [ -z "$enabled" ] || printf '%s\n' "$enabled" > "$dir/enablement"; }; then
        rm -rf "$dir"; return 1
    fi
    for geo in geoip.dat geosite.dat; do
        if [[ -e "/usr/local/share/xray/$geo" || -L "/usr/local/share/xray/$geo" ]] && ! cp -pP "/usr/local/share/xray/$geo" "$dir/$geo"; then
            rm -rf "$dir"; return 1
        fi
    done
    if [ "$was_active" = true ]; then
        touch "$dir/was-active" || { rm -rf "$dir"; return 1; }
    fi
    if [ -f /etc/systemd/system/xray.service ]; then
        cp -pP /etc/systemd/system/xray.service "$dir/xray.service" || { rm -rf "$dir"; return 1; }
    fi
    INSTALL_ROLLBACK_DIR="$dir"
}
restore_install_snapshot() {
    if [ -z "$INSTALL_ROLLBACK_DIR" ] || [ ! -d "$INSTALL_ROLLBACK_DIR" ]; then return 0; fi
    RECOVERY_PENDING=true
    error "正在恢复安装前的配置和 Xray 核心..."
    local failed=false geo fresh=false was_active
    [[ -f "$INSTALL_ROLLBACK_DIR/xray.service" || -L "$INSTALL_ROLLBACK_DIR/xray.service" ]] || fresh=true
    was_active=$(xray_active_state) || return 1
    if [ -f /etc/systemd/system/xray.service ] || [ "$was_active" = true ]; then
        if ! stop_xray_unit; then
            error "停止 Xray 失败，未覆盖文件；快照保留在 $INSTALL_ROLLBACK_DIR"; return 1
        fi
        if [ "$fresh" = true ] && ! systemctl disable --now xray; then
            error "禁用 Xray 失败，未覆盖文件；快照保留在 $INSTALL_ROLLBACK_DIR"; return 1
        fi
    fi
    if ! stop_xray_processes; then
        error "无法确认残留进程已停止；快照保留在 $INSTALL_ROLLBACK_DIR"; return 1
    fi
    if [[ -f "$INSTALL_ROLLBACK_DIR/xray" || -L "$INSTALL_ROLLBACK_DIR/xray" ]]; then restore_file "$INSTALL_ROLLBACK_DIR/xray" "$XRAY_BIN" || failed=true; else rm -f "$XRAY_BIN" || failed=true; fi
    if [[ -f "$INSTALL_ROLLBACK_DIR/config.json" || -L "$INSTALL_ROLLBACK_DIR/config.json" ]]; then restore_file "$INSTALL_ROLLBACK_DIR/config.json" "$XRAY_CONFIG" || failed=true; else rm -f "$XRAY_CONFIG" || failed=true; fi
    if [[ -f "$INSTALL_ROLLBACK_DIR/encryption.info" || -L "$INSTALL_ROLLBACK_DIR/encryption.info" ]]; then restore_file "$INSTALL_ROLLBACK_DIR/encryption.info" "$ENCRYPTION_INFO" || failed=true; else rm -f "$ENCRYPTION_INFO" || failed=true; fi
    if [[ -f "$INSTALL_ROLLBACK_DIR/reality.info" || -L "$INSTALL_ROLLBACK_DIR/reality.info" ]]; then restore_file "$INSTALL_ROLLBACK_DIR/reality.info" "$REALITY_INFO" || failed=true; else rm -f "$REALITY_INFO" || failed=true; fi
    if [ -f "$INSTALL_ROLLBACK_DIR/subscription.info" ]; then
        restore_file "$INSTALL_ROLLBACK_DIR/subscription.info" "$SUBSCRIPTION_INFO" || failed=true
    fi
    for geo in geoip.dat geosite.dat; do
        if [[ -f "$INSTALL_ROLLBACK_DIR/$geo" || -L "$INSTALL_ROLLBACK_DIR/$geo" ]]; then
            restore_file "$INSTALL_ROLLBACK_DIR/$geo" "/usr/local/share/xray/$geo" || failed=true
        else
            rm -f "/usr/local/share/xray/$geo" || failed=true
        fi
    done
    if [[ -f "$INSTALL_ROLLBACK_DIR/xray.service" || -L "$INSTALL_ROLLBACK_DIR/xray.service" ]]; then
        restore_file "$INSTALL_ROLLBACK_DIR/xray.service" /etc/systemd/system/xray.service || failed=true
    elif [ ! -f "$INSTALL_ROLLBACK_DIR/xray" ]; then
        rm -f /etc/systemd/system/xray.service /etc/systemd/system/xray@.service || failed=true
        rm -rf /etc/systemd/system/xray.service.d /etc/systemd/system/xray@.service.d || failed=true
    fi
    if [ -f "$INSTALL_ROLLBACK_DIR/config-dir-absent" ] && [ -d /usr/local/etc/xray ]; then
        rmdir --ignore-fail-on-non-empty /usr/local/etc/xray || failed=true
    fi
    if [ -f "$INSTALL_ROLLBACK_DIR/geo-dir-absent" ] && [ -d /usr/local/share/xray ]; then
        rmdir --ignore-fail-on-non-empty /usr/local/share/xray || failed=true
    fi
    systemctl daemon-reload || failed=true
    restore_enablement || failed=true
    if [ "$failed" = false ] && [ -f "$INSTALL_ROLLBACK_DIR/was-active" ] && [ -x "$XRAY_BIN" ]; then
        restart_xray || failed=true
    fi
    if [ "$failed" = true ]; then
        error "安装回滚失败，请手动恢复；快照保留在 $INSTALL_ROLLBACK_DIR"; return 1
    fi
    clear_install_snapshot
    success "安装回滚完成。"
}
clear_install_snapshot() {
    local outer="$INSTALL_ROLLBACK_DIR" inner="$ROLLBACK_DIR" dir
    # 内层对应中间状态。先解除两层恢复，再清理任何快照。
    ROLLBACK_DIR="" INSTALL_ROLLBACK_DIR="" RECOVERY_PENDING=false
    for dir in "$inner" "$outer"; do
        [ -z "$dir" ] || rm -rf -- "$dir" || warning "未能清理安装快照：$dir"
    done
}
validate_install_paths() {
    local path
    # 官方 install 会原地写核心和数据；链接不能靠替换路径回滚其目标。
    for path in "$XRAY_BIN" /usr/local/share/xray/geoip.dat /usr/local/share/xray/geosite.dat; do
        if [[ -L "$path" || ( -e "$path" && ! -f "$path" ) ]]; then
            error "安装写入目标不是普通文件，未更改：$path"; return 1
        fi
    done
    for path in /usr/local/etc/xray /usr/local/share/xray; do
        if [[ -L "$path" || ( -e "$path" && ! -d "$path" ) ]]; then
            error "安装目录不是普通目录，未更改：$path"; return 1
        fi
    done
}

repair_log_paths() {
    if [[ ! -f "$1" ]]; then
        error "核心缺失，无法读取保留的配置文件：$1。"
        return 1
    fi
    if ! command -v python3 >/dev/null 2>&1; then
        error "核心缺失，需 Python 3 校验保留的配置；请安装 python3 后重试。"
        return 1
    fi
    # Preserve duplicate keys and reject jq's nonstandard numeric literals.
    if ! python3 -I - "$1" 2>/dev/null <<'PY'
import json
import sys

class Object(list):
    pass

def invalid_constant(value):
    raise ValueError(value)

with open(sys.argv[1], encoding="utf-8") as source:
    config = json.load(source, object_pairs_hook=Object, parse_constant=invalid_constant)
if not isinstance(config, Object):
    raise ValueError("expected one config object")
for key, log in config:
    if key.casefold() != "log" or log is None:
        continue
    if not isinstance(log, Object):
        raise ValueError("invalid log settings")
    for name, path in log:
        if name.casefold() not in ("access", "error") or path in (None, "", "none"):
            continue
        if not isinstance(path, str) or "\0" in path:
            raise ValueError("invalid log path")
        print(json.dumps(path))
PY
    then
        error "核心缺失，无法核对日志设置。请先将现有配置修正为单个有效 JSON 对象后重试。"
        return 1
    fi
}

service_workdir() {
    local workdir
    if ! workdir=$(systemctl show -p WorkingDirectory xray 2>/dev/null) ||
       [[ "$workdir" != WorkingDirectory=* || "$workdir" == *$'\n'* ]]; then
        error "无法读取 Xray 服务工作目录。"; return 1
    fi
    workdir=${workdir#WorkingDirectory=}; workdir=${workdir:-/}
    [[ "$workdir" != '~' ]] || workdir=$(getent passwd "$1" | cut -d: -f6) || return 1
    [[ "$workdir" == /* ]] || { error "无法确定 Xray 服务工作目录。"; return 1; }
    printf '%s\n' "$workdir"
}

# run -test opens configured logs (0600), even before the service starts.
test_xray_config() {
    local account="${2:-}" workdir
    xray_executable || return 1
    [[ -n "$account" ]] || account=$(service_account) || return 1
    workdir=$(service_workdir "${account%:*}") || return 1
    # shellcheck disable=SC2016 # Change directory after switching credentials.
    setpriv --reuid "${account%:*}" --regid "${account#*:}" --clear-groups --no-new-privs -- \
        env -u xray.location.confdir -u XRAY_LOCATION_CONFDIR -u xray.json.strict -u XRAY_JSON_STRICT \
        bash -c 'cd -P -- "$1" && exec "$2" run -test -config "$3"' bash "$workdir" "$XRAY_BIN" "$1"
}

validate_retained_file_logs() {
    local paths entry path account workdir='' has_log
    if [[ ! -f "$XRAY_BIN" ]]; then
        paths=$(repair_log_paths "$1") || return 1
    else
        if [[ -f "$1" ]] && has_log=$(jq -cs '
            if length != 1 or (.[0] | type) != "object" then error("expected one config object") else .[0] end
            | any(keys_unsorted[]; ascii_downcase == "log")' "$1" 2>/dev/null); then
            [[ "$has_log" == true ]] || return 0
        elif [[ "${2:-}" != allow_comments || ! -f "$1" ]]; then
            error "现有配置必须是单个 JSON 对象，未继续操作。"
            return 1
        fi
        xray_executable || { error "Xray 核心缺失、路径异常或不可执行。"; return 1; }
        # Dump original bytes to retain Xray's duplicate-key semantics; it opens no logs.
        if ! paths=$(env -u xray.location.confdir -u XRAY_LOCATION_CONFDIR -u xray.json.strict -u XRAY_JSON_STRICT \
            "$XRAY_BIN" run -dump -config "$1" 2>/dev/null | jq -cs '
            if length != 1 or (.[0] | type) != "object" then error("expected one config object") else .[0] end
            | (.log // {})
            | if ((.logLevel // "") | ascii_downcase) == "none" then empty else (.access, .error) end
            | select(. != null and . != "" and . != "none")
            | if type != "string" or index("\u0000") != null then error("invalid log path") else . end
            ' 2>/dev/null); then
            error "无法读取现有 Xray 配置中的日志设置，未继续操作。"
            return 1
        fi
    fi
    [[ -n "$paths" ]] || return 0
    account=$(service_account) || { error "无法确定 Xray 服务用户及主组，未继续操作。"; return 1; }
    while IFS= read -r entry; do
        IFS= read -r -d '' path < <(jq -j '., "\u0000"' <<< "$entry") || return 1
        if [[ "$path" != /* && -z "$workdir" ]]; then
            workdir=$(service_workdir "${account%:*}") || return 1
        fi
        # Check ordinary files or a creatable name as the service user/group.
        # Do not open or create logs, or try to emulate a custom unit sandbox.
        # shellcheck disable=SC2016 # The child shell expands its own arguments.
        if ! setpriv --reuid "${account%:*}" --regid "${account#*:}" --clear-groups --no-new-privs -- bash -c '
            path=$1
            [[ "$path" == /* ]] || path=${2%/}/$path
            if [[ -e "$path" || -L "$path" ]]; then
                [[ -w "$path" && ( -f "$path" || "$path" -ef /dev/null ) ]]
            else
                dir=${path%/*}; dir=${dir:-/}
                [[ "$path" != */ && -d "$dir" && -w "$dir" && -x "$dir" ]]
            fi
            ' bash "$path" "$workdir"; then
            error "Xray 日志目标不可写：$path。请修复日志目录或服务用户权限后重试；未继续操作。"
            return 1
        fi
    done <<< "$paths"
}

restore_running_state() {
    local unit=$INSTALL_ROLLBACK_DIR/xray.service
    if [[ -f $INSTALL_ROLLBACK_DIR/was-active || ( ! -e $unit && ! -L $unit ) ]]; then
        restart_xray
    else
        stop_xray_unit
    fi
}

update_xray() {
    local expected="$1" installed official_payload=''
    [ -f /etc/systemd/system/xray.service ] || { error "主服务文件缺失，请先恢复 /etc/systemd/system/xray.service。"; return 1; }
    validate_install_paths || return 1
    begin_install_snapshot update || { error "无法准备更新回滚快照。"; return 1; }
    # --without-geodata: 官方 install 默认已含 geodata 下载，与下方
    # install-geodata 重复；也不让官方脚本改动快照之外的日志文件。
    if ! run_official_installer install --version "v$expected" --without-geodata --without-logfiles --no-update-service; then
        error "Xray 更新失败，正在回滚。"
    elif ! installed=$(current_xray_version) || [ "$installed" != "$expected" ]; then
        error "未能确认已安装 Xray v$expected，正在回滚。"
    elif ! run_official_installer install-geodata; then
        error "GeoIP/GeoSite 更新失败，正在回滚。"
    elif ! test_xray_config "$XRAY_CONFIG" >/dev/null 2>&1; then
        error "新核心无法加载现有配置，正在回滚。"
    elif ! restore_enablement; then
        error "恢复 Xray 启用状态失败，正在回滚。"
    elif ! restore_running_state; then
        error "恢复 Xray 运行状态失败，正在回滚。"
    else
        clear_install_snapshot
        success "Xray 更新完成。"
        return 0
    fi
    restore_install_snapshot || return 1
    return 1
}
abort_install() {
    restore_install_snapshot || return 1
    return 1
}
uri_encode() { jq -nr --arg value "$1" '$value | @uri'; }
xray_main_pid() {
    local pid exe
    pid=$(systemctl show xray --property=MainPID) || return 1
    [[ "$pid" =~ ^MainPID=([1-9][0-9]*)$ ]] || return 1
    pid=${BASH_REMATCH[1]}
    exe=$(readlink "/proc/$pid/exe") || return 1
    # A removed executable still counts as a residual process, but cannot prove startup.
    [[ "$exe" = "$XRAY_BIN" ]] || return 1
    printf '%s\n' "$pid"
}

restart_xray() {
    info "正在重启 Xray 服务..."
    local pid='' observed attempt stable=false
    if systemctl restart xray; then
        for ((attempt=0; attempt<5; attempt++)); do
            if systemctl is-active --quiet xray && pid=$(xray_main_pid); then stable=true; break; fi
            sleep 1
        done
        if [ "$stable" = true ]; then
            for ((attempt=0; attempt<3; attempt++)); do
                sleep 1
                if ! systemctl is-active --quiet xray || ! observed=$(xray_main_pid) || [ "$pid" != "$observed" ]; then
                    stable=false; break
                fi
            done
        fi
        if [ "$stable" = true ]; then success "Xray 主进程持续运行。"; return 0; fi
    fi
    error "Xray 服务启动失败。"
    return 1
}

install_selected() {
    local port="$1" uuid="$2" mode="$3" sni="${4:-}" sid="${5:-}" pair dec enc keys private public
    local total=4 path official_payload=''
    local -a service_args=()
    [ "$mode" != reality ] || total=5
    validate_install_paths || return 1
    if [ -f /etc/systemd/system/xray.service ]; then
        service_args=(--no-update-service)
    else
        # 官方在主 unit 缺失时忽略 --no-update-service；拒绝覆盖残留服务定义。
        for path in "$XRAY_BIN" "$XRAY_CONFIG" \
            /etc/systemd/system/xray.service /etc/systemd/system/xray@.service \
            /etc/systemd/system/xray.service.d /etc/systemd/system/xray@.service.d \
            /lib/systemd/system/xray.service /usr/lib/systemd/system/xray.service; do
            if [ -e "$path" ] || [ -L "$path" ]; then
                error "检测到既有安装但主服务文件缺失，请先恢复 /etc/systemd/system/xray.service。"; return 1
            fi
        done
    fi
    begin_install_snapshot reinstall || { error "无法准备安装回滚快照。"; return 1; }
    print_step 1 "$total" "正在安装 / 更新 Xray 核心..."
    # --without-geodata: 官方 install 默认已含 geodata 下载，与下方
    # install-geodata 重复；也不让官方脚本改动快照之外的日志文件。
    run_official_installer install --without-geodata --without-logfiles "${service_args[@]}" || { error "Xray 核心安装失败。"; abort_install; return 1; }
    print_step 2 "$total" "正在更新 GeoIP 和 GeoSite 数据..."
    run_official_installer install-geodata || { error "Geo 数据更新失败。"; abort_install; return 1; }
    print_step 3 "$total" "正在生成 VLESS Encryption 密钥材料..."
    pair=$(generate_encryption_pair) || { abort_install; return 1; }; IFS='|' read -r dec enc <<< "$pair"
    if [ "$mode" = reality ]; then
        print_step 4 5 "正在生成 REALITY 密钥对..."
        keys=$(generate_reality_keys) || { abort_install; return 1; }; IFS='|' read -r private public <<< "$keys"
        print_step 5 5 "正在写入并校验 REALITY 配置..."
        write_config "$port" "$uuid" "$dec" "$enc" reality "$private" "$public" "$sni" "$sid" || { abort_install; return 1; }
    else
        print_step 4 "$total" "正在写入并校验配置..."
        write_config "$port" "$uuid" "$dec" "$enc" encryption || { abort_install; return 1; }
    fi
    if ! restore_enablement || ! restore_running_state; then
        abort_install || return 1
        return 1
    fi
    clear_install_snapshot
    success "安装完成：$([ "$mode" = reality ] && echo 'VLESS Encryption + REALITY' || echo 'VLESS Encryption')。"
    show_subscription || info "Xray 已安装，但暂时无法生成订阅链接。"
    return 0
}

interactive_install() {
    local choice port uuid sni="" sid="20220701" mode
    echo
    section_title "请选择安装模式（每次只能安装一种）"
    info "安装 / 重装覆盖 Xray 配置；请放行节点端口。"
    info "客户端须支持 VLESS Encryption、encryption 参数及 Vision（xtls-rprx-vision）。"
    info "Encryption 自身加密；需要 TLS 外观选 + REALITY。"
    menu_item "$C_GREEN" "1." "VLESS Encryption"
    menu_item "$C_YELLOW" "2." "VLESS Encryption + REALITY"
    print_divider
    read -r -p " 请输入选项 [1-2]: " choice || { error "读取菜单输入失败，请在交互式终端中运行。"; return 2; }
    case "$choice" in 1) mode=encryption;; 2) mode=reality;; *) error "无效选项。"; return 1;; esac
    read -r -p " -> 请输入端口 [1-65535] (默认: $(prompt_default 443)): " port || { error "读取端口失败。"; return 2; }; port=${port:-443}; valid_port "$port" || { error "端口无效。"; return 1; }
    if [ "$port" != "$(current_port)" ]; then check_port "$port" || return 1; fi
    read -r -p " -> 请输入UUID (留空将自动生成): " uuid || { error "读取 UUID 失败。"; return 2; }; uuid=${uuid:-$(cat /proc/sys/kernel/random/uuid)}; valid_uuid "$uuid" || { error "UUID 格式无效。"; return 1; }
    if [ "$mode" = reality ]; then
        info "SNI 目标须从服务器可达、支持 TLS 1.3（443）；无需自有域名或证书。"
        read -r -p " -> 请输入REALITY SNI域名 (默认: $(prompt_default www.sega.com)): " sni || { error "读取 SNI 失败。"; return 2; }; sni=${sni:-www.sega.com}; valid_sni "$sni" || { error "SNI 格式无效。"; return 1; }
        read -r -p " -> 请输入REALITY Short ID [2-16 位偶数长度十六进制] (默认: $(prompt_default 20220701)): " sid || { error "读取 Short ID 失败。"; return 2; }; sid=${sid:-20220701}; valid_short_id "$sid" || { error "Short ID 格式无效。"; return 1; }
    fi
    print_divider
    info "开始安装：$([ "$mode" = reality ] && echo 'VLESS Encryption + REALITY' || echo 'VLESS Encryption')；认证 ${AUTH_MODE} / 外观 ${TRAFFIC_MODE}（选项见 --help）。"
    install_selected "$port" "$uuid" "$mode" "$sni" "$sid"
}

modify_config() {
    local cfg current_mode target_mode choice port old_port uuid sni="" sid="20220701" dec enc private="" public="" pair keys input
    local step=0 total=1 was_active=false config_unchanged=false fields
    if [ -n "$INSTALL_ROLLBACK_DIR" ] && [ -d "$INSTALL_ROLLBACK_DIR" ]; then
        error "存在未完成恢复，请先处理快照：$INSTALL_ROLLBACK_DIR"; return 1
    fi
    if [ ! -f "$XRAY_CONFIG" ] || [ ! -f "$ENCRYPTION_INFO" ]; then
        error "未检测到可修改的 Xray 配置。"
        return 1
    fi

    cfg=$(link_config) || { error "首个入站不是可修改的 VLESS Encryption（RAW/TCP + Vision）配置。"; return 1; }
    fields=$(jq -r '[.security, .port, .uuid, .decryption] | @tsv' <<< "$cfg") || return 1
    IFS=$'\t' read -r current_mode old_port uuid dec <<< "$fields"
    [ "$current_mode" = reality ] || current_mode=encryption
    port=$old_port

    echo
    section_title "当前模式：$([ "$current_mode" = reality ] && echo 'VLESS Encryption + REALITY' || echo 'VLESS Encryption')"
    info "仅修改首个入站相关字段；SNI 同步目标为该域名:443，其余保留。"
    info "Encryption 自身加密；+ REALITY 增加 TLS 外观。"
    info "保留模式保留密钥；切换按 ${AUTH_MODE}/${TRAFFIC_MODE} 重新生成密钥，须重新导入节点。"
    cecho "$C_CYAN" " 请选择修改方式：" 1
    print_divider
    menu_item "$C_GREEN" "1." "保留当前模式，只修改参数"
    if [ "$current_mode" = reality ]; then
        menu_item "$C_YELLOW" "2." "切换为 VLESS Encryption"
    else
        menu_item "$C_YELLOW" "2." "切换为 VLESS Encryption + REALITY"
    fi
    menu_item "$C_MAGENTA" "0." "返回主菜单"
    print_divider
    read -r -p " 请输入选项 [0-2]: " choice || { error "读取菜单输入失败，请在交互式终端中运行。"; return 2; }
    case "$choice" in
        0) return ;;
        1) target_mode=$current_mode ;;
        2)
            if [ "$current_mode" = reality ]; then target_mode=encryption; else target_mode=reality; fi
            ;;
        *) error "无效选项。"; return 1 ;;
    esac

    read -r -p " -> 新端口 (当前: $(prompt_default "$port"), 回车保留): " input || { error "读取端口失败。"; return 2; }; port=${input:-$port}; valid_port "$port" || { error "端口无效。"; return 1; }
    read -r -p " -> 新UUID (当前: $(prompt_default "$uuid"), 回车保留): " input || { error "读取 UUID 失败。"; return 2; }; uuid=${input:-$uuid}; valid_uuid "$uuid" || { error "UUID 格式无效。"; return 1; }

    if [ "$target_mode" != "$current_mode" ]; then
        total=2
        [ "$target_mode" != reality ] || total=3
    fi
    if [ "$target_mode" = reality ]; then
        if [ "$current_mode" = reality ]; then
            private=$(jq -r '.reality.privateKey // empty' <<< "$cfg") || return 1
            sni=$(jq -r '.reality.serverNames[0] // empty' <<< "$cfg") || return 1
            sid=$(jq -r '.reality.shortIds[0] // empty' <<< "$cfg") || return 1
            validate_reality_key "$private" || { error "现有 REALITY 私钥无效，未修改配置。"; return 1; }
            xray_executable || { error "Xray 核心缺失、路径异常或不可执行。"; return 1; }
            public=$(derive_public_key x25519 "$private") || { error "无法推导 REALITY 公钥。"; return 1; }
            validate_reality_key "$public" || { error "无法推导 REALITY 公钥。"; return 1; }
            reality_verify_key "$cfg" >/dev/null || return 1
        else
            sni="www.sega.com"
        fi
        info "SNI 目标须从服务器可达、支持 TLS 1.3（443）；无需自有域名或证书。"
        read -r -p " -> REALITY SNI (当前/默认: $(prompt_default "$sni"), 回车保留): " input || { error "读取 SNI 失败。"; return 2; }; sni=${input:-$sni}; valid_sni "$sni" || { error "SNI 格式无效。"; return 1; }
        read -r -p " -> REALITY Short ID [2-16 位偶数长度十六进制] (当前/默认: $(prompt_default "$sid"), 回车保留): " input || { error "读取 Short ID 失败。"; return 2; }; sid=${input:-$sid}; valid_short_id "$sid" || { error "Short ID 格式无效。"; return 1; }
        # 仅切换到 REALITY 时生成新密钥；保留模式从现有私钥推导。
        if [ "$current_mode" != reality ]; then
            step=$((step + 1)); print_step "$step" "$total" "正在生成 REALITY 密钥对..."
            keys=$(generate_reality_keys) || return 1
            IFS='|' read -r private public <<< "$keys"
        fi
    fi

    if [ "$target_mode" = "$current_mode" ]; then
        enc=$(<"$ENCRYPTION_INFO") || return 1
    else
        step=$((step + 1)); print_step "$step" "$total" "正在生成 $([ "$target_mode" = reality ] && echo 'REALITY 模式' || echo 'Encryption 模式') 密钥材料..."
        pair=$(generate_encryption_pair) || return 1
        IFS='|' read -r dec enc <<< "$pair"
    fi
    was_active=$(xray_active_state) || return 1
    if [[ $was_active != true || $port != "$old_port" ]]; then check_port "$port" || return 1; fi
    step=$((step + 1)); print_step "$step" "$total" "正在写入并校验新配置..."
    if ! write_config "$port" "$uuid" "$dec" "$enc" "$target_mode" "$private" "$public" "$sni" "$sid" true "$was_active"; then
        error "配置写入失败。"
        return 1
    fi
    if [[ $config_unchanged == true ]]; then info "配置未变化，无需重启。"; return 0; fi
    if [ "$was_active" = true ] && ! restart_xray; then
        error "正在回滚配置。"
        RECOVERY_PENDING=true
        stop_xray_unit || { error "停止 Xray 失败，快照保留在 $ROLLBACK_DIR"; return 1; }
        stop_xray_processes || { error "残留进程未退出，快照保留在 $ROLLBACK_DIR"; return 1; }
        rollback_config true || return 1
        if ! restart_xray; then
            error "回滚后 Xray 仍未运行，请检查服务；快照保留在 $ROLLBACK_DIR"
            return 1
        fi
        clear_rollback
        return 1
    fi
    clear_rollback
    [ "$was_active" = true ] || info "服务原处于停止状态，配置将在下次启动时生效。"
    success "配置已更新为 $([ "$target_mode" = reality ] && echo 'VLESS Encryption + REALITY' || echo 'VLESS Encryption')。"
    show_subscription || info "配置已更新，但暂时无法生成订阅链接。"
}

print_header() {
    clear 2>/dev/null || true
    cecho "$C_CYAN" " Xray VLESS Encryption 管理脚本" 1
    cecho "$C_YELLOW" " Version: ${SCRIPT_VERSION}" 1
    print_divider
    xray_status_line
    print_divider
}

main_menu() {
    local choice current_version latest_version
    while true; do
        print_header
        menu_item "$C_GREEN" "1." "安装 / 重装"
        menu_item "$C_CYAN" "2." "更新 Xray"
        menu_item "$C_CYAN" "3." "重启 Xray"
        menu_item "$C_RED" "4." "卸载 Xray"
        print_divider
        menu_item "$C_MAGENTA" "5." "查看 Xray 日志"
        menu_item "$C_YELLOW" "6." "修改当前配置"
        menu_item "$C_GREEN" "7." "查看订阅信息"
        print_divider
        menu_item "$C_YELLOW" "0." "退出"
        print_divider
        read -r -p " 请输入选项 [0-7]: " choice || { error "读取菜单输入失败，请在交互式终端中运行。"; return 2; }
        if [ "${RECOVERY_PENDING:-false}" = true ] && [[ "$choice" = [1-4] || "$choice" = [67] ]]; then
            error "恢复未完成，请先处理快照：${INSTALL_ROLLBACK_DIR:-$ROLLBACK_DIR}"
            continue
        fi
        case "$choice" in
            1) interactive_install || true ;;
            2)
                if ! current_version=$(current_xray_version) || [[ -z $current_version ]]; then
                    error "无法读取当前 Xray 版本，已取消更新。"
                elif ! latest_version=$(latest_xray_version) || [[ -z $latest_version ]]; then
                    error "无法获取 Xray 最新版本，已取消更新。"
                elif [ "$current_version" = "$latest_version" ]; then
                    success "Xray 已是最新版本（$current_version），无需更新。"
                elif ! LC_ALL=C sort -CV <<< "${current_version/-/\~}"$'\n'"${latest_version/-/\~}"; then
                    info "未能确认 v$latest_version 高于已安装的 v$current_version，保留现有版本。"
                else
                    info "当前版本：$current_version，最新版本：$latest_version"
                    info "正在更新 Xray..."
                    update_xray "$latest_version" || true
                fi
                ;;
            3) ( restart_xray ) || true ;;
            4) ( uninstall_xray ) || true ;;
            5) journalctl -u xray -f --no-pager || true ;;
            6) modify_config || true ;;
            7) ( show_subscription ) || true ;;
            0) success "感谢使用。"; return ;;
            *) error "无效选项。" ;;
        esac
        read -r -n 1 -s -p "  按任意键返回菜单..." || true; echo
    done
}

show_help() {
    cat <<EOF
Xray VLESS Unified Installer ${SCRIPT_VERSION}

用法：
  $0                              # 交互式：选择安装其中一种模式
  $0 install [选项]               # 无交互安装

无交互模式选择（两者只能安装一个）：
  不带 --sni：VLESS Encryption
  带 --sni： VLESS Encryption + REALITY

选项：
  --port <端口>       监听端口（默认：443）
  --uuid <UUID>       UUID（默认：自动生成）
  --auth <认证模式>   mlkem768（ML-KEM-768，后量子认证）或 x25519（非后量子认证）
                      默认：mlkem768
  --mode <流量外观>   native 原始格式；xorpub 混淆公钥部分；random 全随机外观
                      默认：native；无特殊需求保持默认，客户端须与服务端一致
  --sni <域名>        启用 REALITY + Vision；该模式必填
  --short-id <ID>     REALITY Short ID：2-16 位偶数长度十六进制（默认：20220701）
  -h, --help         显示帮助

两种模式均使用 Vision（xtls-rprx-vision）；客户端须支持 VLESS Encryption 及 encryption 参数。
Encryption 自身加密（security=none 不代表明文）；+ REALITY 增加 TLS 外观。
SNI 是服务器可达、支持 TLS 1.3 的目标域名（443），无需自有域名或证书。
认证一般选默认 mlkem768；x25519 认证密钥更短，但不具备后量子认证能力。
两种认证均使用 mlkem768x25519plus 后量子密钥交换；不要混用两组密钥。
安装 / 重装覆盖整个 Xray 配置；请自行放行节点端口。

示例：
  $0 install --port 12345
  $0 install --port 12345 --auth mlkem768 --mode native
  $0 install --port 12345 --sni www.sega.com
EOF
}

main() {
    if [ "${1:-}" = --help ] || [ "${1:-}" = -h ]; then
        if [ "$#" -ne 1 ]; then error "选项 $1 不接受多余参数"; return 2; fi
        show_help
        return 0
    fi
    if [ "$#" -gt 0 ] && [ "$1" != install ]; then error "未知参数: $1"; return 2; fi
    if [ "$#" -eq 0 ]; then
        if [ ! -t 0 ]; then error "交互模式需要 TTY；请使用 install 子命令及非交互参数。"; return 2; fi
        require_root_and_dependencies || return 1
        main_menu
        return
    fi
    shift
    local port=443 uuid="" sni="" sid=20220701
    while [ "$#" -gt 0 ]; do
        case "$1" in
            -h|--help)
                if [ "$#" -ne 1 ]; then
                    error "选项 $1 不接受多余参数"
                    show_help
                    exit 2
                fi
                show_help
                exit 0
                ;;
            --port|--uuid|--auth|--mode|--sni|--short-id)
                if [ "$#" -lt 2 ] || [ -z "$2" ] || [[ "$2" = -* ]]; then
                    error "参数 $1 缺少有效值。"
                    exit 2
                fi
                case "$1" in --port) port=$2;; --uuid) uuid=$2;; --auth) AUTH_MODE=$2;; --mode) TRAFFIC_MODE=$2;; --sni) sni=$2;; --short-id) sid=$2; REALITY_SHORT_ID_SET=true;; esac; shift 2 ;;
            *) error "未知参数: $1"; show_help; exit 2 ;;
        esac
    done
    valid_port "$port" || { error "端口无效。"; exit 2; }; valid_auth "$AUTH_MODE" || { error "认证模式无效。"; exit 2; }; valid_appearance "$TRAFFIC_MODE" || { error "外观模式无效。"; exit 2; }
    uuid=${uuid:-$(cat /proc/sys/kernel/random/uuid)}
    valid_uuid "$uuid" || { error "UUID 格式无效。"; exit 2; }
    if [ -n "$sni" ]; then INSTALL_MODE=reality; valid_sni "$sni" || { error "SNI 域名格式无效。"; exit 2; }; valid_short_id "$sid" || { error "Short ID 格式无效。"; exit 2; }
    else INSTALL_MODE=encryption; [ "$REALITY_SHORT_ID_SET" = false ] || { error "--short-id 只能与 --sni（REALITY 模式）一起使用。"; exit 2; }; fi
    require_root_and_dependencies || return 1
    # 端口占用预检查（同端口重装豁免）
    if [ "$port" != "$(current_port)" ]; then check_port "$port" || return 1; fi
    info "安装模式：$([ "$INSTALL_MODE" = reality ] && echo 'VLESS Encryption + REALITY' || echo 'VLESS Encryption')"
    install_selected "$port" "$uuid" "$INSTALL_MODE" "$sni" "$sid"
}

# 兼容 bash <(curl ...)、直接执行与 curl ... | bash 管道方式；
# ${BASH_SOURCE[0]:-} 兼容 set -u 下管道模式的空数组
if [ "${BASH_SOURCE[0]:-}" = "$0" ] || [ -z "${BASH_SOURCE[0]:-}" ]; then
    main "$@"
fi

"""Extracted-function regression; no installer entrypoint or host services."""
import pathlib,re,subprocess,tempfile,unittest,os
SRC_PATH=pathlib.Path(os.environ.get('INSTALLER_SOURCE',pathlib.Path(__file__).resolve().parents[1]/'install.sh'))
SRC=SRC_PATH.read_text()

def relocate(text, root):
 """Relocate whole path tokens, not similarly named adjacent paths."""
 paths={'/etc/systemd/system':'system','/lib/systemd/system':'vendor-system',
        '/usr/lib/systemd/system':'usr-vendor-system','/usr/local/bin/xray':'core',
        '/usr/local/share/xray':'geo','/usr/local/etc/xray':'etc',
        '/var/log/xray':'logs','/root/xray_encryption_info.txt':'encryption.info',
        '/root/xray_reality_info.txt':'reality.info','/root/xray_vless_link.txt':'link',
        '/tmp/xray-':'snapshot-','/proc/':'proc/'}
 for source,target in paths.items():
  suffix='' if source.endswith(('/', '-')) else r'(?=$|[/\s\"\'`;})])'
  text=re.sub(r'(?<![\w/.-])'+re.escape(source)+suffix,lambda m:str(root)+'/'+target,text)
 return text
def extract(n):
 m=re.search(r'^'+n+r'\(\) \{[^\n]*\n.*?^\}',SRC,re.M|re.S)
 one=re.search(r'^'+n+r'\(\) \{.*\}\s*$',SRC,re.M)
 if one: return one[0]
 assert m,n
 return m[0]
class Tests(unittest.TestCase):
 def run_case(self,names,body):
  with tempfile.TemporaryDirectory(prefix='encryption-test-') as d:
   setup='''set -euo pipefail
RUN="$PWD"; XRAY_BIN="$RUN/core"; XRAY_CONFIG="$RUN/config.json"; ENCRYPTION_INFO="$RUN/encryption.info"; REALITY_INFO="$RUN/reality.info"; SUBSCRIPTION_INFO="$RUN/link"; ROLLBACK_DIR=""; INSTALL_ROLLBACK_DIR=""
AUTH_MODE=mlkem768; TRAFFIC_MODE=native
C_CYAN='' C_GREEN='' C_YELLOW='' C_RED='' C_MAGENTA=''
error() { printf 'ERROR %s\\n' "$*" >&2; }; warning() { :; }; info() { :; }; success() { :; }; print_step() { :; }; cecho() { :; }; print_divider() { :; }
systemctl() { [[ "$*" = 'show -p ActiveState xray' ]] && printf 'ActiveState=inactive\\n'; }; kill() { exit 99; }; pkill() { exit 99; }; pgrep() { return 99; }; pidof() { return 99; }
apt-get() { exit 99; }; apt() { exit 99; }; dnf() { exit 99; }; yum() { exit 99; }; curl() { exit 99; }; wget() { exit 99; }; sleep() { :; }
ss() { return 99; }; netstat() { return 99; }; ip() { exit 99; }; iptables() { exit 99; }; ip6tables() { exit 99; }; nft() { exit 99; }; ufw() { exit 99; }; firewall-cmd() { exit 99; }
timedatectl() { exit 99; }; chronyc() { exit 99; }; ntpdate() { exit 99; }; journalctl() { exit 99; }; clear() { :; }
mkdir -p "$RUN/proc/sys/kernel/random"
printf '00000000-0000-4000-8000-000000000000\\n' > "$RUN/proc/sys/kernel/random/uuid"
'''
   if 'update_xray' in names or 'install_selected' in names:
    names=list(dict.fromkeys(names+['restore_running_state','xray_active_state']))
   if 'restore_install_snapshot' in names:
    names=list(dict.fromkeys(names+['xray_pids','stop_xray_processes','clear_rollback']))
    setup+='\npgrep() { return 1; }\n'
   if 'on_exit' in names:
    names=list(dict.fromkeys(names+['clear_rollback']))
   if any(n in names for n in ('write_config','on_exit')) and 'cleanup_staged_files()' in SRC:
    names=list(dict.fromkeys(names+['cleanup_staged_files']))
   if any(n in names for n in ('begin_install_snapshot','restore_install_snapshot','update_xray','install_selected')) and 'restore_enablement()' in SRC:
    names=list(dict.fromkeys(names+['xray_enabled_state','restore_enablement']))
   if 'modify_config' in names:
    names=list(dict.fromkeys(names+['check_port','port_in_use']))
    if 'ss()' not in body: setup+='\nss() { :; }\n'
   if 'public_ip' in names and 'cache_public_ip()' in SRC:
    names=list(dict.fromkeys(names+['cache_public_ip']))
   if any(n in names for n in ('update_xray','install_selected')) and 'validate_install_paths()' in SRC:
    names=list(dict.fromkeys(names+['validate_install_paths']))
   if any(n in names for n in ('rollback_config', 'restore_install_snapshot')) and 'restore_file()' in SRC:
    names=list(dict.fromkeys(names+['restore_file']))
   if any(n in names for n in ('show_subscription','xray_status_line','modify_config')) and 'link_config()' in SRC:
    names=list(dict.fromkeys(names+['link_config']))
   if any(n in names for n in ('update_xray','install_selected')) and 'validate_retained_file_logs()' in SRC:
    names=list(dict.fromkeys(names+['validate_retained_file_logs','service_account']))
    if 'repair_log_paths()' in SRC:
     names.append('repair_log_paths')
   if 'update_xray' in names:
    names=list(dict.fromkeys(names+['current_xray_version']))
   if 'valid_ipv6' in names:
    names=list(dict.fromkeys(names+['valid_ipv4']))
   if any(n in names for n in ('write_config','modify_config','begin_install_snapshot','restore_install_snapshot','uninstall_xray')) and 'xray_active_state()' in SRC:
    names=list(dict.fromkeys(names+['xray_active_state']))
   names=list(dict.fromkeys(names+['xray_executable','test_xray_config','service_workdir']))
   if any(n in names for n in ('show_subscription','write_config','modify_config','validate_encryption_pair')):
    names=list(dict.fromkeys(names+['validate_encryption_pair','validate_encryption_token','valid_appearance','derive_public_key','match_mlkem_key','reality_verify_key']))
   if any(n in names for n in ('restore_running_state','uninstall_xray','restore_install_snapshot','on_exit','modify_config')):
    names=list(dict.fromkeys(names+['stop_xray_unit']))
   parts=[]
   for n in names:
    text=extract(n)
    if n != 'normalize_official_writes': text=relocate(text,d)
    parts.append(text)
   text='\n'.join(parts)
   # Older cases predate UnitFileState. Their explicit systemctl mocks model
   # disabled units; new scope/query-failure cases provide their own property.
   if 'UnitFileState' not in body:
    body=body.replace('systemctl() {','systemctl() { if [[ "$*" = "show -p UnitFileState xray" ]]; then printf "UnitFileState=disabled\\n"; return 0; fi;')
   if 'WorkingDirectory' not in body:
    text+='\nservice_workdir() { printf "%s" "$RUN"; }\n'
   if 'service_account' not in names or ('update_xray' in names and 'show -p User' not in body):
    text+='\nservice_account() { printf "%s:%s" "$(id -u)" "$(id -g)"; }\n'
   f=pathlib.Path(d)/'fixture.sh';f.write_text(setup+text+'\n'+body)
   o=subprocess.run(['bash',str(f)],cwd=d,text=True,capture_output=True,env={**os.environ,'TMPDIR':d},timeout=120 if 'run_official_installer' in names else 15)
   self.assertEqual(o.returncode,0,o.stdout+o.stderr);return o
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY for native log checks')
 def test_native_check_uses_service_log_context(self):
  self.run_case(['test_xray_config'],r'''
# The core opens logs during -test. Keep the user's private TMPDIR ancestors private.
chmod 711 .; mkdir work extra
cp "$XRAY_TEST_BINARY" core-check; chmod 755 core-check; ln core-check work/core-check
user=$(id -un); group=$(id -gn)
if [[ $EUID == 0 ]]; then user=nobody; group=$(id -gn nobody); fi
command chown "$user:$group" work
printf '{"log":{"access":"access.log"}}' > work/config.json
chmod 644 work/config.json
printf 'invalid' > extra/broken.json
export XRAY_LOCATION_CONFDIR="$PWD/extra"
service_account() { printf '%s:%s' "$user" "$group"; }
systemctl() { [[ "$*" == *WorkingDirectory* ]] && echo WorkingDirectory=/proc/self/cwd/work; }
XRAY_BIN=/proc/self/cwd/core-check
test_xray_config /proc/self/cwd/config.json || exit 81
[[ ! -e access.log && $(stat -c %u:%g:%a work/access.log) == "$(id -u "$user"):$(id -g "$user"):600" ]]
printf 'invalid' > work/config.json
if test_xray_config /proc/self/cwd/config.json; then exit 82; fi
''')

 def test_mainpid_without_modern_value_flag(self):
  self.run_case(['xray_main_pid'],r'''
systemctl() { [[ "$*" != *--value* ]] || return 1; printf 'MainPID=12\n'; }
readlink() { printf '%s' "$XRAY_BIN"; }
[[ $(xray_main_pid) = 12 ]]
for reply in MainPID=0 MainPID=bad $'MainPID=12\nMainPID=13'; do
 systemctl() { printf '%s\n' "$reply"; }
 if xray_main_pid; then exit 81; fi
done
''')
 def test_service_account_uses_effective_properties(self):
  self.run_case(['service_account'],r'''
systemctl() {
 [[ "$*" != *--value* ]] || return 1
 case "$*" in *User*) printf 'User=root\n';; *Group*) printf 'Group=root\n';; *) return 1;; esac
}
[[ $(service_account) = root:root ]]
systemctl() { return 1; }
if service_account; then exit 81; fi
''')
 def test_unchanged_config_retains_subscription_and_skips_restart(self):
  self.run_case(['modify_config','valid_port','valid_uuid','write_config','clear_rollback'],r'''
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
validate_encryption_pair() { :; }; test_xray_config() { :; }
systemctl() { [[ "$*" = 'show -p ActiveState xray' ]] && printf 'ActiveState=active\n'; }
restart_xray() { touch restarted; }; show_subscription() { touch exported; return 1; }
write_config 443 00000000-0000-4000-8000-000000000000 old enc encryption || exit 91
clear_rollback; ln "$XRAY_CONFIG" prior; printf old-link > "$SUBSCRIPTION_INFO"
modify_config <<< $'1\n\n\n' || exit 92
[[ prior -ef "$XRAY_CONFIG" && ! -e restarted && ! -e exported && $(<"$SUBSCRIPTION_INFO") == old-link && -z $ROLLBACK_DIR ]]
''')
 def test_modify_preserves_stopped_service(self):
  self.run_case(['modify_config','valid_port','valid_uuid'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"clients":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
current_port() { printf 443; }
read() { case "${!#}" in choice) choice=1;; input) input='';; *) builtin read "$@";; esac; }
systemctl() { [[ "$1" != is-active ]] || return 1; if [[ "$1" = show ]]; then printf 'ActiveState=inactive\n'; fi; }
write_config() { touch written; }
restart_xray() { touch wrongly-started; }
clear_rollback() { :; }; show_subscription() { :; }
modify_config || exit 81
[[ -f written && ! -e wrongly-started ]]
''')
 def test_failed_modify_stop_preserves_snapshot(self):
  self.run_case(['modify_config','valid_port','valid_uuid'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"clients":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
current_port() { printf 443; }
read() { case "${!#}" in choice) choice=1;; input) input='';; *) builtin read "$@";; esac; }
systemctl() { if [[ "$1" = show ]]; then printf 'ActiveState=active\n'; else [[ "$1" != stop ]]; fi; }
write_config() { :; }
restart_xray() { return 1; }
rollback_config() { touch wrongly-restored; }
if modify_config; then exit 81; fi
[[ ! -e wrongly-restored ]]
''')
 def test_public_ip_rejects_linked_cache_directory(self):
  self.run_case(['public_ip','valid_ipv4','valid_ipv6'],r'''
mkdir outside; ln -s outside etc
printf 192.0.2.9 > outside/.public-ip
curl() { touch called; printf 192.0.2.1; }
if public_ip; then exit 81; fi
rm outside/.public-ip
if public_ip; then exit 82; fi
[[ ! -e called && ! -e outside/.public-ip ]]
''')
 def test_stopped_modify_rechecks_retained_port(self):
  self.run_case(['modify_config','valid_port','valid_uuid','check_port','port_in_use'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"users":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
ss() { [[ $* == *:443 ]] || return 2; touch queried; printf LISTEN; }
write_config() { touch written; }; clear_rollback() { :; }; show_subscription() { :; }
if modify_config <<< $'1\n\n00000000-0000-4000-8000-000000000001'; then exit 81; fi
[[ -e queried && ! -e written ]]
''')
 def test_validation_failure_keeps_credentials_private(self):
  self.run_case(['write_config'],r'''
validate_encryption_pair() { :; }
test_xray_config() { printf 'invalid privateKey: SENTINEL\n' >&2; touch probed; return 1; }
if write_config 443 uuid dec enc encryption >output 2>&1; then exit 81; fi
[[ -e probed && ! -e $XRAY_CONFIG ]]
grep -q 校验失败 output
if grep -q SENTINEL output; then exit 82; fi
''')
 def test_public_ip_rejects_bad_cache_and_response(self):
  self.run_case(['public_ip','valid_ipv4','valid_ipv6'],r'''
mkdir -p "$RUN/etc"
printf 'bad@host/path\n' > "$RUN/etc/.public-ip"
curl() { if [[ "$*" = -4* ]]; then printf '203.0.113.7'; else return 1; fi; }
[[ $(public_ip) = 203.0.113.7 ]]
curl() { [[ "$*" == -6* ]] || { touch wrong-family; return 1; }; printf '2001:db8::8'; }
[[ $(public_ip 6) == '[2001:db8::8]' && ! -e wrong-family ]]
printf '001.2.3.4\n' > "$RUN/etc/.public-ip"
curl() { if [[ "$*" = -4* ]]; then printf '999999999999999999999.1.1.1'; else printf '2001:db8::7'; fi; }
[[ $(public_ip) = '[2001:db8::7]' ]]
''')
 def test_keygen_partial_failure_is_rejected(self):
  self.run_case(['generate_reality_keys','validate_reality_key'],r'''
printf '#!/bin/sh\nprintf "PrivateKey: AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\\nPassword: AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\\n"\nexit 7\n' > "$XRAY_BIN"
chmod +x "$XRAY_BIN"
if generate_reality_keys; then exit 81; fi
''')
 def test_encryption_keygen_partial_failure_is_rejected(self):
  binary=os.environ.get('XRAY_TEST_BINARY')
  if not binary:self.skipTest('set XRAY_TEST_BINARY to a verified official core')
  self.run_case(['generate_encryption_pair','extract_vlessenc_value','validate_encryption_token','valid_appearance'],r'''
printf '#!/bin/sh\n"%s" vlessenc\nexit 7\n' "$XRAY_TEST_BINARY" > "$XRAY_BIN"
chmod +x "$XRAY_BIN"
if generate_encryption_pair; then exit 81; fi
''')
 def test_invalid_cli_never_installs_dependencies(self):
  for args in ('install --unknown', 'install --port', 'install --port 0', 'install --auth invalid', 'install --short-id aa'):
   with self.subTest(args=args):
    self.run_case(['main','valid_port','valid_auth','valid_appearance','valid_uuid','show_help'],r'''
    require_root_and_dependencies() { touch dependencies; }
    show_help() { :; }
    cat() { printf '00000000-0000-4000-8000-000000000000'; }
    ''' + f'if (main {args}); then exit 81; fi\n[[ ! -e dependencies ]]\n')
 def test_real_modify_switches_both_directions(self):
  binary=os.environ.get('XRAY_TEST_BINARY')
  if not binary:self.skipTest('set XRAY_TEST_BINARY to a verified official core')
  names=['modify_config','valid_port','valid_uuid','valid_sni','valid_short_id','valid_appearance','current_port','extract_vlessenc_value','validate_encryption_token','generate_encryption_pair','validate_reality_key','generate_reality_keys','write_config','clear_rollback','rollback_config']
  self.run_case(names,r'''
XRAY_BIN="$XRAY_TEST_BINARY"
service_account() { printf '%s:%s\n' "$(id -u)" "$(id -g)"; }
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
systemctl() { if [[ "$1" = show ]]; then printf 'ActiveState=active\n'; fi; }
read() { if [[ "$*" = *' -p '* ]]; then case "${!#}" in choice) choice=2;; input) input='';; esac; else builtin read "$@"; fi; }
restart_xray() { "$XRAY_BIN" run -test -config "$XRAY_CONFIG" >/dev/null 2>&1; }
show_subscription() { :; }
pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
write_config 18443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" encryption
clear_rollback
jq '.dns={servers:["1.1.1.1"]}' "$XRAY_CONFIG" > extra; mv extra "$XRAY_CONFIG"
for expected in reality none; do
 modify_config || exit 81
 jq -e --arg expected "$expected" '(.inbounds[0].streamSettings.security // "none")==$expected and .dns.servers==["1.1.1.1"]' "$XRAY_CONFIG" >/dev/null
 [[ -z "$ROLLBACK_DIR" ]]
done
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY to a verified official core')
 def test_modify_accepts_native_port_list(self):
  self.run_case(['write_config','modify_config','clear_rollback','valid_port','valid_uuid',
                 'generate_encryption_pair','extract_vlessenc_value'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
show_subscription() { :; }; check_port() { :; }
read() {
 if [[ "$*" != *' -p '* ]]; then builtin read "$@"; return; fi
 case "${!#}" in choice) choice=1;; input) [[ "$*" != *新端口* ]] && input='' || input=$PORT;; esac
}
pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
write_config 18443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" encryption
clear_rollback
jq '.inbounds += [{protocol:"dokodemo-door",port:" , 9000-9001, , 9100, ",settings:{address:"127.0.0.1",port:80}}]' "$XRAY_CONFIG" > fixture.json
mv fixture.json "$XRAY_CONFIG"
test_xray_config "$XRAY_CONFIG" >/dev/null || exit 80
cp "$XRAY_CONFIG" before
for PORT in 9001 9100; do
 if modify_config > /dev/null 2>diagnostic; then exit 81; fi
 grep -q '端口与保留的入站冲突' diagnostic
 cmp before "$XRAY_CONFIG"
done
PORT=18444
modify_config > /dev/null || { echo 'native port list blocked nonconflicting edit'; exit 82; }
jq -e --slurpfile before before '.inbounds[0].port == 18444 and .inbounds[1] == $before[0].inbounds[1]' "$XRAY_CONFIG" >/dev/null
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY to a verified official core')
 def test_modify_accepts_native_transport_and_security_aliases(self):
  names=['write_config','modify_config','show_subscription','clear_rollback',
         'valid_port','valid_uuid','valid_sni','valid_short_id','validate_reality_key','uri_encode',
         'generate_encryption_pair','generate_reality_keys','extract_vlessenc_value']
  self.run_case(names,r'''
XRAY_BIN="$XRAY_TEST_BINARY"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
public_ip() { printf 192.0.2.1; }
read() {
 if [[ "$*" != *' -p '* ]]; then builtin read "$@"; return; fi
 case "${!#}" in choice) choice=$CHOICE;; input) input='';; esac
}
pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
keys=$(generate_reality_keys); IFS='|' read -r private public <<< "$keys"
write_config 18443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" reality "$private" "$public" www.example.com aa
clear_rollback
jq '.inbounds[0].protocol="VLeSs" | .inbounds[0].streamSettings |= (.method="TCP" | .network="grpc" | .security="ReALiTY")' "$XRAY_CONFIG" > fixture.json
mv fixture.json "$XRAY_CONFIG"
test_xray_config "$XRAY_CONFIG" >/dev/null || exit 83
show_subscription >/dev/null || { echo 'native aliases blocked export'; exit 84; }
cp "$SUBSCRIPTION_INFO" before
CHOICE=1
modify_config >/dev/null || exit 85
cmp before "$SUBSCRIPTION_INFO"
jq -e '.inbounds[0].protocol == "VLeSs" and (.inbounds[0].streamSettings | .method == "raw" and .security == "reality")' "$XRAY_CONFIG" >/dev/null
# Mixed-case REALITY must also be removed on a direct switch to Encryption.
jq '.inbounds[0].streamSettings.security="ReALiTY"' "$XRAY_CONFIG" > fixture.json
mv fixture.json "$XRAY_CONFIG"
CHOICE=2
modify_config >/dev/null || exit 86
jq -e '.inbounds[0].streamSettings | .security == "none" and (has("realitySettings") | not)' "$XRAY_CONFIG" >/dev/null
''')
 def test_public_ip_cache_and_write_failures(self):
  self.run_case(['public_ip','valid_ipv4','valid_ipv6'],r'''
curl() { printf '203.0.113.9'; }
[[ $(public_ip) = 203.0.113.9 ]]
mkdir -p "$RUN/etc"
printf '[2001:db8::9]\n' > "$RUN/etc/.public-ip"
curl() { return 99; }
[[ $(public_ip) = '[2001:db8::9]' ]]
touch -d '2 days ago' "$RUN/etc/.public-ip"
curl() { [[ "$*" = -4* ]] && printf '203.0.113.9' || return 1; }
[[ $(public_ip) = 203.0.113.9 ]]
rm "$RUN/etc/.public-ip"; mkdir "$RUN/etc/.public-ip"
[[ $(public_ip) = 203.0.113.9 ]]
curl() { return 1; }
if public_ip; then exit 81; fi
''')
 def test_official_geodata_write_failure_is_fatal(self):
  if not os.environ.get('PINNED_INSTALLER'):self.skipTest('set PINNED_INSTALLER to verified fixed upstream source')
  self.run_case(['run_official_installer','normalize_official_writes'],r'''
XRAY_INSTALL_URL=fixture XRAY_INSTALL_SHA256=fixture
curl() { cat "$PINNED_INSTALLER"; }
sha256sum() { return 0; }
bash() {
 local file="$1"
 awk '/^install_geodata\(\)/ {inside=1} inside {print} inside && /^}/ {exit}' "$file" > "$RUN/geodata.sh"
 cat >> "$RUN/geodata.sh" <<'SHELL'
TMP_DIRECTORY="$RUN/download"; DAT_PATH="$RUN/data"; XRAY_IS_INSTALLED_BEFORE_RUNNING_SCRIPT=1; PROXY=''
mkdir -p "$DAT_PATH"
curl() { local output; while [[ $# -gt 0 ]]; do if [[ "$1" = -o ]]; then output="$2"; shift 2; else shift; fi; done; printf fixture > "$output"; }
sha256sum() { return 0; }
install() { return 1; }
install_geodata
SHELL
 command bash "$RUN/geodata.sh"
}
if run_official_installer install-geodata; then exit 81; fi
''')
 def test_official_core_write_guards(self):
  if not os.environ.get('PINNED_INSTALLER'):self.skipTest('set PINNED_INSTALLER to verified fixed upstream source')
  self.run_case(['normalize_official_writes'],r'''
cp "$PINNED_INSTALLER" official
normalize_official_writes official || exit 81
awk '/^install_file\(\)/ {inside=1} inside {print} inside && /^}/ {exit}' official > "$RUN/core-write.sh"
cat >> "$RUN/core-write.sh" <<'SHELL'
TMP_DIRECTORY="$RUN"; DAT_PATH="$RUN"
install() { [[ "$FAULT" = none ]]; }
install_file xray
printf completed
SHELL
if FAULT=write-failure command bash "$RUN/core-write.sh"; then exit 81; fi
[[ $(FAULT=none command bash "$RUN/core-write.sh") = completed ]]
if normalize_official_writes official; then exit 81; fi
''')
 def test_preserved_config_rejects_multiple_json_documents(self):
  self.run_case(['write_config'],r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '%s\n' '{"inbounds":[{"port":443,"settings":{"users":[{"id":"old"}]}}]}' '{}' > "$XRAY_CONFIG"
cp "$XRAY_CONFIG" original
if write_config 443 uuid dec enc encryption '' '' '' '' true; then exit 81; fi
cmp original "$XRAY_CONFIG"
[[ -z "$ROLLBACK_DIR" ]]
''')
 def test_preserved_inbound_port_conflict_rejected(self):
  self.run_case(['write_config'],r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '%s' '{"inbounds":[{"port":443,"settings":{"users":[{"id":"old"}]}},{"port":"8000-9000","protocol":"socks"}]}' > "$XRAY_CONFIG"
cp "$XRAY_CONFIG" original
if write_config 8388 uuid dec enc encryption '' '' '' '' true; then exit 81; fi
cmp original "$XRAY_CONFIG"
[[ -z "$ROLLBACK_DIR" ]]
''')
 def test_current_schema_and_legacy_migration(self):
  self.run_case(['write_config'],r'''
validate_encryption_pair() { :; }; validate_reality_key() { :; }; valid_sni() { :; }; valid_short_id() { :; }
service_account() { printf '%s:%s\n' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '%s' '{"inbounds":[{"settings":{"clients":[{"id":"old"},{"id":"extra"}]},"streamSettings":{"network":"tcp","tcpSettings":{"header":{"type":"none"}},"security":"reality","realitySettings":{"dest":"old.example:443","serverNames":["old.example"],"shortIds":["aa","bb"]}}}],"dns":{"servers":["1.1.1.1"]}}' > "$XRAY_CONFIG"
jq '.outbounds=[{protocol:"FrEeDoM",settings:{domainStrategy:"UseIPv4v6",targetStrategy:"",redirect:"127.0.0.1:80"}}]' "$XRAY_CONFIG" > extra; mv extra "$XRAY_CONFIG"
write_config 443 uuid dec enc reality private public new.example 20220701 true
jq -e '.outbounds[0] | .protocol=="FrEeDoM" and .streamSettings.sockopt.domainStrategy=="UseIPv4v6" and .settings.redirect=="127.0.0.1:80" and (.settings|has("domainStrategy")|not) and (.settings|has("targetStrategy")|not)' "$XRAY_CONFIG" >/dev/null
jq -e '.inbounds[0] | (.settings.users[0].id=="uuid" and .settings.users[1].id=="extra" and (.settings|has("clients")|not) and .streamSettings.method=="raw" and (.streamSettings|has("network")|not) and .streamSettings.rawSettings.header.type=="none" and .streamSettings.realitySettings.target=="new.example:443" and (.streamSettings.realitySettings|has("dest")|not))' "$XRAY_CONFIG" >/dev/null
jq -e '.dns.servers==["1.1.1.1"]' "$XRAY_CONFIG" >/dev/null
''')
 def test_subscription_reads_current_and_legacy_users(self):
  binary=os.environ.get('XRAY_TEST_BINARY')
  if not binary:self.skipTest('set XRAY_TEST_BINARY to a verified official core')
  self.run_case(['show_subscription','valid_port','valid_uuid','validate_encryption_token','valid_appearance','uri_encode','generate_encryption_pair','extract_vlessenc_value'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
pair=$(generate_encryption_pair); enc=${pair#*|}
printf '%s\n' "$enc" > "$ENCRYPTION_INFO"
public_ip() { printf '[2001:db8::7]'; }
for field in users clients; do
 jq -R --arg field "$field" '{inbounds:[{protocol:"vless",port:443,settings:{($field):[{id:"00000000-0000-4000-8000-000000000000",flow:"xtls-rprx-vision"}],decryption:.}}]}' <<< "${pair%%|*}" > "$XRAY_CONFIG"
 show_subscription || exit 81
 [[ $(cat "$SUBSCRIPTION_INFO") = 'vless://00000000-0000-4000-8000-000000000000@[2001:db8::7]:443?'* ]]
 [[ $(cat "$SUBSCRIPTION_INFO") = *'type=tcp'* ]]
done
''')
 def test_subscription_preserves_link_on_label_failure(self):
  self.run_case(['show_subscription','valid_port','valid_uuid','uri_encode'],r'''
printf enc > "$ENCRYPTION_INFO"
validate_encryption_pair() { :; }; public_ip() { printf 192.0.2.1; }
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"flow":"xtls-rprx-vision","decryption":"old","users":[{"id":"00000000-0000-4000-8000-000000000000"}]}}]}' > "$XRAY_CONFIG"
hostname() { printf 'test node'; }
show_subscription >/dev/null || exit 81
grep -Fq '#test%20node%20VLESS-E' "$SUBSCRIPTION_INFO" || exit 82
cp "$SUBSCRIPTION_INFO" before
uri_encode() { printf partial; return 1; }
if show_subscription >/dev/null; then exit 83; fi
cmp before "$SUBSCRIPTION_INFO"
''')

 def test_subscription_uses_effective_flow(self):
  self.run_case(['show_subscription','valid_port','valid_uuid','uri_encode'],r'''
printf enc > "$ENCRYPTION_INFO"
validate_encryption_pair() { :; }; public_ip() { printf 192.0.2.1; }
for field in clients users; do
 for flow in absent empty explicit override; do
  jq -n --arg field "$field" --arg flow "$flow" '
   {inbounds:[{protocol:"vless",port:443,settings:{flow:"xtls-rprx-vision",decryption:"old",
      ($field):[{id:"00000000-0000-4000-8000-000000000000"} +
       (if $flow=="absent" then {} elif $flow=="empty" then {flow:""}
        elif $flow=="explicit" then {flow:"xtls-rprx-vision"} else {flow:"other"} end)]}}]}' > "$XRAY_CONFIG"
  if [[ "$flow" == override ]]; then
   if show_subscription; then exit 82; fi
   cmp exported "$SUBSCRIPTION_INFO" || exit 83
  else
   show_subscription || exit 81
   grep -q 'flow=xtls-rprx-vision' "$SUBSCRIPTION_INFO"
   cp "$SUBSCRIPTION_INFO" exported
  fi
 done
done
''')
 def test_existing_mldsa_seed_is_exported(self):
  binary=os.environ.get('XRAY_TEST_BINARY')
  if not binary:self.skipTest('set XRAY_TEST_BINARY to a verified official core')
  names=['show_subscription','valid_port','valid_uuid','valid_sni','valid_short_id','validate_reality_key','validate_encryption_token','valid_appearance','uri_encode','generate_encryption_pair','extract_vlessenc_value']
  self.run_case(names,r'''
XRAY_BIN="$XRAY_TEST_BINARY"
pair=$(generate_encryption_pair); enc=${pair#*|}; printf '%s\n' "$enc" > "$ENCRYPTION_INFO"
keys=$("$XRAY_BIN" mldsa65); seed=$(awk '/^Seed:/ {print $2}' <<< "$keys"); verify=$(awk '/^Verify:/ {print $2}' <<< "$keys")
xkeys=$("$XRAY_BIN" x25519); private=$(awk '/^PrivateKey:/ {print $2}' <<< "$xkeys"); public=$(awk '/^Password/ {print $NF}' <<< "$xkeys")
printf '%s|www.example.com|aa\n' "$public" > "$REALITY_INFO"
printf '%s\n' "${pair%%|*}" "$seed" "$private" | jq -Rn '[inputs] as [$dec,$seed,$private] | {inbounds:[{protocol:"vless",port:443,settings:{users:[{id:"00000000-0000-4000-8000-000000000000",flow:"xtls-rprx-vision"}],decryption:$dec},streamSettings:{security:"reality",realitySettings:{privateKey:$private,mldsa65Seed:$seed,serverNames:["www.example.com"],shortIds:["aa"]}}}]}' > "$XRAY_CONFIG"
public_ip() { printf '203.0.113.7'; }
show_subscription || exit 81
[[ $(cat "$SUBSCRIPTION_INFO") = *"&pqv=$verify"* ]]
cp "$SUBSCRIPTION_INFO" original
printf '%s|www.example.com|bb\n' "$public" > "$REALITY_INFO"
if show_subscription; then exit 81; fi
cmp original "$SUBSCRIPTION_INFO"
''')
 def test_official_wrapper_constrains_environment_paths(self):
  if not os.environ.get('PINNED_INSTALLER'):self.skipTest('set PINNED_INSTALLER to verified fixed upstream source')
  self.run_case(['run_official_installer','normalize_official_writes'],r'''
XRAY_INSTALL_URL=fixture
XRAY_INSTALL_SHA256=7f70c95f6b418da8b4f4883343d602964915e28748993870fd554383afdbe555
XRAY_CONFIG="$RUN/etc/config.json"
curl() { cat "$PINNED_INSTALLER"; }
export DAT_PATH="$RUN/unrelated" JSON_PATH="$RUN/other-config" JSONS_PATH="$RUN/split-config"
bash() {
 [[ "$DAT_PATH" = "$RUN/geo" && "$JSON_PATH" = "$RUN/etc" && -z "$JSONS_PATH" ]] || return 1
 touch "$RUN/official-called"
}
run_official_installer install-geodata || exit 81
[[ -f "$RUN/official-called" && "$DAT_PATH" = "$RUN/unrelated" && "$JSON_PATH" = "$RUN/other-config" && "$JSONS_PATH" = "$RUN/split-config" ]]
''')
 def test_official_core_matrix(self):
  binary=os.environ.get('XRAY_TEST_BINARY')
  if not binary:self.skipTest('set XRAY_TEST_BINARY to a verified official core')
  self.run_case(['valid_appearance','valid_sni','valid_short_id','extract_vlessenc_value','validate_encryption_token','generate_encryption_pair','validate_reality_key','generate_reality_keys','write_config','clear_rollback','rollback_config'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
service_account() { printf '%s:%s\n' "$(id -u)" "$(id -g)"; }
for AUTH_MODE in x25519 mlkem768; do
 for TRAFFIC_MODE in native xorpub random; do
  pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
  keys=$(generate_reality_keys); IFS='|' read -r private public <<< "$keys"
  preserve=false
  for mode in encryption reality encryption; do
   write_config 18443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" "$mode" "$private" "$public" www.example.com 20220701 "$preserve"
   clear_rollback
   jq '.inbounds[0].tag="custom" | .dns={servers:["1.1.1.1"]}' "$XRAY_CONFIG" > "$RUN/extra.json"
   mv "$RUN/extra.json" "$XRAY_CONFIG"
   preserve=true
  done
  jq -e '.inbounds[0].tag=="custom" and .dns.servers==["1.1.1.1"]' "$XRAY_CONFIG" >/dev/null
 done
done
''')
 def test_nested_rollback_cleanup_interrupt_keeps_outer_baseline(self):
  names=['restore_file','on_exit','rollback_config','clear_rollback','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','abort_install']
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  self.run_case(names,r'''
mkdir -p "$RUN/system" "$RUN/geo"
printf BASELINE > "$XRAY_CONFIG"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf UNIT > "$RUN/system/xray.service"
systemctl() { case "$1" in show) printf 'ActiveState=inactive\n';; is-active) return 1;; esac; }; pgrep() { return 1; }
(
'''+traps+r'''
 begin_install_snapshot || exit 1
 outer=$INSTALL_ROLLBACK_DIR
 ROLLBACK_DIR="$RUN/inner"; mkdir "$ROLLBACK_DIR"
 printf INTERMEDIATE > "$ROLLBACK_DIR/config.json"
 printf CURRENT > "$XRAY_CONFIG"
 rm() { command rm "$@" || return 1; if [[ "$*" == *"$outer"* ]]; then builtin kill -TERM "$BASHPID"; fi; }
 abort_install
 exit 91
) && exit 81 || result=$?
[[ $result = 143 && $(< "$XRAY_CONFIG") = BASELINE ]]
''')
 def test_exit_restores_config_even_if_staging_cleanup_fails(self):
  self.run_case(['on_exit','rollback_config','restore_install_snapshot','clear_install_snapshot'],r'''
ROLLBACK_DIR="$RUN/inner"; mkdir "$ROLLBACK_DIR"
printf BASELINE > "$ROLLBACK_DIR/config.json"; touch "$ROLLBACK_DIR/was-active"
printf CURRENT > "$XRAY_CONFIG"; printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
touch staging; STAGED_FILES=("$RUN/staging" "$ROLLBACK_DIR")
systemctl() { case $1 in stop) :;; show) echo ActiveState=inactive;; *) return 1;; esac; }; stop_xray_processes() { :; }
restart_xray() { touch restarted; }; warning() { touch warned; }
rm() { [[ "${!#}" != "$RUN/staging" ]] && command rm "$@"; }
(on_exit 0) && result=0 || result=$?
[[ $(< "$XRAY_CONFIG") == BASELINE && -e restarted && -e warned && -e staging && ! -e "$ROLLBACK_DIR" ]]
[[ "$result" == 0 ]]
''')
 def test_install_commit_or_restore_disarms_both_before_cleanup(self):
  names=['install_selected','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','abort_install','clear_rollback','on_exit']
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  for action in ('commit','restore','interrupt'):
   with self.subTest(action=action):
    self.run_case(names,'ACTION='+action+'\n'+r'''
mkdir -p "$RUN/system"
printf '{"baseline":true}' > "$XRAY_CONFIG"; printf UNIT > "$RUN/system/xray.service"
systemctl() { if [[ "$1" == show ]]; then printf 'ActiveState=inactive\n'; fi; }
run_official_installer() { :; }; generate_encryption_pair() { printf 'dec|enc'; }
write_config() { ROLLBACK_DIR="$RUN/inner"; mkdir "$ROLLBACK_DIR"; printf STALE > "$ROLLBACK_DIR/config.json"; printf NEW > "$XRAY_CONFIG"; }
success() { printf '%s\n' "$*" >> successes; }; show_subscription() { :; }; warning() { touch warned; }
(
'''+traps+r'''
 rm() {
  if [[ "${!#}" == "$RUN/inner" ]]; then
   touch cleanup-attempted
   if [[ "$ACTION" == interrupt ]]; then builtin kill -TERM "$BASHPID"; fi
   return 1
  fi
  command rm "$@"
 }
 if [[ "$ACTION" == restore ]]; then
  begin_install_snapshot || exit 91
  write_config
  restore_install_snapshot || exit 92
 else
  install_selected 443 uuid encryption || exit 93
 fi
 [[ -z "$ROLLBACK_DIR" && -z "$INSTALL_ROLLBACK_DIR" && "$RECOVERY_PENDING" == false ]] || exit 94
) && result=0 || result=$?
[[ -e cleanup-attempted && -e inner/config.json ]]
case "$ACTION" in
 restore) [[ "$result" == 0 && -e warned && $(< "$XRAY_CONFIG") == '{"baseline":true}' ]]; grep -q '安装回滚完成' successes ;;
 commit) [[ "$result" == 0 && -e warned && $(< "$XRAY_CONFIG") == NEW ]]; grep -q '安装完成' successes ;;
 interrupt) [[ "$result" == 143 && $(< "$XRAY_CONFIG") == NEW ]] ;;
esac
''')
 def test_exit_recovery_failure_returns_nonzero(self):
  names=['on_exit','rollback_config','clear_rollback','restore_install_snapshot','clear_install_snapshot']
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  for failure in ('stop','process','restore','restart'):
   with self.subTest(failure=failure):
    self.run_case(names,'FAILURE='+failure+'\n'+r'''
ROLLBACK_DIR="$RUN/pending"; mkdir "$ROLLBACK_DIR"
printf BASELINE > "$ROLLBACK_DIR/config.json"; touch "$ROLLBACK_DIR/was-active"
printf CURRENT > "$XRAY_CONFIG"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
systemctl() { if [[ $1 == show ]]; then echo ActiveState=inactive; else [[ $FAILURE != stop ]]; fi; }
stop_xray_processes() { [[ "$FAILURE" != process ]]; }
restore_file() { [[ "$FAILURE" != restore ]] && cp -p "$1" "$2"; }
restart_xray() { [[ "$FAILURE" != restart ]]; }
(
'''+traps+r'''
 exit 0
) && exit 81 || result=$?
[[ $result = 1 && -f "$ROLLBACK_DIR/config.json" ]]
''')
 def test_install_interrupt_restores_snapshot(self):
  names=['begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','on_exit']
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  for existing in (True,False):
   with self.subTest(existing=existing):
    self.run_case([n for n in names if n+'()' in SRC], 'EXISTING='+str(existing).lower()+'\n'+r'''
mkdir -p "$RUN/system" "$RUN/geo"
if "$EXISTING"; then printf OLD > "$XRAY_BIN"; printf OLD > "$XRAY_CONFIG"; printf OLDUNIT > "$RUN/system/xray.service"; fi
systemctl() { case "$1" in show) printf 'ActiveState=inactive\n';; is-active) return 1;; esac; }
pgrep() { return 1; }
(
'''+traps+r'''
 begin_install_snapshot || exit 1
 printf NEW > "$XRAY_BIN"; printf NEW > "$XRAY_CONFIG"; printf NEWUNIT > "$RUN/system/xray.service"
 builtin kill -INT "$BASHPID"
 exit 91
) && exit 81 || result=$?
[[ $result = 130 ]]
if "$EXISTING"; then
 [[ $(< "$XRAY_BIN") = OLD && $(< "$XRAY_CONFIG") = OLD && $(< "$RUN/system/xray.service") = OLDUNIT ]]
else
 [[ ! -e "$XRAY_BIN" && ! -e "$XRAY_CONFIG" && ! -e "$RUN/system/xray.service" ]]
fi
''')
 def test_modify_interrupt_restores_config_and_runtime(self):
  names=['write_config','rollback_config','clear_rollback','restore_install_snapshot','clear_install_snapshot','on_exit']
  # The same EXIT/INT/TERM declarations used by the real entrypoint.
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  for active in (True,False):
   with self.subTest(active=active):
    self.run_case([n for n in names if n+'()' in SRC], 'ACTIVE='+str(active).lower()+'\n'+r'''
STATE=$ACTIVE
printf '{}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
validate_encryption_pair() { :; }
service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
systemctl() {
 case "$1" in
 show) if "$STATE"; then printf 'ActiveState=active'; else printf 'ActiveState=inactive'; fi;;
 is-active) "$STATE";;
 stop) STATE=false; printf stop >> "$RUN/calls";;
 *) return 0;; esac
}
restart_xray() { printf restart >> "$RUN/calls"; STATE=true; }
pgrep() { return 1; }
(
'''+traps+r'''
 mv() { command mv "$@" || return 1; if [[ "${!#}" = "$XRAY_CONFIG" && ! -e signaled ]]; then touch signaled; builtin kill -TERM "$BASHPID"; fi; }
 write_config 443 uuid dec enc encryption || exit 1
 exit 91
) && exit 81 || result=$?
[[ $result = 143 && $(< "$XRAY_CONFIG") = '{}' && $(< "$ENCRYPTION_INFO") = enc ]]
'''+('grep -q restart "$RUN/calls"\n' if active else '! grep -q restart "$RUN/calls"\n'))
 def test_restore_uses_atomic_file_replacement(self):
  self.run_case(['rollback_config','clear_rollback'] + (['restore_file'] if 'restore_file()' in SRC else []),r'''
ROLLBACK_DIR="$RUN/pending"; mkdir "$ROLLBACK_DIR"
printf OLD > "$ROLLBACK_DIR/config.json"; chmod 604 "$ROLLBACK_DIR/config.json"; touch -t 202001010101 "$ROLLBACK_DIR/config.json"
printf NEW > "$XRAY_CONFIG"; ln "$XRAY_CONFIG" "$RUN/old-inode"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
rollback_config || exit 81
[[ $(< "$XRAY_CONFIG") = OLD && $(< "$RUN/old-inode") = NEW ]]
[[ $(stat -c '%a:%u:%g:%Y' "$XRAY_CONFIG") = $(stat -c '%a:%u:%g:%Y' "$RUN/old-inode") ]] && exit 82
[[ $(stat -c %a "$XRAY_CONFIG") = 604 ]]
''')
 def test_review_rollback_boundaries(self):
  names=['restore_install_snapshot','clear_install_snapshot','begin_install_snapshot','xray_pids','stop_xray_processes']
  self.run_case(names,r'''
INSTALL_ROLLBACK_DIR="$RUN/snapshot"; mkdir -p "$INSTALL_ROLLBACK_DIR" "$RUN/system" "$RUN/geo"
printf OLD > "$INSTALL_ROLLBACK_DIR/xray"; printf OLDUNIT > "$INSTALL_ROLLBACK_DIR/xray.service"; printf NEW > "$XRAY_BIN"
pgrep() { [[ ! -e terminated ]] || return 1; printf 12; }; readlink() { printf '%s' "$XRAY_BIN"; }
kill() { touch terminated; }; systemctl() { case $1 in show) echo "ActiveState=${unit_state:-active}";; stop) unit_state=inactive;; esac; }
restore_install_snapshot
[[ -e terminated && ! -e "$RUN/snapshot" && $(< "$XRAY_BIN") = OLD ]]
''')
  self.run_case(names,r'''
INSTALL_ROLLBACK_DIR="$RUN/snapshot"; mkdir -p "$INSTALL_ROLLBACK_DIR" "$RUN/system" "$RUN/geo"
printf NEW > "$XRAY_BIN"; printf UNIT > "$RUN/system/xray.service"
systemctl() { case $1 in show) echo "ActiveState=${unit_state:-active}";; stop) unit_state=inactive;; disable) touch attempted; return 1;; esac; }; pgrep() { return 1; }
if restore_install_snapshot; then exit 81; fi
[[ -e attempted && -e "$XRAY_BIN" && -e "$RUN/system/xray.service" && -d "$INSTALL_ROLLBACK_DIR" ]]
''')
  self.run_case(names,r'''
INSTALL_ROLLBACK_DIR="$RUN/snapshot"; mkdir -p "$INSTALL_ROLLBACK_DIR" "$RUN/geo"
systemctl() { case $1 in show) printf 'ActiveState=inactive\n';; stop) return 5;; is-active) return 1;; *) return 0;; esac; }; pgrep() { return 1; }
restore_install_snapshot
[[ -z "$INSTALL_ROLLBACK_DIR" ]]
begin_install_snapshot
''')
 def test_install_failure_and_retry(self):
  names=['install_selected','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','abort_install','clear_rollback']
  for existing in (False,True):
   self.run_case(names,r'''
mkdir -p "$RUN/system" "$RUN/geo"
systemctl() { case "$1" in show) if [[ -f active ]]; then printf 'ActiveState=active\n'; else printf 'ActiveState=inactive\n'; fi;; is-active) [[ -f active ]];; stop) rm -f active;; *) return 0;; esac; }
restart_xray() { touch active; }
run_official_installer() {
 if [[ "$1" = install ]]; then
  printf NEW > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
  mkdir -p "$RUN/system/xray.service.d" "$RUN/system/xray@.service.d"
  printf UNIT > "$RUN/system/xray.service"
  rm -f active
  return 0
 fi
 return 1
}
'''+('''printf OLD > "$XRAY_BIN"; chmod +x "$XRAY_BIN"; printf '{"original":true}' > "$XRAY_CONFIG"; chmod 640 "$XRAY_CONFIG"; printf UNIT > "$RUN/system/xray.service"; touch active
''' if existing else '')+r'''
if install_selected 443 uuid encryption; then exit 81; fi
[[ -z "$INSTALL_ROLLBACK_DIR" ]]
'''+('''[[ "$(<"$XRAY_BIN")" = OLD && "$(<"$XRAY_CONFIG")" = '{"original":true}' && -f active ]]
[[ $(stat -c %a "$XRAY_CONFIG") = 640 ]]
''' if existing else '''[[ ! -e "$XRAY_BIN" && ! -e "$RUN/system/xray.service.d" ]]
if install_selected 443 uuid encryption; then exit 81; fi
[[ -z "$INSTALL_ROLLBACK_DIR" ]]
'''))
 def test_update_rollback_leaves_unmodified_subscription_alone(self):
  names=['update_xray','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot']
  for kind in ('directory','file','link'):
   with self.subTest(kind=kind):
    self.run_case(names,'KIND='+kind+'\n'+r'''
mkdir -p "$RUN/system" "$RUN/geo"; printf UNIT > "$RUN/system/xray.service"
printf OLD > "$XRAY_BIN"; chmod +x "$XRAY_BIN"; printf '{}' > "$XRAY_CONFIG"
case "$KIND" in
 directory) mkdir "$SUBSCRIPTION_INFO"; printf KEEP > "$SUBSCRIPTION_INFO/unrelated" ;;
 file) printf KEEP > "$SUBSCRIPTION_INFO"; ln "$SUBSCRIPTION_INFO" "$RUN/same-inode" ;;
 link) printf KEEP > "$RUN/unrelated"; ln -s unrelated "$SUBSCRIPTION_INFO" ;;
esac
touch active
systemctl() {
 case "$1" in
 show) if [[ -f active ]]; then printf 'ActiveState=active\n'; else printf 'ActiveState=inactive\n'; fi;;
 stop) rm -f active;;
 daemon-reload) :;;
 *) return 95;; esac
}
restart_xray() { [[ $(< "$XRAY_BIN") = OLD ]] && touch active restarted; }
run_official_installer() {
 case "$1" in
 install) printf '#!/bin/sh\nprintf "Xray 26.11.9 (fixture)\\n"\n' > "$XRAY_BIN";;
 install-geodata) touch geo_attempted; return 1;;
 *) return 95;; esac
}
if update_xray 26.11.9; then exit 81; fi
[[ -f geo_attempted && -f restarted && -f active && -z "$INSTALL_ROLLBACK_DIR" ]]
[[ $(< "$XRAY_BIN") = OLD && $(< "$XRAY_CONFIG") = '{}' ]]
case "$KIND" in
 directory) [[ $(< "$SUBSCRIPTION_INFO/unrelated") = KEEP ]] ;;
 file) [[ "$SUBSCRIPTION_INFO" -ef "$RUN/same-inode" && $(< "$SUBSCRIPTION_INFO") = KEEP ]] ;;
 link) [[ $(readlink "$SUBSCRIPTION_INFO") = unrelated && $(< "$RUN/unrelated") = KEEP ]] ;;
esac
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY for native log parsing')
 def test_retained_file_logs_are_checked_before_core_changes(self):
  names=['install_selected','update_xray','begin_install_snapshot','clear_install_snapshot']
  self.run_case(names,r'''
CONFIG=$XRAY_CONFIG; LOG_ACTIVE_STATE=active
# This fixture tests preflight; the separate native test covers -test log creation.
test_xray_config() { :; }
mkdir "$RUN/system"; printf UNIT > "$RUN/system/xray.service"
printf '#!/bin/sh\nif [ "$2" = -dump ]; then exec "%s" "$@"; fi\nprintf "Xray 26.11.9 (fixture)\\n"\n' "$XRAY_TEST_BINARY" > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
systemctl() {
 case "$*" in
  'show -p ActiveState xray') echo "ActiveState=$LOG_ACTIVE_STATE";;
  'show -p User xray') echo "User=$log_user";;
  'show -p Group xray') echo "Group=$log_group";;
  'show -p WorkingDirectory xray') echo WorkingDirectory=/proc/self/cwd/work;;
  'stop xray') touch service-mutations;;
 esac
}
mktemp() { touch snapshot-attempted; command mktemp "$@"; }
run_official_installer() { if [[ $1 == install ]]; then touch installer-reached; systemctl stop xray; fi; }
restore_install_snapshot() { exit 92; }
generate_encryption_pair() { printf 'dec|enc'; }
write_config() { :; }; restart_xray() { :; }; show_subscription() { :; }
invoke() { if [[ $1 == update ]]; then update_xray 26.11.9; else install_selected 443 uuid encryption; fi; }

mkdir -p "$RUN/work/custom"
chmod 711 "$RUN" "$RUN/work"
log_user=$(id -un); log_group=$(id -gn)
if [[ $EUID == 0 ]]; then log_user=nobody; log_group=$(id -gn nobody); fi
command chgrp "$log_group" work/custom
chmod 770 work/custom
printf KEEP > work/custom/existing.log
command chgrp "$log_group" work/custom/existing.log
for caller in update reinstall; do
 for scenario in existing creatable journal disabled null_sink missing mixed_case exact_duplicate unwritable directory; do
  rm -f snapshot-attempted installer-reached service-mutations
  chmod 660 work/custom/existing.log
  access=none; err=''; level=warning
  case "$scenario" in
   existing) access=custom/existing.log;;
   creatable) err=custom/new.log;;
   disabled) access=gone/access.log; level=NoNe;;
   null_sink) err=/dev/null;;
   missing|mixed_case|exact_duplicate) access=/proc/self/cwd/gone/access.log;;
   unwritable) err=custom/existing.log; chmod 440 work/custom/existing.log;;
   directory) err=custom/;;
  esac
  jq -n --arg a "$access" --arg e "$err" --arg l "$level" '{log:{access:$a,error:$e,loglevel:$l}}' > "$CONFIG"
  case "$scenario" in
   mixed_case) printf '{"log":{"access":"%s"},"Log":{"loglevel":"warning"}}\n' "$access" > "$CONFIG";;
   exact_duplicate) printf '{"log":{"access":"%s"},"log":{"loglevel":"warning"}}\n' "$access" > "$CONFIG";;
  esac
  if invoke "$caller" > outcome 2>&1; then status=0; else status=$?; fi
  case "$scenario" in
   missing|mixed_case|exact_duplicate|unwritable|directory)
    if [[ $status == 0 || -e snapshot-attempted || -e installer-reached || -e service-mutations ]] ||
       ! grep -Fq '日志目标不可写' outcome || ! grep -Fq -- "${err:-$access}" outcome; then
      printf '%s %s: did not refuse log destination before snapshot/stop (status %s)\n' "$caller" "$scenario" "$status" >&2
      cat outcome >&2; exit 81
    fi;;
   *) [[ $status == 0 && -f installer-reached && -f snapshot-attempted ]] || { cat outcome >&2; exit 82; }
      printf '%s %s: reached installer\n' "$caller" "$scenario";;
  esac
  [[ $(<work/custom/existing.log) == KEEP && ! -e work/custom/new.log && ! -e gone ]]
 done
done
LOG_ACTIVE_STATE=inactive
rm -f snapshot-attempted installer-reached
printf '// managed by the operator\n{"log":{"error":"none"}}\n' > "$CONFIG"
invoke reinstall > outcome 2>&1 || { cat outcome >&2; exit 83; }
[[ -f installer-reached && -f snapshot-attempted ]]

# A stale unit with no core must still be repairable. The pinned helper can
# start the retained config, so unusable file logs must still block that path.
for prior in journal writable duplicate_missing invalid_with_log invalid_without_log; do
 rm -f "$XRAY_BIN" snapshot-attempted installer-reached service-mutations
 case "$prior" in
  journal) printf '{"log":{"loglevel":"warning"}}\n' > "$CONFIG";;
  writable) printf '{"log":{"access":"custom/existing.log"}}\n' > "$CONFIG";;
  duplicate_missing) printf '{"log":{"Acceſs":"/proc/self/cwd/gone/access.log"},"log":{"loglevel":"warning"}}\n' > "$CONFIG";;
  invalid_with_log) printf '{"log":{"loglevel":"warning"},"extra":NaN}\n' > "$CONFIG";;
  invalid_without_log) printf '{"extra":+1}\n' > "$CONFIG";;
 esac
 if [[ "$prior" == invalid_* ]]; then
  if invoke reinstall > outcome 2>&1; then cat outcome >&2; exit 87; fi
  grep -Fq '单个有效 JSON 对象' outcome || { cat outcome >&2; exit 88; }
  [[ ! -e installer-reached && ! -e snapshot-attempted && ! -e service-mutations ]] || exit 89
 elif [[ "$prior" == duplicate_missing ]]; then
  if invoke reinstall > outcome 2>&1; then exit 84; fi
  grep -Fq '日志目标不可写' outcome || { cat outcome >&2; exit 85; }
  [[ ! -e installer-reached && ! -e snapshot-attempted && ! -e service-mutations ]]
 else
  invoke reinstall > outcome 2>&1 || { cat outcome >&2; exit 86; }
  [[ -f installer-reached && -f snapshot-attempted ]]
 fi
done
''')
 def test_core_install_never_mutates_log_files(self):
  names=['install_selected','update_xray','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','abort_install']
  self.run_case(names,r'''
XRAY_CONFIG="$RUN/etc/config.json"
mkdir -p "$RUN/system"
systemctl() { if [[ "$1" = show ]]; then printf 'ActiveState=inactive\n'; fi; }
run_official_installer() {
 case "$1" in
  install)
    if [[ " $* " != *' --without-logfiles '* ]]; then
      mkdir -p "$RUN/logs"
      [[ -f "$RUN/logs/custom.log" ]] || : > "$RUN/logs/access.log"
      chmod 600 "$RUN/logs/"*.log
    fi
    printf '#!/bin/sh\nprintf "Xray 26.11.9 (fixture)\\n"\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN";;
  install-geodata) touch geo-attempted; return 1;;
  *) exit 91;;
 esac
}
if install_selected 443 uuid encryption; then exit 81; fi
[[ -e geo-attempted && ! -e "$XRAY_BIN" && -z "$INSTALL_ROLLBACK_DIR" ]]
if [[ -e "$RUN/logs" ]]; then printf 'failed fresh install created unsnapshotted logs\n' >&2; exit 82; fi
mkdir "$RUN/logs" "$RUN/etc"
printf 'custom log\n' > "$RUN/logs/custom.log"; chmod 640 "$RUN/logs/custom.log"
printf OLD > "$XRAY_BIN"; chmod +x "$XRAY_BIN"; printf '{}' > "$XRAY_CONFIG"
printf UNIT > "$RUN/system/xray.service"
for caller in update reinstall; do
 rm -f geo-attempted
 if [[ "$caller" = update ]]; then
  if update_xray 26.11.9; then exit 83; fi
 else
  if install_selected 443 uuid encryption; then exit 84; fi
 fi
 [[ -e geo-attempted && $(<"$XRAY_BIN") = OLD && -z "$INSTALL_ROLLBACK_DIR" ]]
 if [[ $(stat -c %a "$RUN/logs/custom.log") != 640 ]]; then
  printf '%s changed unsnapshotted custom log permissions\n' "$caller" >&2; exit 85
 fi
done
''')
 def test_install_rollback_restores_invalidated_subscription(self):
  names=['install_selected','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','abort_install','write_config','on_exit']
  setup=r'''
mkdir -p "$RUN/system" "$RUN/geo"; printf UNIT > "$RUN/system/xray.service"
printf '#!/bin/sh\nexit 0\n# old\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"; printf ORIGINAL > "$SUBSCRIPTION_INFO"; chmod 600 "$SUBSCRIPTION_INFO"
systemctl() { case $1 in show) echo "ActiveState=${unit_state:-active}";; stop) unit_state=inactive;; esac; }
run_official_installer() { :; }
generate_encryption_pair() { printf 'dec|enc'; }; validate_encryption_pair() { :; }
service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
'''
  self.run_case(names,setup+r'''
restart_xray() {
 if [[ ! -e attempted ]]; then
  [[ ! -e "$SUBSCRIPTION_INFO" ]] || return 91
  touch attempted
  return 1
 fi
 touch restarted
}
if install_selected 443 uuid encryption; then exit 81; fi
[[ -f attempted && -f restarted && -z "$INSTALL_ROLLBACK_DIR" && -z "$ROLLBACK_DIR" ]]
[[ $(< "$SUBSCRIPTION_INFO") = ORIGINAL && $(stat -c %a "$SUBSCRIPTION_INFO") = 600 && $(< "$XRAY_CONFIG") = '{}' ]]
''')
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  self.run_case(names,setup+r'''
restart_xray() { touch restarted; }
(
'''+traps+r'''
 rm() {
  command rm "$@" || return 1
  if [[ "$*" = "-f $SUBSCRIPTION_INFO" ]]; then
   touch invalidated
   builtin kill -TERM "$BASHPID"
  fi
 }
 install_selected 443 uuid encryption
 exit 91
) && exit 81 || status=$?
[[ $status = 143 && -f invalidated && -f restarted ]]
[[ $(< "$SUBSCRIPTION_INFO") = ORIGINAL && $(stat -c %a "$SUBSCRIPTION_INFO") = 600 && $(< "$XRAY_CONFIG") = '{}' ]]
if compgen -G "$RUN/snapshot-*" >/dev/null; then exit 82; fi
''')
 def test_menu_update_binds_selected_version_and_rejects_wrong_readback(self):
  names=['main_menu','current_xray_version','update_xray','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot']
  for behavior in ('older-release','same','match','prerelease','no-op','wrong','failed-output','wrong-prefix'):
   with self.subTest(behavior=behavior):
    self.run_case(names,'BEHAVIOR='+behavior+'\n'+r'''
mkdir -p "$RUN/system"; printf UNIT > "$RUN/system/xray.service"
printf '{}' > "$XRAY_CONFIG"
printf '#!/bin/sh\ncase "$1" in version) printf "Xray 26.11.9 (fixture)\\n";; *) touch parser-called;; esac\n' > "$XRAY_BIN"
if [[ $BEHAVIOR == prerelease ]]; then sed -i 's/26\.11\.9/26.11.10-rc.1/' "$XRAY_BIN"; fi
chmod +x "$XRAY_BIN"; cp -p "$XRAY_BIN" original
systemctl() { case "$*" in *ActiveState*) printf 'ActiveState=inactive\n';; *UnitFileState*) printf 'UnitFileState=disabled\n';; stop*|daemon-reload) :;; *) return 95;; esac; }
print_header() { :; }; menu_item() { :; }; success() { printf '%s\n' "$*" >> success-log; }
read() { if [[ "${!#}" = choice ]]; then if [[ ! -f menu-entered ]]; then choice=2; touch menu-entered; else choice=0; fi; fi; }
latest_xray_version() {
 printf 'lookup\n' >> lookups
 case "$BEHAVIOR" in older-release) printf 26.11.8;; same) printf 26.11.9;; *) printf 26.11.10;; esac
}
run_official_installer() {
 printf '%s\n' "$*" >> helper-calls
 if [[ "$1" = install ]]; then
  case "$BEHAVIOR" in
   match|prerelease) version=26.11.10;; wrong) version=26.11.11;; no-op) return 0;;
   failed-output|wrong-prefix) version=26.11.10;; *) return 95;;
  esac
  prefix=Xray; rc=0
  [[ "$BEHAVIOR" != wrong-prefix ]] || prefix=Other
  [[ "$BEHAVIOR" != failed-output ]] || rc=17
  printf '#!/bin/sh\ncase "$1" in version) touch version-probed; printf "%s %s (fixture)\\n"; exit %s;; *) touch parser-called;; esac\n' "$prefix" "$version" "$rc" > "$XRAY_BIN"
 fi
}
main_menu
[[ $(<lookups) = lookup && -z "$INSTALL_ROLLBACK_DIR" ]] || exit 89
case "$BEHAVIOR" in
 older-release|same)
  [[ ! -e helper-calls && ! -e parser-called ]] && cmp original "$XRAY_BIN" || { printf 'non-upgrade reached the helper\n'; exit 81; };;
 match|prerelease)
  [[ $(<helper-calls) = $'install --version v26.11.10 --without-geodata --without-logfiles --no-update-service\ninstall-geodata' ]] || { printf 'selected tag was not passed to helper\n'; exit 82; }
  [[ -f version-probed && -f parser-called ]] && grep -q '更新完成' success-log || exit 83;;
 *)
  cmp original "$XRAY_BIN" && [[ ! -e parser-called ]] && ! grep -q '更新完成' success-log || { printf 'wrong readback did not roll back before parser/commit\n'; exit 84; }
  [[ $(<helper-calls) = 'install --version v26.11.10 --without-geodata --without-logfiles --no-update-service' ]] || exit 85
  if [[ "$BEHAVIOR" != no-op ]]; then [[ -f version-probed ]] || exit 86; fi;;
esac
''')
 def test_stopped_update_rejects_incompatible_config(self):
  self.run_case(['update_xray','begin_install_snapshot','clear_install_snapshot'],r'''
mkdir -p "$RUN/system"; printf UNIT > "$RUN/system/xray.service"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"
systemctl() { case "$1" in show) printf 'ActiveState=inactive\n';; is-active) return 1;; esac; }
run_official_installer() { printf '#!/bin/sh\nif [ "$1" = version ]; then printf "Xray 26.11.9 (fixture)\\n"; else printf "checked\\n" >> "%s"; exit 1; fi\n' "$RUN/parser-calls" > "$XRAY_BIN"; }
restore_install_snapshot() { touch restored; }
if update_xray 26.11.9; then exit 81; fi
[[ -f restored && -s "$RUN/parser-calls" && -d "$INSTALL_ROLLBACK_DIR" ]]
''')
 def test_stopped_update_requires_confirmed_stop(self):
  self.run_case(['update_xray'],r'''
mkdir -p "$RUN/system"; touch "$RUN/system/xray.service"
begin_install_snapshot() { INSTALL_ROLLBACK_DIR=$RUN/system; }
run_official_installer() { :; }; current_xray_version() { echo 26.11.9; }
test_xray_config() { :; }; restore_enablement() { :; }
clear_install_snapshot() { touch committed; }; restore_install_snapshot() { touch restored; }
systemctl() { case $1 in stop) touch stopped;; show) echo "ActiveState=${reply%:*}"; return "${reply##*:}";; esac; }
stop_xray_processes() { exit 84; }  # Other units may share the same binary.
for reply in active:0 activating:0 unknown:0 failed:0 inactive:5; do
 if update_xray 26.11.9; then exit 81; fi
 [[ -f stopped && -f restored && ! -e committed ]] || exit 82
 rm stopped restored
done
reply=inactive:0; update_xray 26.11.9 || exit 83
[[ -e committed && ! -e restored ]]
''')
 def test_update_preserves_stopped(self):
  self.run_case(['update_xray','begin_install_snapshot','clear_install_snapshot'],r'''
mkdir -p "$RUN/system" "$RUN/geo"; printf UNIT > "$RUN/system/xray.service"
printf '#!/bin/sh\nif [ "$1" = version ]; then printf "Xray 26.11.9 (fixture)\\n"; fi\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"
systemctl() { case "$1" in show) printf 'ActiveState=inactive\n';; is-active) return 1;; esac; }
run_official_installer() { printf '# updated\n' >> "$XRAY_BIN"; }
restart_xray() { exit 81; }
update_xray 26.11.9
[[ $(tail -n 1 "$XRAY_BIN") = '# updated' && -z "$INSTALL_ROLLBACK_DIR" ]]
''')
 def test_stop_failure_retains_recovery(self):
  self.run_case(['restore_install_snapshot'],r'''
INSTALL_ROLLBACK_DIR="$RUN/pending"; mkdir -p "$INSTALL_ROLLBACK_DIR"
printf ORIGINAL > "$INSTALL_ROLLBACK_DIR/config.json"; printf NEW > "$XRAY_CONFIG"
mkdir -p "$RUN/system"; printf UNIT > "$RUN/system/xray.service"
systemctl() { if [[ "$1" = show ]]; then printf 'ActiveState=active\n'; else return 1; fi; }
if restore_install_snapshot; then exit 81; fi
[[ "$(<"$XRAY_CONFIG")" = NEW && -f "$INSTALL_ROLLBACK_DIR/config.json" ]]
''')
 def test_failed_restart_checks_residual_processes_before_restore(self):
  self.run_case(['modify_config','valid_port','valid_uuid'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"users":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }; current_port() { printf 443; }
read() { case "${!#}" in choice) choice=1;; input) input='';; *) builtin read "$@";; esac; }
systemctl() { case $1 in show) echo "ActiveState=${unit_state:-active}";; stop) unit_state=inactive;; esac; }
write_config() { :; }; restart_xray() { return 1; }
stop_xray_processes() { touch inspected; return 1; }
rollback_config() { touch wrongly-restored; }
modify_config || true
[[ -f inspected && ! -e wrongly-restored ]]
''')
 def test_failed_restore_does_not_restart_partial_config(self):
  self.run_case(['modify_config','valid_port','valid_uuid'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"clients":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
current_port() { printf 443; }
read() { case "${!#}" in choice) choice=1;; input) input='';; *) builtin read "$@";; esac; }
write_config() { :; }
systemctl() { case $1 in show) echo "ActiveState=${unit_state:-active}";; stop) unit_state=inactive;; esac; }
restart_xray() { if [[ -e restarted ]]; then touch BAD_SECOND_RESTART; fi; touch restarted; return 1; }
stop_xray_processes() { :; }
rollback_config() { touch restore-attempted; return 1; }
modify_config || true
[[ -f restore-attempted && ! -e BAD_SECOND_RESTART ]]
''')
 def test_process_identity_and_failure(self):
  self.run_case(['xray_pids','stop_xray_processes'],r'''
pgrep() { [[ ! -f stopped ]] || return 1; printf '12\n13\n'; }
readlink() { case "$1" in */12/exe) printf '%s (deleted)' "$XRAY_BIN";; *) printf /other;; esac; }
kill() { [[ "$*" = '-TERM 12' ]] || exit 81; touch stopped; }
stop_xray_processes
[[ -f stopped ]]
pgrep() { return 2; }
if stop_xray_processes; then exit 82; fi
''')
 def test_unconfirmed_stop_preserves_files(self):
  names=['uninstall_xray','has_xray_residue','restore_install_snapshot','clear_install_snapshot','on_exit','rollback_config']
  for action in ('uninstall','install','edit'):
   with self.subTest(action=action):
    self.run_case(names,'action='+action+'\n'+r'''
mkdir system etc snapshot; touch system/xray.service
test_xray_config() { :; }
XRAY_CONFIG=$RUN/etc/config.json
printf CURRENT > "$XRAY_CONFIG"; printf OLD > snapshot/config.json
systemctl() {
 case $1 in
  stop) touch stopped;;
  show) if [[ ! -f stopped ]]; then echo ActiveState=active; else touch checked; echo ActiveState=inactive; return 5; fi;;
  disable) touch disabled;;
 esac
}
case $action in
 uninstall) if uninstall_xray <<< y; then exit 81; fi;;
 install) INSTALL_ROLLBACK_DIR=$RUN/snapshot; if restore_install_snapshot; then exit 82; fi;;
 edit) ROLLBACK_DIR=$RUN/snapshot; if (on_exit 0); then exit 83; fi;;
esac
[[ -e stopped && -e checked && ! -e disabled && -e system/xray.service ]]
[[ $(< "$XRAY_CONFIG") == CURRENT && $(< snapshot/config.json) == OLD ]]
''')
 def test_uninstall_query_failure_keeps_files(self):
  self.run_case(['uninstall_xray','has_xray_residue','xray_pids','stop_xray_processes'],r'''
printf ORIGINAL > "$XRAY_CONFIG"
read() { confirm=y; }; systemctl() { return 1; }; pgrep() { return 2; }
if uninstall_xray; then exit 81; fi
[[ "$(<"$XRAY_CONFIG")" = ORIGINAL ]]
''')
 def test_stable_and_changed_pid(self):
  self.run_case(['restart_xray','xray_main_pid'],r'''
systemctl() { if [[ "$1" = show ]]; then if [[ -e changed ]]; then printf 'MainPID=13'; else printf 'MainPID=12'; fi; fi; }
readlink() { printf '%s' "$XRAY_BIN"; }
sleep() { :; }
restart_xray
readlink() { printf '%s (deleted)' "$XRAY_BIN"; }
if restart_xray; then echo 'obsolete executable passed restart check'; exit 80; fi
readlink() { printf '%s' "$XRAY_BIN"; }
sleep() { touch changed; }
if restart_xray; then exit 81; fi
''')
 def test_netstat_parser_error_is_not_a_free_port(self):
  self.run_case(['port_in_use','check_port'],r'''
ss() { return 2; }; netstat() { printf 'tcp 0 0 :::443 :::* LISTEN\n'; }
awk() { touch parsed; return 1; }
if check_port 443 2>diagnostic; then exit 81; fi
[[ -e parsed ]] && grep -q '无法查询' diagnostic || exit 82
''')
 def test_reinstall_exempts_only_an_active_service(self):
  self.run_case(['main','valid_port','valid_uuid','valid_auth','valid_appearance','current_port','port_in_use','check_port','xray_active_state'],r'''
REALITY_SHORT_ID_SET=false
require_root_and_dependencies() { :; }; install_selected() { touch installed; }
printf '{"inbounds":[{"port":443}]}' > "$XRAY_CONFIG"
ss() { printf 'LISTEN 0 128 *:443 *:*\n'; }
systemctl() { printf 'ActiveState=%s\n' "$reply"; }
reply=inactive
if main install; then exit 81; fi
[[ ! -e installed ]] || exit 82
reply=active; main install || exit 83
[[ -e installed ]]
''')
 def test_menu_state_and_unavailable_version(self):
  self.run_case(['xray_status_line','main_menu','current_xray_version','xray_active_state'],r'''
color_enabled() { return 1; }; menu_item() { :; }; print_header() { :; }
printf '#!/bin/sh\nexit 7\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
systemctl() { printf 'ActiveState=inactive\n'; return 1; }
xray_status_line > status; grep -q '状态未知' status
latest_xray_version() { touch fetched; }
main_menu <<< $'2\n\n0'
[[ ! -e fetched ]]
''')
 def test_port_fallback(self):
  self.run_case(['port_in_use','check_port'],r'''
ss() { return 2; }; netstat() { return 0; }
check_port 443
netstat() { printf 'tcp 0 0 :::443 :::* LISTEN\n'; }
if check_port 443; then exit 81; fi
ss() { return 0; }
check_port 443
''')
 def test_recovery_blocks_new_snapshot(self):
  self.run_case(['begin_install_snapshot'],r'''
INSTALL_ROLLBACK_DIR="$RUN/pending"; mkdir -p "$INSTALL_ROLLBACK_DIR"
printf ORIGINAL > "$INSTALL_ROLLBACK_DIR/config.json"
if begin_install_snapshot; then exit 81; fi
[[ "$INSTALL_ROLLBACK_DIR" = "$RUN/pending" ]]
''')
 def test_dependency_installs_process_tools(self):
  o=self.run_case(['require_root_and_dependencies'],r'''
id() { printf 0; }
command() { if [[ "$*" = '-v pgrep' && ! -e ready ]]; then return 1; fi; builtin command "$@"; }
apt-get() { printf '%s\n' "$*"; touch ready; }
require_root_and_dependencies
[[ -f ready ]]
''')
  self.assertIn('procps',o.stdout)
  self.assertIn('openssl',o.stdout)
 def test_noninteractive_no_args_never_installs_dependencies(self):
  self.run_case(['main'],r'''
require_root_and_dependencies() { touch dependencies; }
main_menu() { touch menu; }
if (main) < /dev/null; then exit 81; else [[ $? = 2 ]]; fi
[[ ! -e dependencies && ! -e menu ]]
''')
 def test_service_query_failure_does_not_commit_or_clean_up(self):
  self.run_case(['write_config','begin_install_snapshot','restore_install_snapshot'],r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"; printf ORIGINAL > "$SUBSCRIPTION_INFO"
systemctl() {
 case "$1" in show) printf 'ActiveState=inactive\n'; return 17;; is-active) return 17;; *) touch mutated;; esac
}
if write_config 443 uuid dec enc encryption; then exit 81; fi
[[ $(< "$XRAY_CONFIG") = '{}' && $(< "$SUBSCRIPTION_INFO") = ORIGINAL && -z "$ROLLBACK_DIR" ]]
if begin_install_snapshot; then exit 82; fi
[[ -z "$INSTALL_ROLLBACK_DIR" ]]
INSTALL_ROLLBACK_DIR="$RUN/pending"; mkdir "$INSTALL_ROLLBACK_DIR"
if restore_install_snapshot; then exit 83; fi
[[ -e "$XRAY_BIN" && -d "$INSTALL_ROLLBACK_DIR" && ! -e mutated ]]
''')
 def test_dependency_failure_stops_before_continuing(self):
  self.run_case(['require_root_and_dependencies'],r'''
id() { printf 0; }
systemctl() { printf 'Version=252\n'; }
command() { if [[ "$*" = '-v pgrep' && ! -e ready ]]; then return 1; fi; builtin command "$@"; }
apt-get() { if [[ "${!#}" = update ]]; then return 0; fi; touch ready; return 17; }
if (require_root_and_dependencies || return $?); then exit 81; fi
[[ -e ready ]]
''')
 def test_official_unit_write_failure_is_fatal(self):
  if not os.environ.get('PINNED_INSTALLER'):self.skipTest('set PINNED_INSTALLER to verified fixed upstream source')
  self.run_case(['normalize_official_writes'],r'''
cp "$PINNED_INSTALLER" official
normalize_official_writes official
awk '/^install_startup_service_file\(\)/ {inside=1} inside {print} inside && /^}/ {exit}' official > unit.sh
# Keep the fixed literal anchors intact until after normalization.
python3 -c 'from pathlib import Path; p=Path("unit.sh"); p.write_text(p.read_text().replace("/etc/systemd/system", "system"))'
cat >> unit.sh <<'SHELL'
INSTALL_USER_UID=0; INSTALL_USER=root; JSONS_PATH=''; JSON_PATH=config
systemctl() { touch daemon-reload; }
systemd_cat_config() { :; }
install_startup_service_file
touch completed
SHELL
mkdir system
command bash unit.sh
[[ -f completed && -f daemon-reload && -s system/xray.service && -s system/xray@.service ]]
rm completed daemon-reload system/xray@.service
mkdir system/xray@.service
if command bash unit.sh; then exit 81; fi
[[ ! -e completed && ! -e daemon-reload ]]
''')
 def test_failed_rollback_restart_keeps_config_snapshot(self):
  self.run_case(['modify_config','rollback_config','clear_rollback','valid_port','valid_uuid'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"users":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }; current_port() { printf 443; }
read() { case "${!#}" in choice) choice=1;; input) input='';; *) builtin read "$@";; esac; }
systemctl() { case $1 in show) echo "ActiveState=${unit_state:-active}";; stop) unit_state=inactive;; esac; }; stop_xray_processes() { :; }
write_config() {
 ROLLBACK_DIR="$RUN/pending"; mkdir "$ROLLBACK_DIR"
 cp "$XRAY_CONFIG" "$ROLLBACK_DIR/config.json"; cp "$ENCRYPTION_INFO" "$ROLLBACK_DIR/encryption.info"
 printf NEW > "$XRAY_CONFIG"
}
restart_xray() { printf 'restart\n' >> restarts; return 1; }
modify_config || true
[[ $(wc -l < restarts) = 2 && $(< "$XRAY_CONFIG") != NEW ]]
[[ "$ROLLBACK_DIR" = "$RUN/pending" && -f "$ROLLBACK_DIR/config.json" && "$RECOVERY_PENDING" = true ]]
''')
 def test_config_change_invalidates_old_link_and_rollback_restores_it(self):
  self.run_case(['write_config','rollback_config','clear_rollback'],r'''
validate_encryption_pair() { :; }; service_account() { id -u | tr '\n' ':'; id -g; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"; printf ORIGINAL > "$SUBSCRIPTION_INFO"
write_config 443 uuid dec enc encryption || exit 82
[[ ! -e "$SUBSCRIPTION_INFO" ]]
rollback_config || exit 83
[[ $(< "$XRAY_CONFIG") = '{}' && $(< "$SUBSCRIPTION_INFO") = ORIGINAL ]]
''')
 def test_config_write_never_moves_client_info_into_directory(self):
  self.run_case(['write_config','rollback_config','clear_rollback'],r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"; printf ORIGINAL > "$SUBSCRIPTION_INFO"
mkdir "$ENCRYPTION_INFO"
if write_config 443 uuid dec enc encryption; then exit 81; fi
[[ $(< "$XRAY_CONFIG") = '{}' && $(< "$SUBSCRIPTION_INFO") = ORIGINAL ]]
[[ -z $(find "$ENCRYPTION_INFO" -mindepth 1) ]]
''')
 def test_subscription_rejects_unsupported_profile(self):
  self.run_case(['show_subscription','valid_port','valid_uuid','uri_encode'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"users":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"},"streamSettings":{"method":"raw","security":"none"}}]}' > "$XRAY_CONFIG"
cp "$XRAY_CONFIG" valid.json
printf enc > "$ENCRYPTION_INFO"
validate_encryption_pair() { :; }; public_ip() { printf 192.0.2.1; }
show_subscription || exit 82
cp "$SUBSCRIPTION_INFO" original
for change in '.inbounds[0].streamSettings.security="tls"' '.inbounds[0].streamSettings.method="ws"' '.inbounds[0].settings.users[0].flow=""' '.inbounds[0].protocol="trojan"' '., .' ; do
 jq "$change" valid.json > "$XRAY_CONFIG"
 if show_subscription; then exit 81; fi
 cmp original "$SUBSCRIPTION_INFO"
done
''')
 def test_parser_rejects_trailing_separators_and_extra_lines(self):
  self.run_case(['valid_ipv6','valid_appearance','validate_encryption_token'],r'''
valid_ipv6 '::ffff:192.0.2.1'
if valid_ipv6 '::ffff:192.0.2.1.'; then exit 81; fi
key=mlkem768x25519plus.native.0rtt.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA
validate_encryption_token "$key" 0rtt
if validate_encryption_token "$key." 0rtt; then exit 82; fi
if validate_encryption_token "$key"$'\nextra' 0rtt; then exit 83; fi
''')
 def test_menu_keeps_recovery_reference(self):
  self.run_case(['main_menu'],r'''
print_header() { :; }; menu_item() { :; }
read() { if [[ "$*" = *choice ]]; then if [[ ! -e entered ]]; then choice=1; touch entered; else choice=0; fi; fi; }
interactive_install() { INSTALL_ROLLBACK_DIR="$RUN/pending"; mkdir -p "$INSTALL_ROLLBACK_DIR"; return 1; }
main_menu
[[ "$INSTALL_ROLLBACK_DIR" = "$RUN/pending" ]]
''')
 def test_menu_pending_recovery_allows_only_diagnostics(self):
  self.run_case(['main_menu'],r'''
print_header() { :; }; menu_item() { :; }
step=0; RECOVERY_PENDING=false
read() {
 if [[ "${!#}" = choice ]]; then
  local -a choices=(6 1 2 3 4 6 7 5 0)
  choice=${choices[step]}; step=$((step+1))
 fi
}
interactive_install() { touch unsafe; }; current_xray_version() { touch unsafe; }
latest_xray_version() { :; }; restart_xray() { touch unsafe; }; uninstall_xray() { touch unsafe; }
show_subscription() { touch unsafe; }; journalctl() { touch diagnostic; }
modify_config() {
 if [[ -n "$ROLLBACK_DIR" ]]; then touch unsafe; fi
 ROLLBACK_DIR="$RUN/pending"; RECOVERY_PENDING=true; return 1
}
main_menu
[[ ! -e unsafe && -e diagnostic && "$ROLLBACK_DIR" = "$RUN/pending" ]]
''')
 def test_config_write_preserves_existing_directory_permissions(self):
  self.run_case(['write_config','clear_rollback'],r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
mkdir -m 750 "$RUN/config-dir"; XRAY_CONFIG="$RUN/config-dir/config.json"
write_config 443 uuid dec enc encryption || exit 82
[[ $(stat -c %a "$RUN/config-dir") = 750 && $(stat -c %a "$XRAY_CONFIG") = 600 ]]
clear_rollback
''')
 def test_awk_parser_has_no_warning(self):
  o=self.run_case(['extract_vlessenc_value'],'''value=$(extract_vlessenc_value $'Authentication: X\\n"encryption": "test"' 'Authentication: X' encryption)
[[ "$value" = test ]]''')
  self.assertEqual(o.stderr,'')
 def test_config_recovery_blocks_new_write(self):
  self.run_case(['write_config'],r'''
ROLLBACK_DIR="$RUN/pending"; mkdir -p "$ROLLBACK_DIR"
validate_encryption_pair() { :; }; service_account() { printf '%s:%s\n' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
if write_config 443 uuid dec enc encryption; then exit 81; fi
[[ "$ROLLBACK_DIR" = "$RUN/pending" && ! -e "$XRAY_CONFIG" ]]
''')
 def test_restart_requires_real_stable_process(self):
  self.run_case(['restart_xray'] + (['xray_main_pid'] if 'xray_main_pid()' in SRC else []),r'''
systemctl() { if [[ "$1" = show ]]; then printf '0\n'; else return 0; fi; }
if restart_xray; then exit 81; fi
''')
 def test_dropin_only_uninstall(self):
  self.run_case(['uninstall_xray'] + [n for n in ('xray_pids','stop_xray_processes','has_xray_residue') if n+'()' in SRC],r'''
mkdir -p "$RUN/system/xray.service.d"
printf OLD > "$RUN/system/xray.service.d/custom.conf"
read() { confirm=y; }
systemctl() { case "$1" in show) printf 'ActiveState=inactive\n';; is-active|is-enabled) return 1;; *) return 0;; esac; }
pgrep() { return 1; }
run_official_installer() { exit 81; }
uninstall_xray
[[ ! -d "$RUN/system/xray.service.d" ]]
''')
 def test_fresh_rollback_removes_generated_dropins(self):
  self.run_case(['restore_install_snapshot','clear_install_snapshot'],r'''
INSTALL_ROLLBACK_DIR="$RUN/snapshot"; mkdir -p "$INSTALL_ROLLBACK_DIR" "$RUN/system/xray.service.d" "$RUN/system/xray@.service.d" "$RUN/geo"
printf NEW > "$RUN/system/xray.service.d/10.conf"
systemctl() { if [[ "$1" = show ]]; then printf 'ActiveState=inactive\n'; fi; }
restore_install_snapshot
[[ ! -e "$RUN/system/xray.service.d" && ! -e "$RUN/system/xray@.service.d" ]]
''')
 def test_ipv6_subscription_rejects_ipv4_only_listener(self):
  self.run_case(['show_subscription','valid_port','valid_uuid','uri_encode'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","listen":"0.0.0.0","port":443,"settings":{"users":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf enc > "$ENCRYPTION_INFO"; printf ORIGINAL > "$SUBSCRIPTION_INFO"
validate_encryption_pair() { :; }
public_ip() { printf '[2001:db8::7]'; }
if show_subscription; then exit 81; fi
[[ $(< "$SUBSCRIPTION_INFO") = ORIGINAL ]]
jq '.inbounds[0].listen="2001:db8::42"' "$XRAY_CONFIG" > v6; mv v6 "$XRAY_CONFIG"
public_ip() { printf 192.0.2.1; }
if show_subscription; then exit 82; fi
[[ $(< "$SUBSCRIPTION_INFO") = ORIGINAL ]]
public_ip() { [[ "$1" == 6 ]] && printf '[2001:db8::7]'; }
show_subscription >/dev/null || exit 83
jq '.inbounds[0] |= (.listen="::" | .streamSettings.sockopt.v6only=true)' "$XRAY_CONFIG" > v6; mv v6 "$XRAY_CONFIG"
cp "$SUBSCRIPTION_INFO" prior
public_ip() { printf 192.0.2.1; }
if show_subscription >/dev/null; then echo 'IPv4 link for IPv6-only socket'; exit 84; fi
cmp prior "$SUBSCRIPTION_INFO"
public_ip() { [[ $1 == 6 ]] && printf '[2001:db8::8]'; }
show_subscription >/dev/null || exit 85
grep -Fq '@[2001:db8::8]:443?' "$SUBSCRIPTION_INFO"
''')
 def test_invalid_subscription_rejected(self):
  o=self.run_case(['show_subscription','validate_encryption_token','valid_appearance','valid_port','valid_uuid','uri_encode'],r'''
printf '%s' '{"inbounds":[{"protocol":"vless","port":443,"settings":{"clients":[{"id":"00000000-0000-4000-8000-000000000000","flow":"xtls-rprx-vision"}],"decryption":"old"}}]}' > "$XRAY_CONFIG"
printf INVALID > "$ENCRYPTION_INFO"
public_ip() { printf 192.0.2.1; }
if show_subscription; then exit 81; fi
[[ ! -e "$SUBSCRIPTION_INFO" ]]
''')
  self.assertIn('客户端加密信息或配置参数无效',o.stderr)
 def test_target_sync(self):
  self.run_case(['write_config'],r'''
validate_encryption_pair() { :; }; validate_reality_key() { :; }; valid_sni() { :; }; valid_short_id() { :; }
service_account() { printf '%s:%s\n' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '%s' '{"inbounds":[{"settings":{"clients":[{"id":"old"}]},"streamSettings":{"security":"reality","realitySettings":{"target":"old.example:443","dest":"old.example:443","serverNames":["old.example"]}}}]}' > "$XRAY_CONFIG"
write_config 443 uuid dec enc reality private public new.example 20220701 true
jq -e '.inbounds[0].streamSettings.realitySettings | (.target // .dest)=="new.example:443"' "$XRAY_CONFIG"
''')
 def test_port_query_failure(self):
  self.run_case(['port_in_use'],'''ss() { return 77; }; netstat() { return 77; }
if port_in_use 443; then exit 81; else [[ $? = 2 ]]; fi''')
 def test_ipv6(self):
  self.run_case(['valid_ipv6'],'''for ip in '1::2:' ':1::2'; do if valid_ipv6 "$ip"; then exit 81; fi; done
for ip in '::' '::1' '2001:db8::' '::ffff:192.0.2.1'; do valid_ipv6 "$ip" || exit 82; done''')
 def test_public_ip_ignores_partial_failure_and_never_follows_cache_link(self):
  self.run_case(['public_ip','valid_ipv4','valid_ipv6'],r'''
mkdir -p "$RUN/etc"
printf KEEP > "$RUN/unrelated"; ln -s ../unrelated "$RUN/etc/.public-ip"
curl() { printf '203.0.113.18'; }
[[ $(public_ip) = 203.0.113.18 ]]
[[ $(< "$RUN/unrelated") = KEEP ]]
rm -f "$RUN/etc/.public-ip"
curl() { printf '203.0.113.19'; return 17; }
if public_ip; then exit 81; fi
[[ ! -e "$RUN/etc/.public-ip" ]]
''')
 def test_install_snapshot_preserves_symlinks_and_absent_directories(self):
  self.run_case(['begin_install_snapshot','restore_install_snapshot','clear_install_snapshot'],r'''
mkdir -p "$RUN/system" "$RUN/geo" "$RUN/etc"
printf OLD > "$RUN/real-core"; ln -s real-core "$XRAY_BIN"
printf OLDCONFIG > "$RUN/real-config"; ln -s ../real-config "$RUN/etc/config.json"; XRAY_CONFIG="$RUN/etc/config.json"
printf UNIT > "$RUN/system/real-unit"; ln -s real-unit "$RUN/system/xray.service"
systemctl() { case "$*" in *ActiveState*) printf 'ActiveState=inactive\n';; *UnitFileState*) printf 'UnitFileState=disabled\n';; esac; }
begin_install_snapshot || exit 81
rm "$XRAY_BIN" "$XRAY_CONFIG" "$RUN/system/xray.service"
printf NEW > "$XRAY_BIN"; printf NEW > "$XRAY_CONFIG"; printf NEWUNIT > "$RUN/system/xray.service"
restore_install_snapshot || exit 82
[[ -L "$XRAY_BIN" && $(readlink "$XRAY_BIN") = real-core ]]
[[ -L "$XRAY_CONFIG" && $(readlink "$XRAY_CONFIG") = ../real-config ]]
[[ -L "$RUN/system/xray.service" && $(readlink "$RUN/system/xray.service") = real-unit ]]
rm "$XRAY_BIN" "$XRAY_CONFIG" "$RUN/system/xray.service" "$RUN/geo/"* 2>/dev/null || true
rmdir "$RUN/etc" "$RUN/geo"
begin_install_snapshot || exit 83
mkdir -p "$RUN/etc" "$RUN/geo"
printf NEW > "$XRAY_CONFIG"; printf NEW > "$RUN/geo/geoip.dat"
restore_install_snapshot || exit 84
[[ ! -e "$RUN/etc" && ! -e "$RUN/geo" ]]
''')
 def test_reinstall_preserves_stopped_and_enablement_scope(self):
  self.run_case(['install_selected','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot','abort_install','clear_rollback'],r'''
mkdir -p "$RUN/system" "$RUN/geo"
printf OLD > "$XRAY_BIN"; chmod +x "$XRAY_BIN"; printf '{}' > "$XRAY_CONFIG"
printf UNIT > "$RUN/system/custom.service"; ln -s custom.service "$RUN/system/xray.service"
STATE=inactive; ENABLED=enabled-runtime
systemctl() {
 case "$*" in
  *ActiveState*) printf 'ActiveState=%s\n' "$STATE";;
  *UnitFileState*) printf 'UnitFileState=%s\n' "$ENABLED";;
  stop*) STATE=inactive;;
  disable*) ENABLED=disabled;;
  'enable --runtime xray') ENABLED=enabled-runtime;;
  'enable xray') ENABLED=enabled;;
 esac
}
run_official_installer() { [[ "$*" != install\ * || "$*" = *--no-update-service* ]] || exit 90; STATE=active; ENABLED=enabled; }
generate_encryption_pair() { printf 'dec|enc'; }
write_config() { :; }; show_subscription() { :; }
restart_xray() { STATE=active; touch wrongly-started; }
install_selected 443 uuid encryption || exit 81
[[ "$STATE" = inactive && "$ENABLED" = enabled-runtime && ! -e wrongly-started ]]
''')
 def test_install_rollback_restores_enablement_scope(self):
  self.run_case(['begin_install_snapshot','restore_install_snapshot','clear_install_snapshot'],r'''
mkdir -p "$RUN/system" "$RUN/geo"
printf OLD > "$XRAY_BIN"; printf UNIT > "$RUN/system/xray.service"
for enabled in enabled-runtime disabled; do
 ENABLED=$enabled
 systemctl() {
  case "$*" in
   *ActiveState*) printf 'ActiveState=inactive\n';;
   *UnitFileState*) printf 'UnitFileState=%s\n' "$ENABLED";;
   disable*) ENABLED=disabled;;
   'enable --runtime xray') ENABLED=enabled-runtime;;
   'enable xray') ENABLED=enabled;;
  esac
 }
 begin_install_snapshot || exit 81
 ENABLED=enabled
 restore_install_snapshot || exit 82
 [[ "$ENABLED" = "$enabled" ]] || exit 83
done
''')
 def test_candidate_files_removed_on_precommit_signal(self):
  names=['write_config','on_exit','restore_install_snapshot','rollback_config','clear_install_snapshot','clear_rollback']
  traps='\n'.join(re.findall(r'^trap .* (?:EXIT|INT|TERM)$', SRC, re.M))
  self.run_case(names,r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '{}' > "$XRAY_CONFIG"; printf OLD > "$ENCRYPTION_INFO"
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
(
'''+traps+r'''
 chown() { builtin kill -TERM "$BASHPID"; }
 write_config 443 uuid dec enc encryption || exit 1
 exit 91
) && exit 81 || status=$?
[[ "$status" = 143 && $(< "$XRAY_CONFIG") = '{}' && $(< "$ENCRYPTION_INFO") = OLD ]]
if compgen -G "$XRAY_CONFIG.tmp.*" >/dev/null; then exit 82; fi
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY to a verified official core')
 def test_subscription_rejects_wrong_corresponding_reality_public_key(self):
  self.run_case(['show_subscription','valid_port','valid_uuid','valid_sni','valid_short_id','validate_reality_key','validate_encryption_token','valid_appearance','uri_encode','generate_encryption_pair','generate_reality_keys','extract_vlessenc_value'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
pair=$(generate_encryption_pair); printf '%s\n' "${pair#*|}" > "$ENCRYPTION_INFO"
keys=$(generate_reality_keys); IFS='|' read -r private public <<< "$keys"
printf '%s\n' "${pair%%|*}" "$private" | jq -Rn '[inputs] as [$dec,$private] | {inbounds:[{protocol:"vless",port:443,settings:{users:[{id:"00000000-0000-4000-8000-000000000000",flow:"xtls-rprx-vision"}],decryption:$dec},streamSettings:{security:"reality",realitySettings:{privateKey:$private,serverNames:["www.example.com"],shortIds:["aa"]}}}]}' > "$XRAY_CONFIG"
printf '%s|www.example.com|aa\n' "$public" > "$REALITY_INFO"
public_ip() { printf '203.0.113.7'; }
show_subscription || exit 81
cp "$SUBSCRIPTION_INFO" original
keys=$(generate_reality_keys); IFS='|' read -r _ wrong <<< "$keys"
printf '%s|www.example.com|aa\n' "$wrong" > "$REALITY_INFO"
if show_subscription; then exit 82; fi
cmp original "$SUBSCRIPTION_INFO"
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY for key checks')
 def test_mismatched_encryption_never_replaces_link(self):
  self.run_case(['show_subscription','valid_port','valid_uuid','uri_encode','generate_encryption_pair','extract_vlessenc_value'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
public_ip() { printf 192.0.2.1; }
for AUTH_MODE in x25519 mlkem768; do
 pair=$(generate_encryption_pair); other=$(generate_encryption_pair)
 jq -R '{inbounds:[{protocol:"vless",port:443,settings:{users:[{id:"00000000-0000-4000-8000-000000000000",flow:"xtls-rprx-vision"}],decryption:.}}]}' <<< "${pair%%|*}" > "$XRAY_CONFIG"
 enc=${pair#*|}; printf '%s' "$enc" > "$ENCRYPTION_INFO"
 show_subscription >/dev/null || exit 81
 [[ -s "$SUBSCRIPTION_INFO" ]] || exit 82
 cp "$SUBSCRIPTION_INFO" saved
 for wrong in "${other#*|}" "${enc/native/random}" "${previous:-${other#*|}}"; do
  printf '%s' "$wrong" > "$ENCRYPTION_INFO"
  if show_subscription >/dev/null; then exit 83; fi
  cmp saved "$SUBSCRIPTION_INFO"
 done
 previous=$enc
 jq '.inbounds[0].settings.decryption |= sub("600s";"300-900s")' "$XRAY_CONFIG" > updated
 mv updated "$XRAY_CONFIG"
 printf '%s' "$enc" > "$ENCRYPTION_INFO"
 "$XRAY_BIN" run -test -config "$XRAY_CONFIG" >/dev/null 2>&1 || exit 84
 show_subscription >/dev/null || { echo "rejected retained $AUTH_MODE timing"; exit 85; }
 cmp saved "$SUBSCRIPTION_INFO"
done
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY for key checks')
 def test_private_keys_stay_out_of_arguments(self):
  self.run_case(['generate_encryption_pair','extract_vlessenc_value','generate_reality_keys','validate_reality_key','valid_sni','valid_short_id','write_config','clear_rollback','show_subscription','valid_port','valid_uuid','uri_encode'],r'''
public_ip() { printf 192.0.2.1; }
printf '%s\n' '#!/bin/sh' 'if [ "${2:-}" = -i ]; then touch leaked; exit 91; fi' 'exec "$XRAY_TEST_BINARY" "$@"' > "$XRAY_BIN"
chmod +x "$XRAY_BIN"
for AUTH_MODE in x25519 mlkem768; do
 pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
 keys=$(generate_reality_keys); IFS='|' read -r secret pub <<< "$keys"
 jq() {
  if [[ "$*" == *"$dec"* || "$*" == *"$secret"* ]]; then touch leaked; return 92; fi
  command jq "$@"
 }
 write_config 443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" reality "$secret" "$pub" www.example.com aa || { [[ ! -e leaked ]] || echo 'secret argument'; exit 81; }
 clear_rollback
 show_subscription >/dev/null || exit 82
 [[ ! -e leaked && -s "$SUBSCRIPTION_INFO" ]]
done
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY for key checks')
 def test_mlkem_legacy_identifier_and_derivation_failure(self):
  self.run_case(['validate_encryption_pair','generate_encryption_pair','extract_vlessenc_value'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
pair=$(generate_encryption_pair); other=$(generate_encryption_pair)
openssl() {
 case $1 in version) printf 'OpenSSL %s' "$version_stub";; dgst) command openssl "$@";; *) return 71;; esac
}
for version_stub in 1.1.1w 3.0.16 3.4.1; do
 validate_encryption_pair "${pair%%|*}" "${pair#*|}" || exit 81
 if validate_encryption_pair "${pair%%|*}" "${other#*|}"; then exit 82; fi
done
version_stub=3.5.0
if validate_encryption_pair "${pair%%|*}" "${pair#*|}"; then exit 83; fi
''')
 def test_linked_core_not_executed_by_status_or_version(self):
  self.run_case(['xray_status_line','current_xray_version'],r'''
printf '#!/bin/sh\ntouch executed\necho Xray 1.2.3\n' > foreign; chmod +x foreign; ln -s foreign "$XRAY_BIN"
xray_status_line
if current_xray_version; then exit 81; fi
[[ ! -e executed ]]
''')
 def test_keys_reject_noncanonical_base64url(self):
  self.run_case(['validate_reality_key','validate_encryption_token','valid_appearance'],r'''
valid=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA
bad=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB
validate_reality_key "$valid"
validate_encryption_token "mlkem768x25519plus.native.0rtt.$valid" 0rtt
if validate_reality_key "$bad"; then exit 81; fi
if validate_encryption_token "mlkem768x25519plus.native.0rtt.$bad" 0rtt; then exit 82; fi
''')
 def test_help_and_invalid_cli_statuses_precede_mutation(self):
  for args,expected in [('--help',0),('-h',0),('install --help',0),('install -h',0),('--help extra',2),('install --help extra',2),('install --port',2),('install --port 0',2),('install --uuid bad',2),('install --sni bad',2),('install --auth bad',2),('install --mode bad',2),('install --short-id aa',2),('invalid',2)]:
   with self.subTest(args=args):
    self.run_case(['main','show_help','valid_port','valid_uuid','valid_sni','valid_short_id','valid_auth','valid_appearance'],r'''
SCRIPT_VERSION=fixture; REALITY_SHORT_ID_SET=false
require_root_and_dependencies() { touch mutated; }
install_selected() { touch mutated; }
'''+f'(main {args}) > help-output 2>errors && status=0 || status=$?\n[[ "$status" = {expected} && ! -e mutated ]]\n')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY to a verified official core')
 def test_reality_target_precedence_native(self):
  self.run_case(['write_config','clear_rollback','valid_appearance','valid_sni','valid_short_id','validate_reality_key','generate_reality_keys','generate_encryption_pair','extract_vlessenc_value','validate_encryption_token'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
keys=$(generate_reality_keys); IFS='|' read -r private public <<< "$keys"
write_config 443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" reality "$private" "$public" old.example aa || exit 81
clear_rollback
cp "$XRAY_CONFIG" original
jq '.inbounds[0].streamSettings.realitySettings |= (.target="old.example:443" | .dest="invalid")' original > check.json
"$XRAY_BIN" run -test -config check.json >/dev/null 2>&1 || exit 82
for target in invalid ''; do
 jq --arg target "$target" '.inbounds[0].streamSettings.realitySettings |= (.target=$target | .dest="old.example:443")' original > check.json
 if "$XRAY_BIN" run -test -config check.json >/dev/null 2>&1; then exit 83; fi
done
''')
 def test_pinned_installer_main_status_and_complete_units(self):
  self.run_case(['run_official_installer','normalize_official_writes'],r'''
XRAY_INSTALL_URL=fixture
XRAY_INSTALL_SHA256=7f70c95f6b418da8b4f4883343d602964915e28748993870fd554383afdbe555
curl() { cat "$PINNED_INSTALLER"; }
bash() {
 python3 - "$1" "$RUN" <<'PY'
import pathlib,re,sys
source=pathlib.Path(sys.argv[1]).read_text();root=pathlib.Path(sys.argv[2])
parts=[]
for name in ['main','check_if_running_as_root','judgment_parameters','install_file','install_xray','install_startup_service_file','start_xray','remove_xray']:
 m=re.search(r'^'+name+r'\(\) \{\n.*?^\}',source,re.M|re.S);assert m,name
 text=m[0]
 text=text.replace('"/usr/local/bin/$NAME"','"'+str(root/'core')+'"').replace('/usr/local/bin/',str(root)+'/')
 for a,b in [('/etc/systemd/system',str(root/'system')),('/usr/local/bin/xray',str(root/'core')),('/usr/local/etc/xray',str(root/'etc')),('/usr/local/share/xray',str(root/'geo')),('/var/log/xray',str(root/'logs')),('/etc/logrotate.d',str(root/'logrotate'))]:
  text=re.sub(re.escape(a)+r'(?=$|[/\s\"\'`;})])',lambda m:b,text)
 assert not re.search(r'(?<![\w/-])/(?:etc|usr/local|var/log|proc|lib|usr/lib)/',text),text
 parts.append(text)
(root/'official-functions.sh').write_text('\n'.join(parts)+'\n')
PY
 cat >> "$RUN/official-functions.sh" <<'SHELL'
DAT_PATH="$RUN/geo"; JSON_PATH="$RUN/etc"; JSONS_PATH=''; NO_GEODATA=0; NO_LOGFILES=0; N_UP_SERVICE=0
HELP=0; CHECK=0; REMOVE=0; INSTALL_GEODATA=0; FORCE=0; REINSTALL=0; BETA=0; LOGROTATE=0
INSTALL=0; LOCAL_FILE=''; SPECIFIED_VERSION=''; PROXY=''; PACKAGE_MANAGEMENT_REMOVE=fixture
XRAY_IS_INSTALLED_BEFORE_RUNNING_SCRIPT=1; XRAY_RUNNING=$ACTIVE; MACHINE=arm64-v8a
INSTALL_USER=root; INSTALL_USER_UID=0; INSTALL_USER_GID=0
identify_the_operating_system_and_architecture() { [[ "$FAULT" != os ]]; }
id() { if [[ "$FAULT" = root ]]; then printf 1; else command id "$@"; fi; }
install_software() { :; }; tput() { :; }; get_current_version() { CURRENT_VERSION=v0.0.1; }
get_latest_version() { RELEASE_LATEST=v26.11.9; }; version_gt() { :; }; download_xray() { [[ "$FAULT" != download ]]; }
decompression() { printf NEW > "$TMP_DIRECTORY/xray"; }
check_install_user() { :; }; systemd_cat_config() { :; }; sleep() { :; }; pidof() { [[ "$ACTIVE" = 1 ]] && printf 12; }
stop_xray() { printf stop >> "$RUN/upstream-calls"; }
systemctl() {
 case "$*" in
  list-unit-files*) printf 'xray.service disabled\n';;
  start*) printf start >> "$RUN/upstream-calls";;
  enable*) printf enable >> "$RUN/upstream-calls";;
 esac
}
main "$@"
SHELL
 command bash -n "$RUN/official-functions.sh" || { nl -ba "$RUN/official-functions.sh"; return 1; }
 FAULT="$FAULT" ACTIVE="$ACTIVE" RUN="$RUN" command bash "$RUN/official-functions.sh" "${@:2}"
}
mkdir -p "$RUN/system/xray.service.d" "$RUN/system/xray@.service.d" "$RUN/etc" "$RUN/geo"
printf OLD > "$XRAY_BIN"; printf '{}' > "$RUN/etc/config.json"
printf MAIN > "$RUN/system/xray.service"; printf TEMPLATE > "$RUN/system/xray@.service"
for d in xray.service.d xray@.service.d; do
 for name in 10-donot_touch_single_conf.conf 10-donot_touch_multi_conf.conf custom.conf; do printf '%s' "$d/$name" > "$RUN/system/$d/$name"; done
done
find "$RUN/system" -type f -exec sha256sum {} + > unit-before
for ACTIVE in 0 1; do
 FAULT=none
 run_official_installer install --without-geodata --without-logfiles --no-update-service || exit 81
 [[ $(< "$XRAY_BIN") = NEW ]]
 [[ ! -e "$RUN/logs" ]]
 find "$RUN/system" -type f -exec sha256sum {} + > unit-after; cmp unit-before unit-after
 if [[ "$ACTIVE" = 0 ]]; then [[ ! -e "$RUN/upstream-calls" ]]; else [[ $(< "$RUN/upstream-calls") = stopstart ]]; fi
 rm -f "$RUN/upstream-calls"
done
for FAULT in root os download; do
 printf KEEP > "$XRAY_BIN"
 if run_official_installer install --without-geodata --without-logfiles --no-update-service; then exit 82; fi
 [[ $(< "$XRAY_BIN") = KEEP ]]
done
FAULT=none
if run_official_installer invalid-argument; then exit 83; fi
# An explicit upstream no-op exit remains successful and does not write the core.
run_official_installer install --version v0.0.1 --without-geodata --without-logfiles --no-update-service || exit 84
[[ $(< "$XRAY_BIN") = KEEP ]]
''')
 def test_verified_installer_reused_only_in_transaction(self):
  self.run_case(['run_official_installer','normalize_official_writes'],r'''
XRAY_INSTALL_URL=fixture XRAY_INSTALL_SHA256=7f70c95f6b418da8b4f4883343d602964915e28748993870fd554383afdbe555
curl() { echo fetch >> count; cat "$PINNED_INSTALLER"; }
bash() {
    echo "$2" >> actions
    if [[ $2 == install ]]; then cp "$1" expected; else cmp "$1" expected; fi
}
transaction() {
    local official_payload=''
    run_official_installer install || return 1
    run_official_installer install-geodata || return 1
}
transaction && transaction || exit 80
[[ $(<count) == $'fetch\nfetch' && $(<actions) == $'install\ninstall-geodata\ninstall\ninstall-geodata' ]]
''')
 def test_pinned_installer_transformations_fail_closed(self):
  self.run_case(['run_official_installer','normalize_official_writes'],r'''
XRAY_INSTALL_URL=fixture
XRAY_INSTALL_SHA256=7f70c95f6b418da8b4f4883343d602964915e28748993870fd554383afdbe555
curl() { cat "$PINNED_INSTALLER"; }
bash() { touch executed; }
run_official_installer install || exit 81
[[ -e executed ]]; rm executed
curl() { cat "$PINNED_INSTALLER"; printf '\n# changed\n'; }
if run_official_installer install; then exit 82; fi
[[ ! -e executed ]]
cp "$PINNED_INSTALLER" exact
normalize_official_writes exact || exit 83
if normalize_official_writes exact; then exit 84; fi
for change in missing adjacent; do
 python3 - "$PINNED_INSTALLER" "$change" <<'PY'
import pathlib,sys
s=pathlib.Path(sys.argv[1]).read_text();a='  install_file xray\n'
assert s.count(a)==1
pathlib.Path('bad-source').write_text(s.replace(a,'' if sys.argv[2]=='missing' else a+a))
PY
 if normalize_official_writes bad-source; then exit 85; fi
done
''')
 def test_service_and_version_query_failures_block_actual_consumers(self):
  self.run_case(['uninstall_xray','has_xray_residue','xray_pids','stop_xray_processes','xray_active_state','current_xray_version'],r'''
XRAY_CONFIG="$RUN/etc/config.json"; mkdir -p "$RUN/etc"
printf ORIGINAL > "$XRAY_CONFIG"
read() { confirm=y; }; pgrep() { return 1; }
systemctl() { if [[ "$*" = *ActiveState* ]]; then printf 'ActiveState=inactive\n'; return 17; fi; return 17; }
if uninstall_xray; then exit 81; fi
[[ $(< "$XRAY_CONFIG") = ORIGINAL ]] || exit 83
printf '#!/bin/sh\nprintf "Xray 26.11.9 (fixture)\\n"\nexit 17\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
version=$(current_xray_version || true)
[[ -z "$version" ]] || exit 82
''')
 def test_upstream_inplace_writes_reject_symlink_targets(self):
  self.run_case(['update_xray','install_selected','begin_install_snapshot'],r'''
mkdir -p "$RUN/system" "$RUN/geo"
printf UNIT > "$RUN/system/xray.service"; printf KEEP > "$RUN/unrelated"
ln -s unrelated "$XRAY_BIN"; chmod +x "$RUN/unrelated"; printf '{}' > "$XRAY_CONFIG"
systemctl() { case "$*" in *ActiveState*) printf 'ActiveState=inactive\n';; *UnitFileState*) printf 'UnitFileState=disabled\n';; esac; }
run_official_installer() { touch mutated; return 1; }; restore_install_snapshot() { :; }; abort_install() { :; }
if update_xray 26.11.9; then exit 81; fi
[[ ! -e mutated && $(< "$RUN/unrelated") = KEEP ]]
if install_selected 443 uuid encryption; then exit 82; fi
[[ ! -e mutated && $(< "$RUN/unrelated") = KEEP ]]
''')
 def test_interactive_and_cli_defaults_and_all_choices(self):
  self.run_case(['interactive_install','main','valid_port','valid_uuid','valid_sni','valid_short_id','valid_auth','valid_appearance'],r'''
REALITY_SHORT_ID_SET=false
section_title() { :; }; menu_item() { :; }; prompt_default() { printf '%s' "$1"; }
current_port() { :; }; check_port() { printf '%s\n' "$1" >> port-checks; }
require_root_and_dependencies() { touch deps; }
install_selected() { printf '%s|%s|%s|%s|%s|%s|%s\n' "$1" "$2" "$3" "${4:-}" "${5:-}" "$AUTH_MODE" "$TRAFFIC_MODE" > selected; }
read() {
 if [[ "$*" = *' -p '* ]]; then
  case "${!#}" in choice) choice=$CHOICE;; port|uuid|sni) printf -v "${!#}" '%s' '';; sid) sid='';; esac
 else builtin read "$@"; fi
}
for CHOICE in 1 2; do
 interactive_install || exit 81
 if [[ "$CHOICE" = 1 ]]; then expected='encryption||20220701'; else expected='reality|www.sega.com|20220701'; fi
 [[ $(< selected) = "443|00000000-0000-4000-8000-000000000000|$expected|mlkem768|native" ]] || exit 82
done
for AUTH_MODE in x25519 mlkem768; do
 for TRAFFIC_MODE in native xorpub random; do
  main install --port 65535 --uuid 00000000-0000-4000-8000-000000000001 --sni www.example.com --short-id AA --auth "$AUTH_MODE" --mode "$TRAFFIC_MODE" || exit 83
  [[ $(< selected) = "65535|00000000-0000-4000-8000-000000000001|reality|www.example.com|AA|$AUTH_MODE|$TRAFFIC_MODE" ]] || exit 84
 done
done
''')
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY to a verified official core')
 def test_native_links_roundtrip_and_retained_keys(self):
  names=['write_config','modify_config','show_subscription','link_config','clear_rollback','rollback_config','valid_port','valid_uuid','valid_sni','valid_short_id','valid_appearance','current_port','uri_encode','generate_encryption_pair','generate_reality_keys','validate_encryption_token','validate_reality_key','extract_vlessenc_value']
  o=self.run_case(names,r'''
XRAY_BIN="$XRAY_TEST_BINARY"
service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
public_ip() { printf '[2001:db8::7]'; }; hostname() { printf '节点 +/# ?'; }
read() { if [[ "$*" = *' -p '* ]]; then case "${!#}" in choice) choice=1;; input) input='';; esac; else builtin read "$@"; fi; }
for mode in encryption reality; do
 pair=$(generate_encryption_pair); IFS='|' read -r dec enc <<< "$pair"
 keys=$(generate_reality_keys); IFS='|' read -r private public <<< "$keys"
 write_config 18443 00000000-0000-4000-8000-000000000000 "$dec" "$enc" "$mode" "$private" "$public" www.example.com aa || exit 81
 clear_rollback
 cp "$XRAY_CONFIG" original.json
 ( generate_encryption_pair() { exit 99; }; generate_reality_keys() { exit 99; }; modify_config ) > /dev/null || exit 82
 jq -e --slurpfile old original.json '.inbounds[0].settings.decryption==$old[0].inbounds[0].settings.decryption and .inbounds[0].streamSettings==$old[0].inbounds[0].streamSettings' "$XRAY_CONFIG" >/dev/null || exit 83
 show_subscription >/dev/null || exit 84
 cp "$SUBSCRIPTION_INFO" "$mode.link"
 python3 - "$mode" <<'PY'
import pathlib,urllib.parse,sys
mode=sys.argv[1];link=pathlib.Path(mode+'.link').read_text().strip();p=urllib.parse.urlsplit(link);q=urllib.parse.parse_qs(p.query)
assert p.scheme=='vless' and p.hostname=='2001:db8::7' and p.port==18443
assert p.username=='00000000-0000-4000-8000-000000000000'
assert q['encryption']==[pathlib.Path('encryption.info').read_text().strip()]
assert q['type']==['tcp'] and q['flow']==['xtls-rprx-vision']
assert urllib.parse.unquote(p.fragment)=='节点 +/# ? VLESS-E'+('-REALITY' if mode=='reality' else '')
assert q['security']==['reality' if mode=='reality' else 'none']
if mode=='reality':assert q['pbk'] and q['sid']==['aa'] and q['sni']==['www.example.com']
PY
done
''')
  self.assertNotIn('PrivateKey:',o.stdout)
 @unittest.skipUnless(os.environ.get('XRAY_TEST_BINARY'), 'set XRAY_TEST_BINARY for key checks')
 def test_retained_seed_requires_safe_export_before_modify(self):
  self.run_case(['modify_config','valid_port','valid_uuid','valid_sni','valid_short_id','validate_reality_key','generate_reality_keys'],r'''
XRAY_BIN="$XRAY_TEST_BINARY"
keys=$(generate_reality_keys)
printf '%s\n' "${keys%%|*}" | jq -R '{inbounds:[{protocol:"vless",port:443,settings:{users:[{id:"00000000-0000-4000-8000-000000000000",flow:"xtls-rprx-vision"}],decryption:"existing"},streamSettings:{security:"reality",realitySettings:{privateKey:.,mldsa65Seed:.,serverNames:["www.example.com"],shortIds:["aa"]}}}]}' > "$XRAY_CONFIG"
printf existing > "$ENCRYPTION_INFO"; printf original > "$SUBSCRIPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
derive_public_key() { if [[ $1 == mldsa65 ]]; then touch blocked; return 1; fi; printf '%s' "${keys_public}"; }
keys_public=${keys#*|}
write_config() { touch written; return 1; }
if modify_config <<< $'1\n\n\n\n\n'; then exit 81; fi
[[ ! -e written && -e blocked && $(< "$SUBSCRIPTION_INFO") == original ]]
''')
 def test_modify_refuses_unmanaged_or_multiple_config_objects_before_prompting(self):
  self.run_case(['modify_config'],r'''
printf enc > "$ENCRYPTION_INFO"
section_title() { :; }; menu_item() { :; }; prompt_default() { :; }
read() { touch prompted; return 1; }
write_config() { touch written; }
for cfg in '{"inbounds":[{"port":443,"protocol":"trojan"}]}' '{} {}'; do
 printf '%s' "$cfg" > "$XRAY_CONFIG"
 modify_config || true
 [[ ! -e prompted && ! -e written && $(< "$XRAY_CONFIG") = "$cfg" ]] || exit 81
done
''')
 def test_update_checks_existing_json_before_installing_core(self):
  self.run_case(['update_xray','begin_install_snapshot','restore_install_snapshot','clear_install_snapshot'],r'''
mkdir -p "$RUN/system"; printf UNIT > "$RUN/system/xray.service"
printf '#!/bin/sh\nif [ "$1" = version ]; then printf "Xray 26.11.9 (fixture)\\n"; fi\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
systemctl() { case "$*" in *ActiveState*) printf 'ActiveState=inactive\n';; *UnitFileState*) printf 'UnitFileState=disabled\n';; stop*) :;; *) return 1;; esac; }
run_official_installer() { touch installer-called; }
for cfg in '{} {}' 'null' ''; do
 printf '%s' "$cfg" > "$XRAY_CONFIG"
 if update_xray 26.11.9; then exit 81; fi
 [[ ! -e installer-called && -z "$INSTALL_ROLLBACK_DIR" && $(< "$XRAY_CONFIG") = "$cfg" ]] || exit 82
done
printf '{}' > "$XRAY_CONFIG"
update_xray 26.11.9 || exit 83
[[ -e installer-called ]]
''')
 def test_staging_cleanup_failure_cannot_leave_live_config_unapplied(self):
  self.run_case(['write_config','rollback_config','clear_rollback'],r'''
validate_encryption_pair() { :; }; service_account() { printf '%s:%s' "$(id -u)" "$(id -g)"; }
printf '#!/bin/sh\nexit 0\n' > "$XRAY_BIN"; chmod +x "$XRAY_BIN"
printf '{}' > "$XRAY_CONFIG"
# 模拟提交后仍需清理的临时文件，不依赖校验日志的存在。
mv() {
 command mv "$@" || return 1
 if [[ ${!#} == "$XRAY_CONFIG" ]]; then touch "${@: -2:1}"; fi
}
rm() {
 local target="${!#}"
 if [[ "$target" == "$XRAY_CONFIG.tmp."* ]]; then
  [[ "$1" != -rf ]] || touch cleanup-failed
  return 1
 fi
 command rm "$@"
}
write_config 443 uuid dec enc encryption || exit 81
[[ -f cleanup-failed && -n "$ROLLBACK_DIR" ]] || exit 82
clear_rollback || exit 83
jq -e '.inbounds[0].port == 443' "$XRAY_CONFIG"
''')
 def test_uninstall_residue_shapes_and_private_selfdelete(self):
  for shape in ('none','complete','binary','config','main','template','dropin','dangling'):
   with self.subTest(shape=shape):
    self.run_case(['uninstall_xray','has_xray_residue','xray_pids','stop_xray_processes'], 'SHAPE='+shape+'\n'+r'''
XRAY_CONFIG="$RUN/etc/config.json"
mkdir -p "$RUN/system" "$RUN/etc"
case "$SHAPE" in
 none) rmdir "$RUN/etc";;
 complete) touch "$XRAY_BIN" "$XRAY_CONFIG" "$RUN/system/"{xray.service,xray@.service,logrotate@.timer,logrotate@.service}
           mkdir "$RUN/system/"{xray.service.d,xray@.service.d};;
 binary) printf CORE > "$XRAY_BIN";;
 config) printf '{}' > "$XRAY_CONFIG";;
 main) printf UNIT > "$RUN/system/xray.service";;
 template) printf TEMPLATE > "$RUN/system/xray@.service";;
 dropin) mkdir "$RUN/system/xray.service.d"; printf CUSTOM > "$RUN/system/xray.service.d/custom.conf";;
 dangling) ln -s missing "$XRAY_BIN";;
esac
systemctl() { case "$*" in *ActiveState*) printf 'ActiveState=inactive\n';; *) :;; esac; }
pgrep() { return 1; }; read() { confirm=y; }
run_official_installer() { [[ "$SHAPE" = complete && "$*" = remove ]] || exit 99; touch removed; }
uninstall_xray || exit 81
if [[ "$SHAPE" = complete ]]; then
 [[ -e removed && -e system/logrotate@.service && -e system/logrotate@.timer && ! -d etc ]]
fi
[[ ! -e "$XRAY_BIN" && ! -L "$XRAY_BIN" && ! -e "$RUN/system/xray.service" && ! -e "$RUN/system/xray@.service" && ! -e "$RUN/system/xray.service.d" ]] || exit 82
if [[ "$SHAPE" = none ]]; then [[ -f "$0" ]]; else [[ ! -e "$0" ]]; fi
''')
 def test_enablement_query_failures_reject_before_writes(self):
  self.run_case(['install_selected','update_xray','begin_install_snapshot'],r'''
mkdir -p "$RUN/system"; printf UNIT > "$RUN/system/xray.service"
printf CORE > "$XRAY_BIN"; chmod +x "$XRAY_BIN"; printf '{}' > "$XRAY_CONFIG"
for reply in UnitFileState=disabled UnitFileState=bad ''; do
 systemctl() { case "$*" in *ActiveState*) printf 'ActiveState=inactive\n';; *UnitFileState*) printf '%s\n' "$reply"; return 17;; esac; }
 run_official_installer() { touch mutated; }
 if install_selected 443 uuid encryption; then exit 81; fi
 if update_xray 26.11.9; then exit 82; fi
 [[ ! -e mutated && -z "$INSTALL_ROLLBACK_DIR" ]] || exit 83
done
''')
if __name__=='__main__':unittest.main(verbosity=2)

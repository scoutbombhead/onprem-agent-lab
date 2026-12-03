#!/usr/bin/env bash
# Check that the dev VM is set up as intended. Run on the VM as user "dev":
#   bash infra/dev-vm/check.sh
# Prints one line per check and exits non-zero if any check fails.

set -u
fails=0

check() {
  local name="$1"; shift
  if "$@" >/dev/null 2>&1; then
    printf "  ok    %s\n" "$name"
  else
    printf "  FAIL  %s\n" "$name"
    fails=$((fails + 1))
  fi
}

sshd_has() { sudo sshd -T 2>/dev/null | grep -qi "^$1$"; }

echo "System"
check "Ubuntu 24.04"                  grep -q 'VERSION_ID="24.04"' /etc/os-release
check "cloud-init finished"           cloud-init status --wait
check "swap active"                   test "$(swapon --noheadings | wc -l)" -ge 1

echo "SSH"
check "root login disabled"           sshd_has "permitrootlogin no"
check "password login disabled"       sshd_has "passwordauthentication no"
check "only user dev allowed"         sshd_has "allowusers dev"

echo "Firewall"
check "ufw active"                    sh -c 'sudo ufw status | grep -q "Status: active"'
check "ufw default deny incoming"     sh -c 'sudo ufw status verbose | grep -q "deny (incoming)"'
check "fail2ban running"              systemctl is-active --quiet fail2ban

echo "Docker"
check "docker running"                systemctl is-active --quiet docker
check "dev can use docker"            docker info
check "compose plugin"                docker compose version
check "no ports published publicly"   sh -c '! docker ps --format "{{.Ports}}" | grep -q "0.0.0.0:"'

echo "Tools"
check "python 3.12"                   sh -c 'python3 --version | grep -q "3.12"'
check "git"                           git --version

echo
echo "Versions (record these in the devlog):"
echo "  $(lsb_release -ds 2>/dev/null)"
echo "  $(docker --version 2>/dev/null)"
echo "  $(docker compose version 2>/dev/null)"
echo "  $(python3 --version 2>/dev/null)"

if [ "$fails" -gt 0 ]; then
  echo; echo "$fails check(s) failed"; exit 1
fi
echo; echo "all checks passed"

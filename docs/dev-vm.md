# Dev VM setup

How to set up the cloud VM that runs the Docker stack (Odoo, Postgres, later Qdrant,
Keycloak, Langfuse) during development. The laptop keeps the editor and git; the VM
runs Docker and Claude Code. Background: section 8 of `project-context.md`.

Time needed: about 30 minutes, most of it waiting for the server to finish setting up.

## What you get

- Ubuntu 24.04 LTS (comes with Python 3.12, the project's version)
- user `dev` with SSH key login only; root login and passwords disabled
- firewall: only SSH reachable from the internet, inside the VM (ufw) and outside it
  (AWS security group or Hetzner cloud firewall)
- Docker Engine and the Compose plugin, fail2ban, 4 GB swap, Docker log rotation

All of this is applied automatically on first boot by
[`infra/dev-vm/cloud-init.yaml`](../infra/dev-vm/cloud-init.yaml), so a broken VM can be
deleted and rebuilt in minutes.

## Choosing a server

The same cloud-init file works on both options below; only the console steps differ.

| | **A. AWS free plan (now)** | **B. Hetzner Cloud (later)** |
| --- | --- | --- |
| When | Step 3 and early Phase 1, while free-plan credits last | When the free plan ends or Phase 1 needs 16 GB |
| Server | EC2 `m7i-flex.large`: 2 vCPU, 8 GB (largest general-purpose type on free plan accounts) | Cost-Optimized `CX43`: 8 vCPU, 16 GB (fallback `CX33`, 8 GB) |
| Location | `eu-central-1` (Frankfurt) | Falkenstein or Nuremberg |
| Image | Ubuntu Server 24.04 LTS, x86 | Ubuntu 24.04 |
| Cost | Paid from free-plan credits; a free plan account cannot spend beyond them | ≈ €19.60/month incl. VAT (Dec 2026), billed hourly, no contract |
| Stopped server | **Compute not billed** when stopped (disk still is) | **Billed even when powered off**: delete it instead |
| Firewall | Security group | Cloud firewall |

Ubuntu 24.04 includes Python 3.12, the project's version. Backups stay off on both:
everything lives in the repo and is regenerated from code. Check prices in the order
form before buying; they changed several times in 2026.

When the AWS free plan ends (six months after the account was opened, or when the
credits run out), AWS removes its resources unless the account is upgraded. **Don't
upgrade**: move to option B instead. Nothing is lost, because all data is regenerated
from code.

## 1. Create an SSH key on the laptop

In PowerShell:

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\onprem_dev_ed25519 -C "onprem-agent-lab dev VM"
```

Set a passphrase when asked. Then let the Windows SSH agent remember it, so you type
it only once per login (run PowerShell **as administrator** for the first two lines):

```powershell
Get-Service ssh-agent | Set-Service -StartupType Automatic
```

```powershell
Start-Service ssh-agent
```

```powershell
ssh-add $HOME\.ssh\onprem_dev_ed25519
```

Show the public key, which you'll paste into the provider console in the next step:

```powershell
Get-Content $HOME\.ssh\onprem_dev_ed25519.pub
```

Only the `.pub` file ever leaves the laptop. The private key stays in `.ssh`.

## 2A. Create the server on AWS (free plan)

### Quick route: the script

[`infra/dev-vm/aws.ps1`](../infra/dev-vm/aws.ps1) does everything below from the
command line, as the IAM user `onprem-dev` (CLI profile `onprem-dev`, region Frankfurt;
log in with `aws login --remote --profile onprem-dev` in a private window, choosing
"IAM user"). Windows blocks scripts by default, so each call allows it for that one run only:

```powershell
powershell -ExecutionPolicy Bypass -File infra\dev-vm\aws.ps1 plan
```

| Command | What it does |
| --- | --- |
| `plan` | Shows what `up` would create and runs an EC2 dry run (permissions, instance type). Changes nothing |
| `up` | Imports the SSH key, creates the SSH-only security group, launches the instance with `cloud-init.yaml` as user data (IMDSv2 required, 30 GB gp3) and writes the `onprem-dev` entry in `~/.ssh/config` |
| `start` | Starts the instance and updates its new IP in `~/.ssh/config` |
| `stop` | Stops the instance: compute billing stops, the disk is kept |
| `status` | State, type, IP, launch time |
| `destroy` | Terminates the instance and deletes its security group, key pair and SSH config entry (asks first) |

The SSH config entry uses `HostKeyAlias`, so the changing IP doesn't trigger host-key
warnings. With the script, skip the manual steps below and the SSH config in step 3.
Still do step 1 (SSH key) first and set the budget alert (item 2 below) in the console.

### Manual route: the console

In the AWS console, switch the region (top right) to **Europe (Frankfurt) eu-central-1**.

1. **Billing → Free plan:** note the remaining credits and the date the free plan ends.
2. **Billing → Budgets:** create a cost budget (e.g. USD 20/month) with an email alert.
   It's a safety net, and it may count towards the extra free-plan credits.
3. **EC2 → Key pairs → Import key pair:** name `onprem-dev`, paste the public key from
   step 1. (Importing keeps the private key on the laptop; letting AWS generate a key
   would mean downloading a private key file.)
4. **EC2 → Instances → Launch instance:**
   - name: `onprem-dev`
   - image: **Ubuntu Server 24.04 LTS**, architecture **64-bit (x86)**
   - instance type: **m7i-flex.large** (shown as free tier eligible)
   - key pair: `onprem-dev`
   - network settings: auto-assign public IP **enabled**; create a security group that
     allows **SSH (port 22) only**. Leave "Allow HTTP/HTTPS" unticked. Source "Anywhere"
     is acceptable because login is key-only and fail2ban blocks repeated attempts;
     "My IP" is stricter, but your home IP changes regularly and you'd have to update it.
   - storage: **30 GB gp3**
   - **Advanced details → User data:** paste the whole content of
     `infra/dev-vm/cloud-init.yaml`
5. Launch, wait until the instance shows *Running*, and copy its **Public IPv4 address**.

**After each session: Instance state → Stop instance.** Compute billing stops; the disk
is kept. When you start it again it gets a **new public IP**: update `HostName` in your
SSH config (step 3). A fixed Elastic IP would avoid that, but it costs extra while
allocated, so it isn't worth it here.

## 2B. Create the server on Hetzner

These steps are for Hetzner Cloud; other providers have the same settings under
different names.

1. Create a project, e.g. `onprem-agent-lab`.
2. **Security → SSH keys:** add the public key from step 1.
3. **Firewalls:** create a firewall with one inbound rule: TCP port 22 from any source.
   No other inbound rules. (This is the outer firewall; it still applies even if
   something inside the VM opens a port by mistake.)
4. **Servers → Add server** with the settings from the table above:
   - select your SSH key
   - attach the firewall
   - **Cloud config:** paste the whole content of `infra/dev-vm/cloud-init.yaml`
   - name: `onprem-dev`
5. Set any spending limit or billing alert the provider offers.
6. Note the server's public IPv4 address.

## 3. Connect from the laptop

Add this to `$HOME\.ssh\config` (create the file if it doesn't exist), with your server's IP:

```
Host onprem-dev
    HostName 203.0.113.10
    User dev
    IdentityFile ~/.ssh/onprem_dev_ed25519
    IdentitiesOnly yes
    ServerAliveInterval 60
    # Tunnels to services on the VM (open http://localhost:<port> on the laptop)
    LocalForward 8069 localhost:8069
```

Wait 3–5 minutes after creating the server (cloud-init installs packages), then:

```powershell
ssh onprem-dev
```

Quick security checks from the laptop. All must be **refused**:

```powershell
ssh -o IdentitiesOnly=yes -o PreferredAuthentications=password dev@203.0.113.10
```

```powershell
ssh -i $HOME\.ssh\onprem_dev_ed25519 root@203.0.113.10
```

On AWS also check the image's default user, which must be refused too (only `dev` may log in):

```powershell
ssh -i $HOME\.ssh\onprem_dev_ed25519 ubuntu@203.0.113.10
```

## 4. Give the VM its own GitHub key

On the VM, create a separate key for GitHub rather than copying the laptop's key or
using agent forwarding. If the VM is ever compromised, you delete one key on GitHub
and nothing else is exposed.

```bash
ssh-keygen -t ed25519 -C "onprem-dev VM" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```

Add the printed key on GitHub under **Settings → SSH and GPG keys**, then:

```bash
ssh -T git@github.com
git config --global user.name "scoutbombhead"
git config --global user.email "<your GitHub email>"
git clone git@github.com:scoutbombhead/onprem-agent-lab.git
cd onprem-agent-lab
```

## 5. Check the setup

```bash
bash infra/dev-vm/check.sh
```

Every line should say `ok`. Copy the printed versions into `docs/devlog.md`.

## 6. Work on the VM

- **VS Code:** install the *Remote - SSH* extension, run *Remote-SSH: Connect to Host*,
  choose `onprem-dev`, open `~/onprem-agent-lab`.
- **Claude Code:** install it on the VM following the official installation docs, start
  it inside the repo and log in. It can then run Docker directly.
- **Secrets:** create `.env` on the VM only (`chmod 600 .env`). It is git-ignored and
  never committed.

## Rules while using the VM

- **Never publish a service port to the internet.** In Compose files, always bind to
  localhost: `"127.0.0.1:8069:8069"`, never `"8069:8069"`. Docker writes its own firewall
  rules and bypasses ufw for published ports; the localhost binding and the outer cloud
  firewall are what keep services private. `check.sh` fails if a container listens on
  `0.0.0.0`.
- Reach services through SSH tunnels: add a `LocalForward` line per service to the
  laptop's SSH config.
- Only synthetic data on this VM. No real client data, ever.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `ssh onprem-dev` is refused right after creation | cloud-init is still running; wait a few minutes |
| `ssh onprem-dev` times out after restarting an AWS instance | The public IP changed; copy the new one into `HostName` |
| `Permission denied (publickey)` for `dev` | The key copy in cloud-init failed. Read the boot log without logging in (AWS: *Actions → Monitor and troubleshoot → Get system log*; Hetzner: web console), then delete and relaunch |
| Setup seems incomplete | On the VM: `cloud-init status --long` and `less /var/log/cloud-init-output.log` |
| Locked out of SSH | Use the provider's web console (reset the root password there), fix, or delete and rebuild |
| Out of memory | `docker stats` to see which container; stop services you aren't using |

This is the first post in a series on running real software on real servers: the part of engineering that decides whether your code is reachable, safe, and still alive at 3 a.m. The series follows the shape of a production deployment, from a blank virtual machine to a monitored, automatically deployed service.

Today's topic is **the foundation**: what a Linux server actually is, how users and permissions work, how to provision a machine, how to lock down SSH, and how to put a firewall in front of everything. Nothing later in the series is safe if this layer is wrong, so we will go slowly and explain the *why* behind every command.

All examples assume Debian or Ubuntu (the most common choice for a first server) and a root or `sudo` shell. Commands that change security settings are marked so you do not run them blindly, because **the most common way to lose a server is to lock yourself out of it**.

## 1. What a server actually is

A server is not special hardware. It is an ordinary computer running an operating system whose job is to run programs for other computers, continuously, without a person sitting at it. On Linux, that system has four layers worth separating in your head:

| Layer | What it is | Example |
|---|---|---|
| **Hardware (or virtual hardware)** | CPU, RAM, disk, network card; in the cloud, virtual versions of each | A 2-vCPU, 4 GB cloud instance |
| **Kernel** | The one program with full access to hardware; it schedules processes, manages memory, drives devices, enforces permissions | `linux 6.x` |
| **Userspace** | Everything else: shells, services, libraries, your application | `bash`, `nginx`, `python` |
| **Services (daemons)** | Long-running userspace programs that wait for work | `sshd`, `cron`, `postgres` |

The kernel boundary matters for security. A normal program cannot touch hardware or other programs' memory directly. It asks the kernel through **system calls** (`open`, `read`, `write`, `fork`, `execve`, `socket`...), and the kernel checks whether the caller is *allowed*. Almost all of system administration is configuring who is allowed to do what.

### The boot sequence

When the machine starts, a chain of programs hands control forward until your services are running. Knowing the chain tells you where to look when a server will not come up.

```mermaid
flowchart LR
    FW["Firmware (UEFI/BIOS) runs self-tests and finds a boot device"] --> BL["Bootloader (GRUB) loads the kernel and initial RAM disk"]
    BL --> K["Kernel starts, mounts the root filesystem, starts PID 1"]
    K --> INIT["PID 1: systemd starts units in dependency order"]
    INIT --> NET["Network up, filesystems mounted"]
    NET --> SVC["Services start: sshd, cron, your app"]
    SVC --> READY["Server is reachable"]
```

On modern distributions PID 1 is **systemd**, the init system and service manager. You will meet it constantly: `systemctl status sshd` shows a service, `journalctl -u sshd` shows its logs. Cloud images also run **cloud-init** early in boot, which reads instructions from the provider (your SSH key, a hostname, a setup script) and applies them. That is how a brand-new VM already knows your key.

## 2. Everything is a file (and where files live)

A guiding idea of Unix: **resources are presented as files**. Regular data, directories, devices (`/dev/sda`), processes (`/proc/1234`), kernel settings (`/proc/sys`, `/sys`), and sockets all appear in one tree and are accessed through the same few calls. That is why the same tool (`cat`, `grep`, `ls`) works on a log, a device and a process.

The tree follows the **Filesystem Hierarchy Standard**:

```mermaid
flowchart TB
    R["/ (root)"] --> ETC["/etc: system-wide configuration (text files)"]
    R --> VAR["/var: data that changes: logs, caches, spools, databases"]
    R --> USR["/usr: installed programs and libraries (mostly read-only)"]
    R --> HOME["/home: users' personal files"]
    R --> OPT["/opt and /srv: add-on software and data served by this machine"]
    R --> TMP["/tmp: temporary files, cleared on reboot"]
    R --> PROC["/proc and /sys: live view of kernel and processes (not on disk)"]
    R --> DEV["/dev: device files"]
    R --> BOOT["/boot: kernel and bootloader files"]
```

Three habits come from this layout:

- **Configuration lives in `/etc`** as plain text. You can read it, diff it, version it and back it up.
- **Logs live in `/var/log`** (and in the systemd journal). When something fails, this is where you look first.
- **Never store important data in `/tmp`.**

Two filesystem ideas you will need later:

- **Inodes.** A filename is just a directory entry pointing to an *inode*, which holds the file's metadata (owner, permissions, size, timestamps) and the location of its data blocks. A **hard link** is a second name for the same inode; a **symbolic link** is a small file containing a path. Atomic deployments in a later post rely on swapping a symbolic link.
- **Mounts.** Disks and partitions are attached to the tree at mount points (`/`, `/boot`, `/var`). `df -h` shows space per mount and `df -i` shows inode usage; a disk can be "full" by running out of inodes while having free bytes.

## 3. Users, groups and permissions

### 3.1 Identities

Every process runs as a **user** (a numeric **UID**) and a set of **groups** (numeric **GIDs**). Names are conveniences defined in text files:

| File | Contents |
|---|---|
| `/etc/passwd` | One line per user: name, UID, primary GID, home, login shell (no passwords despite the name) |
| `/etc/shadow` | Password hashes, readable only by root |
| `/etc/group` | Group names and their members |

UID 0 is **root**, which bypasses nearly all permission checks. That is exactly why you should not use it day to day: every typo and every compromised program runs with the power to destroy the machine. Services get their own **unprivileged** users (`www-data`, `postgres`) so a compromised web server cannot read the database files.

### 3.2 Permission bits

Each file has an owner, a group and three sets of permission bits: for the **owner**, the **group** and **others**. Each set has **r**ead (4), **w**rite (2) and e**x**ecute (1):

```
-rwxr-x---  1  deploy  www-data  4096  app.py
 │└┬┘└┬┘└┬┘
 │ │  │  └── others: no access           (0)
 │ │  └───── group: read + execute       (5 = 4+1)
 │ └──────── owner: read + write + exec  (7 = 4+2+1)
 └────────── file type (- regular, d directory, l symlink)
```

That file is mode **750**. Read it as three digits, one per audience. For **directories**, the bits mean something slightly different: `r` lists names, `w` creates and removes entries, and `x` lets you *enter* and access things inside. A directory without `x` for you is a locked door even if you can read its listing.

```bash
chmod 750 app.py                 # set exact mode
chmod u+x,g-w script.sh          # symbolic form: add exec for owner, remove write for group
chown deploy:www-data app.py     # change owner and group
umask                            # default bits removed from new files (commonly 022 or 027)
```

Three special bits are worth knowing because they are both useful and dangerous:

- **setuid** on an executable makes it run as the *file's owner* (this is how `passwd` can edit `/etc/shadow`). A buggy setuid root program is a privilege-escalation hole.
- **setgid** on a directory makes new files inherit its group, which is handy for shared project folders.
- **sticky bit** on a directory (as on `/tmp`) lets users delete only their own files.

### 3.3 sudo and least privilege

`sudo` lets a permitted user run a single command as another user (usually root), logs it, and requires the user's own password. It is far better than logging in as root: access is auditable, per command and revocable.

Create an unprivileged administrator and stop using root:

```bash
adduser deploy                    # creates the user, home directory and asks for a password
usermod -aG sudo deploy           # grant sudo (Debian/Ubuntu: the 'sudo' group)
id deploy                         # verify: uid, gid and groups
```

Edit sudo rules only with `visudo`, which validates the syntax before saving (a broken sudoers file can lock everyone out of root). A narrow rule is better than a blanket one:

```
# /etc/sudoers.d/deploy  (edit with: visudo -f /etc/sudoers.d/deploy)
deploy ALL=(root) NOPASSWD: /bin/systemctl restart myapp, /bin/systemctl status myapp
```

The principle underneath is **least privilege**: every account and process should have exactly the access its job requires and no more.

## 4. Provisioning the machine

### 4.1 Choosing and creating a server

Decisions that are cheap now and costly to change later:

| Decision | Guidance |
|---|---|
| **Provider and region** | Pick a region near your users and any services you call. Latency is physics |
| **Size** | Start small and measure; vertical resizing is easy. RAM is usually the first limit for web stacks |
| **Image** | A current LTS release of a mainstream distribution gets security updates for years |
| **Storage** | Separate data volumes from the OS disk if you can: you can detach, snapshot and move them |
| **Networking** | Use the provider's cloud firewall as an *extra* layer, not a replacement for the host firewall |
| **Access** | Provide your **SSH public key** at creation so password login is never needed |

### 4.2 The first ten minutes

Log in as root once (the provider injected your key), and set the machine up before exposing anything:

```bash
# 1. Bring packages up to date. A fresh image can be months behind on security patches.
apt update && apt full-upgrade -y

# 2. Create your admin user (section 3.3), then copy your key to it
adduser deploy && usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy      # reuse the key the provider installed

# 3. Set the hostname and timezone (UTC is the least surprising choice for servers)
hostnamectl set-hostname web-1
timedatectl set-timezone UTC

# 4. Keep the clock right: logs, TLS certificates and distributed systems depend on it
apt install -y chrony && systemctl enable --now chrony

# 5. Install unattended security updates
apt install -y unattended-upgrades && dpkg-reconfigure --priority=low unattended-upgrades
```

A word on step 5. **Patching is the highest-return security practice there is**: most compromises exploit a known, already-fixed vulnerability. Unattended security upgrades apply fixes for you; check `/var/log/unattended-upgrades/` and schedule reboots when a kernel update needs one (`needrestart` tells you which services are stale).

Before you leave this session, **open a second terminal and confirm you can log in as `deploy` with `sudo`**. Only then continue. This is the habit that prevents lockouts.

## 5. SSH: the front door

**SSH** (Secure Shell) is how you administer a server remotely. It gives you an encrypted channel, authentication of both sides, and a remote shell, file copy (`scp`, `sftp`) and port forwarding. Because it is exposed to the whole internet, it is the first thing attackers probe, and the first thing to harden.

### 5.1 How an SSH login works

```mermaid
sequenceDiagram
    participant C as Client (your laptop)
    participant S as Server (sshd)
    C->>S: Connect, negotiate protocol and algorithms
    S->>C: Host public key and key-exchange data
    Note over C: Client checks the host key against ~/.ssh/known_hosts
    C->>S: Key exchange completes, both derive a session key
    Note over C,S: From here on, traffic is encrypted and integrity-protected
    C->>S: "I am deploy. Here is my public key"
    S->>C: Challenge (random data, bound to the session)
    C->>S: Signature made with the private key
    Note over S: Server checks the signature against ~/.ssh/authorized_keys
    S->>C: Authenticated, start the shell
```

Two separate trust questions are answered here, and people confuse them:

1. **Is this really my server?** The server proves its identity with its **host key**. The client pins it in `~/.ssh/known_hosts` on first contact (*trust on first use*). If the key ever changes unexpectedly, SSH warns loudly. Do not ignore that warning; it may be a man-in-the-middle. Verify the fingerprint through a second channel (the cloud console) on first connection.
2. **Is this really me?** You prove your identity with a **private key** that never leaves your machine. The server holds only the matching **public key**. Nothing secret crosses the network, unlike a password.

### 5.2 Keys instead of passwords

Passwords on an internet-facing SSH port are a liability: bots try millions of guesses, and people reuse and choose weak ones. Public-key authentication replaces them with something unguessable.

```bash
# On your laptop: create a modern key pair, protected by a passphrase
ssh-keygen -t ed25519 -C "you@laptop"

# Install the public half on the server
ssh-copy-id deploy@your.server.ip

# Test BEFORE changing anything else
ssh deploy@your.server.ip
```

The private key (`~/.ssh/id_ed25519`) must stay private (mode 600) and should have a **passphrase**, so a stolen laptop does not mean a stolen server. `ssh-agent` caches the unlocked key so you type the passphrase once per session. On the server the permissions matter, and `sshd` will refuse keys if they are too open:

```bash
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
```

### 5.3 Hardening sshd

The server's configuration is `/etc/ssh/sshd_config` (drop-in files live in `/etc/ssh/sshd_config.d/`). A sensible hardened baseline:

```
# /etc/ssh/sshd_config.d/10-hardening.conf
PermitRootLogin no               # nobody logs in as root directly
PasswordAuthentication no        # keys only
KbdInteractiveAuthentication no  # close the other password-like path
PubkeyAuthentication yes
AllowUsers deploy                # allow-list: only these accounts may log in
MaxAuthTries 3                   # few guesses per connection
LoginGraceTime 30                # unauthenticated connections time out quickly
X11Forwarding no                 # you almost certainly do not need it
ClientAliveInterval 300          # drop dead sessions after ~10 minutes of silence
ClientAliveCountMax 2
```

**Apply it safely.** This is the dangerous moment:

```bash
sshd -t                          # test the configuration for syntax errors (no output means OK)
systemctl reload ssh             # reload without dropping existing sessions
# KEEP your current session open. In a NEW terminal, confirm you can still log in:
ssh deploy@your.server.ip
```

Only close the original session once the new login works. Changing the SSH *port* (for example to 2222) reduces log noise from automated scans but is **not security**; a port scan finds it in seconds. Treat it as optional tidiness, never as a defence.

Convenient extras: `~/.ssh/config` on your laptop stores per-host settings, and `ProxyJump` lets you reach private servers *through* one hardened bastion host instead of exposing them all:

```
# ~/.ssh/config
Host web-1
    HostName 203.0.113.10
    User deploy
    IdentityFile ~/.ssh/id_ed25519

Host db-1
    HostName 10.0.0.5
    User deploy
    ProxyJump web-1          # connect to db-1 via web-1
```

## 6. The firewall: default deny

A **firewall** inspects network packets and decides whether to accept, reject or drop them. The right default for a server is **deny everything inbound, then allow exactly what you serve**. A service you forgot about (a debug port, a database bound to all interfaces) is a hole; a default-deny firewall turns forgotten services into closed doors.

```mermaid
flowchart LR
    NET["Packet arrives from the internet"] --> EST{"Part of an established connection?"}
    EST -- yes --> ACC["Accept"]
    EST -- no --> RULES{"Matches an allow rule?<br/>(e.g. TCP 22, 80, 443)"}
    RULES -- yes --> ACC
    RULES -- no --> DROP["Drop (default deny)"]
```

On Debian and Ubuntu, `ufw` ("uncomplicated firewall") is a friendly front end for the kernel's packet filter (`nftables`/`iptables` underneath):

```bash
ufw default deny incoming        # block everything inbound by default
ufw default allow outgoing       # let the server make outbound requests
ufw allow OpenSSH                # allow TCP 22 FIRST, or you will lock yourself out
ufw allow 80/tcp                 # HTTP, when you run a web server
ufw allow 443/tcp                # HTTPS
ufw limit OpenSSH                # rate-limit SSH: blocks IPs that open too many connections
ufw enable
ufw status verbose               # verify
```

Order matters: **allow SSH before you enable the firewall.** Two refinements:

- **Restrict by source** when you can: `ufw allow from 203.0.113.0/24 to any port 22` limits SSH to your office or VPN range.
- **Audit what is listening.** The firewall is only half the story; also know which programs are actually bound to which addresses:

```bash
ss -tulpn                        # TCP/UDP listening sockets and the process for each
```

Anything listening on `0.0.0.0` (all interfaces) that is not meant to be public (a database, a cache, an admin UI) should be bound to `127.0.0.1` or a private interface instead. The firewall is your second line; correct binding is the first.

**fail2ban** adds a reactive layer: it watches logs for repeated failures and temporarily bans the offending IP in the firewall.

```ini
# /etc/fail2ban/jail.local
[sshd]
enabled  = true
maxretry = 5
findtime = 10m
bantime  = 1h
```

With key-only SSH, brute force cannot succeed anyway, so fail2ban mainly cuts log noise and protects other services (web logins, mail). It is cheap defence in depth, not a substitute for the controls above.

## 7. Defence in depth

No single control is enough, so you stack independent ones. If one fails, another still stands.

```mermaid
flowchart TB
    A["Provider firewall: only expected ports reach the VM"] --> B["Host firewall (ufw): default deny"]
    B --> C["sshd: keys only, no root, allow-list of users"]
    C --> D["Accounts: unprivileged users, sudo with audit trail"]
    D --> E["Patching: unattended security updates"]
    E --> F["Services: bound to localhost unless public, run as their own users"]
    F --> G["Detection: logs, fail2ban, alerts"]
```

A useful way to think about it is a **threat model**: who might attack, what do they want, and how would they get it? For a public server the realistic attackers are automated scanners, which probe SSH and well-known web paths constantly, so an unprotected machine tends to see login attempts within minutes of going online. They are not targeting *you*; they are trying everything, everywhere. The controls above defeat that class of attacker. Targeted attackers need more, and that is what later posts (TLS, web-layer hardening, CI scanning, monitoring) add.

## 8. Verify, do not assume

After hardening, **test the result as an attacker would**:

```bash
sshd -T | grep -E 'permitrootlogin|passwordauthentication|allowusers'   # the settings actually in effect
ufw status verbose                                                        # firewall rules
ss -tulpn                                                                 # what is listening
last -a | head                                                            # recent logins
journalctl -u ssh --since "1 hour ago" | grep -i 'failed\|invalid'        # failed attempts
```

And from **another machine**, scan from the outside: `nmap -Pn your.server.ip` should show only the ports you intended. A tool like **Lynis** (`apt install lynis && lynis audit system`) produces a hardening report with concrete suggestions. If the scan from outside disagrees with what you believe, believe the scan.

## 9. Make it repeatable

Typing commands into one server is how you build a **snowflake**: a machine nobody can reproduce. Two habits fix this:

1. **Script it.** Even a short shell script in version control documents exactly how the server was built.
2. **Use configuration management or cloud-init.** A declarative description says what state you want, and the tool makes it so, *idempotently* (running it twice changes nothing the second time).

```yaml
#cloud-config
# Applied by cloud-init at first boot
package_update: true
package_upgrade: true
users:
  - name: deploy
    groups: [sudo]
    shell: /bin/bash
    ssh_authorized_keys:
      - ssh-ed25519 AAAA... you@laptop
write_files:
  - path: /etc/ssh/sshd_config.d/10-hardening.conf
    content: |
      PermitRootLogin no
      PasswordAuthentication no
      AllowUsers deploy
runcmd:
  - ufw default deny incoming
  - ufw allow OpenSSH
  - ufw --force enable
  - systemctl reload ssh
```

The same server built from this file is identical every time, and you can review it in a pull request. Tools like Ansible, Terraform (for the infrastructure itself) and NixOS take the idea further and are covered later in the series.

## 10. When things go wrong: recovering from a lockout

You will eventually lock yourself out. Know the way back in before you need it:

```mermaid
flowchart TD
    A["Cannot SSH in"] --> B{"Does the host respond at all? (ping, provider console)"}
    B -- no --> C["Check provider status, instance state and cloud firewall"]
    B -- yes --> D{"Port 22 reachable? (nc -vz host 22)"}
    D -- no --> E["Firewall or sshd not listening: use the provider's web console"]
    D -- yes --> F{"Authentication failing?"}
    F -- yes --> G["Wrong key or user? Check -v output, permissions on ~/.ssh, AllowUsers"]
    F -- no --> H["Read the server log: journalctl -u ssh"]
    E --> I["Fix via console: ufw allow OpenSSH, systemctl restart ssh"]
```

Practical rules: **`ssh -v` (and `-vv`) shows exactly where authentication fails**; the cloud **web console** gives you a login path that does not depend on SSH or the network firewall (set a local password on `deploy` for console use, or use the provider's rescue mode); and **snapshot the machine before risky changes**, so the worst case is a rollback and not a rebuild.

## 11. A checklist for a new server

1. Patch: `apt full-upgrade`, enable unattended security updates.
2. Create an unprivileged admin user; grant `sudo`; stop using root.
3. SSH keys only; `PermitRootLogin no`; `AllowUsers`; verify in a second session.
4. Firewall: default deny incoming; allow only SSH and what you serve; allow SSH *before* enabling.
5. Audit listening ports with `ss -tulpn`; bind private services to localhost.
6. Set hostname, timezone and time sync.
7. Install fail2ban (optional but cheap).
8. Verify from outside with `nmap`; run a Lynis audit.
9. Capture the setup as a script or cloud-init file in version control.
10. Snapshot the clean, hardened server.

## What comes next

Next in the series: **running the application**. We will deploy a real stack onto this hardened server, covering memory and swap, process managers (systemd and Supervisor), WSGI servers such as Gunicorn, and how to keep services alive and observable. Later parts cover data and backups, DNS and TLS, automated zero-downtime deployments with CI/CD, and monitoring.

## Sources and further reading

- Imad Saddik, *Full Stack Deployment Handbook* (module 1, the foundation): <https://github.com/ImadSaddik/FullStackDeploymentHandbook>
- Evi Nemeth, Garth Snyder, Trent Hein, Ben Whaley, Dan Mackin, *UNIX and Linux System Administration Handbook* (5th ed.)
- `man sshd_config`, `man ssh-keygen`, `man ufw`, `man sudoers`, and the Filesystem Hierarchy Standard.

## Quiz

```quiz
{"q": "Why should you avoid using the root account for everyday administration?", "options": ["Root cannot run network commands", "Root bypasses nearly all permission checks, so every mistake or compromise has full power, and its actions are not individually attributable", "Root is slower", "Root cannot use SSH keys"], "answer": 1, "why": "Least privilege: use an unprivileged user and sudo, which logs each privileged command and can be limited to specific commands."}
```

```quiz
{"q": "A file has mode 750. What can 'others' (users who are neither owner nor in the group) do?", "options": ["Read and execute", "Read only", "Nothing", "Write only"], "answer": 2, "why": "Mode 750 is owner 7 (rwx), group 5 (r-x), others 0 (no access)."}
```

```quiz
{"q": "What does the 'x' permission mean on a directory?", "options": ["You can list its filenames", "You can enter it and access entries inside by name", "You can delete it", "It is executable code"], "answer": 1, "why": "On directories, r lists names, w creates and removes entries, and x allows traversal. Without x you cannot get to the files inside even if you can see their names."}
```

```quiz
{"q": "During SSH login, what does the host key verify?", "options": ["That your password is correct", "That the server is really the machine you meant to reach", "That your private key is strong", "That your laptop is patched"], "answer": 1, "why": "The host key authenticates the server to you (checked against known_hosts). Your private key separately authenticates you to the server."}
```

```quiz
{"q": "You edited sshd_config to disable password login. What is the safest way to apply it?", "options": ["Restart sshd and close your session to test", "Run sshd -t, reload, and confirm a NEW session can log in before closing the old one", "Reboot the server", "Disable the firewall first"], "answer": 1, "why": "Validating the config and testing in a second session before closing the first prevents the most common self-inflicted lockout."}
```

```quiz
{"q": "Why is changing SSH from port 22 to another port NOT a real security control?", "options": ["Other ports cannot carry SSH", "A port scan finds the new port in seconds; it only reduces log noise from naive bots", "It breaks key authentication", "It disables the firewall"], "answer": 1, "why": "Security through obscurity does not stop a scanner. Key-only authentication, an allow-list and a firewall do the real work."}
```

```quiz
{"q": "What is the correct firewall default for a server?", "options": ["Allow all inbound, block outbound", "Deny all inbound, then allow only the ports you intentionally serve", "Allow all traffic and rely on fail2ban", "Block everything including SSH"], "answer": 1, "why": "Default deny means forgotten or misconfigured services are not reachable. Allow SSH before enabling the firewall."}
```

```quiz
{"q": "`ss -tulpn` shows a database listening on 0.0.0.0:5432 that should be private. What is the best fix?", "options": ["Ignore it, the firewall will handle it", "Bind it to 127.0.0.1 or a private interface (and keep the firewall rule too)", "Change its port to 5433", "Run it as root"], "answer": 1, "why": "Correct binding is the first line of defence and the firewall is the second. Layers should not depend on each other being perfect."}
```

```quiz
{"q": "Which statement about fail2ban is accurate?", "options": ["It replaces the need for SSH keys", "It temporarily bans IPs that repeatedly fail authentication, adding a reactive layer and cutting log noise", "It encrypts SSH traffic", "It patches the kernel"], "answer": 1, "why": "With key-only SSH, brute force cannot succeed anyway; fail2ban is cheap defence in depth and also protects other services."}
```

```quiz
{"q": "What does idempotent mean for server configuration?", "options": ["It runs only once ever", "Applying it repeatedly leaves the system in the same desired state with no extra changes", "It is fast", "It needs root"], "answer": 1, "why": "Idempotent tools (cloud-init modules, Ansible, Nix) converge to a declared state, so rerunning is safe and the result is reproducible."}
```

```quiz
{"q": "Which is the highest-return security practice listed in this post?", "options": ["Hiding the server's IP address", "Keeping packages patched (unattended security updates)", "Using a long hostname", "Disabling logging"], "answer": 1, "why": "Most compromises exploit known vulnerabilities that already have fixes. Automatic security updates close that window."}
```

```quiz
{"q": "You cannot SSH into your server and port 22 is closed from outside. What gives you a way in that does not depend on SSH?", "options": ["Wait and retry", "The cloud provider's web console or rescue mode", "Delete the firewall from your laptop", "Use telnet"], "answer": 1, "why": "Out-of-band console access is the recovery path for firewall or sshd mistakes. Set it up and test it before you need it."}
```

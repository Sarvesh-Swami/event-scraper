# Deploying to AWS EC2 (events.sarveshh.me)

The app runs on one EC2 instance (Amazon Linux 2023, Sydney `ap-southeast-2`) behind
Caddy, which provides HTTPS. The site is public (no login). Every push to `main` runs the tests and,
if they pass, deploys automatically through `.github/workflows/deploy.yml`.

```
browser ──HTTPS──> Caddy :443 ──> uvicorn 127.0.0.1:8000 (systemd: event-scraper)
GitHub push ──> Actions: pytest ──> SSH to server: git reset to origin/main, pip install, restart, health check
```

| Item | Value |
|---|---|
| URL | https://events.sarveshh.me |
| Elastic IP | 15.135.1.30 |
| SSH user | `ec2-user` |
| App folder | `/home/ec2-user/event-scraper` |
| Secrets (Kaggle etc.) | `/etc/event-scraper.env` (on the server only) |
| DNS | Namecheap → Advanced DNS → A record `events` → 15.135.1.30 |

## One-time setup

### 1. AWS
- EC2 instance, security group inbound **22, 80, 443** from `0.0.0.0/0`.
  Port 22 must stay open to the internet because GitHub Actions connects from changing IPs.
- Elastic IP associated with the instance.

### 2. Install the app (EC2 → Connect → EC2 Instance Connect, user `ec2-user`)
```bash
sudo dnf update -y
sudo dnf install -y python3.11 python3.11-pip git

sudo dd if=/dev/zero of=/swapfile bs=1M count=2048
sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

cd ~
git clone https://github.com/Sarvesh-Swami/event-scraper.git
cd event-scraper
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 3. Run it as a service
```bash
sudo tee /etc/event-scraper.env > /dev/null <<'EOF'
KAGGLE_USERNAME=
KAGGLE_KEY=
EOF
sudo chmod 600 /etc/event-scraper.env

sudo cp ~/event-scraper/deploy/event-scraper.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now event-scraper
curl -s http://127.0.0.1:8000/api/health
```

### 4. Caddy (HTTPS)
```bash
sudo curl -L "https://caddyserver.com/api/download?os=linux&arch=amd64" -o /usr/bin/caddy
sudo chmod +x /usr/bin/caddy
sudo groupadd --system caddy
sudo useradd --system --gid caddy --create-home --home-dir /var/lib/caddy --shell /usr/sbin/nologin caddy
sudo mkdir -p /etc/caddy
sudo cp ~/event-scraper/deploy/caddy.service /etc/systemd/system/
sudo cp ~/event-scraper/deploy/Caddyfile.example /etc/caddy/Caddyfile

sudo systemctl daemon-reload
sudo systemctl enable --now caddy
```

### 5. GitHub secrets (repo → Settings → Secrets and variables → Actions → New repository secret)

| Name | Value |
|---|---|
| `SSH_HOST` | `15.135.1.30` |
| `SSH_USER` | `ec2-user` |
| `SSH_KEY` | whole contents of the instance's `.pem` file, including the `-----BEGIN` / `-----END` lines |

## Day to day

- **Deploy:** push to `main`. Watch it under the repo's **Actions** tab.
  Re-run by hand: Actions → *Deploy to EC2* → **Run workflow**.
- **Don't edit code on the server.** Each deploy does `git reset --hard origin/main`, which
  discards local changes. `logs/`, `cache/` and `.venv/` are git-ignored and are kept.
- **Change secrets:** edit `/etc/event-scraper.env`, then `sudo systemctl restart event-scraper`.
- **Change the Caddy config:** edit `/etc/caddy/Caddyfile`, then `sudo systemctl reload caddy`.
  To put a login back, add a `basic_auth` block (see the Caddy docs) with a hash from `caddy hash-password`.

## Troubleshooting

| Problem | Check |
|---|---|
| Workflow fails at "Pull, install, restart" with `Permission denied (publickey)` | `SSH_KEY` is the wrong key or was pasted incompletely; `SSH_USER` must be `ec2-user` |
| Workflow fails with `Connection timed out` | Port 22 not open to `0.0.0.0/0`, or `SSH_HOST` is not the Elastic IP |
| Workflow fails at the health check | It prints the last log lines; also `sudo journalctl -u event-scraper -f` |
| Site down | `sudo systemctl status event-scraper caddy --no-pager` |
| No HTTPS certificate | `sudo journalctl -u caddy -f`; `nslookup events.sarveshh.me 8.8.8.8` must return 15.135.1.30 |
| App errors | `~/event-scraper/logs/scrapper.log` |

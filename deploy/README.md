# Deploying to the VPS (Ubuntu 26.04 LTS)

The layout: one domain, many apps. nginx owns ports 80/443 and hands each URL prefix to its own
app running on a private port.

```
https://bbsim.com/          -> /srv/bbsim/www (static landing page, for now)
https://bbsim.com/draft/    -> gunicorn on 127.0.0.1:5050  (this app)
https://bbsim.com/<next>/   -> gunicorn on 127.0.0.1:5051  (whatever comes next)
```

Files in this folder:

| File | Goes to |
|---|---|
| `bbsim.nginx` | `/etc/nginx/sites-available/bbsim` |
| `ultimatedraft.service` | `/etc/systemd/system/ultimatedraft.service` |
| `requirements-prod.txt` | installed into the server's venv (no eventlet / pygame) |

Replace `bbsim.com` everywhere with your real domain, and `eric` with the login name you want.

---

## 1. First login and basic hardening

Log in with the root password / key Hostinger gave you: `ssh root@<VPS_IP>`

```bash
apt update && apt full-upgrade -y
timedatectl set-timezone America/Chicago      # pick yours: timedatectl list-timezones
hostnamectl set-hostname bbsim

# your own admin user
adduser eric
usermod -aG sudo eric
```

**From your own computer** (not the server), copy your SSH key up:

```bash
ssh-copy-id eric@<VPS_IP>        # no key yet? run  ssh-keygen -t ed25519  first
```

Open a **second** terminal and confirm `ssh eric@<VPS_IP>` works and `sudo -v` works.
Only then lock SSH down (keep the first session open until you've tested again):

```bash
sudo tee /etc/ssh/sshd_config.d/99-hardening.conf >/dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
sudo systemctl restart ssh
```

Firewall, brute-force protection, automatic security updates:

```bash
sudo apt install -y ufw fail2ban unattended-upgrades
sudo ufw allow OpenSSH
sudo ufw allow 80,443/tcp
sudo ufw enable
sudo systemctl enable --now fail2ban
sudo dpkg-reconfigure -plow unattended-upgrades     # answer Yes
```

> Hostinger's hPanel also has a VPS firewall. If you turn that on too, allow 22, 80 and 443 there.

## 2. Software

```bash
sudo apt install -y nginx git python3-venv python3-pip certbot python3-certbot-nginx
```

## 3. App user and folders

The app runs as its own user with no login, so a bug in the app can't touch the rest of the box.

```bash
sudo adduser --system --group --home /srv/bbsim bbsim
sudo mkdir -p /srv/bbsim/apps /srv/bbsim/www
sudo chown -R bbsim:bbsim /srv/bbsim
```

## 4. Get the code

The folder **must** be named `ultimatedraft` (the repo root is the Python package).

```bash
sudo -u bbsim git clone https://github.com/airick10/ultimatedraft.git /srv/bbsim/apps/ultimatedraft
sudo -u bbsim python3 -m venv /srv/bbsim/apps/venv
sudo -u bbsim /srv/bbsim/apps/venv/bin/pip install -r /srv/bbsim/apps/ultimatedraft/deploy/requirements-prod.txt
```

Saved drafts land in `/srv/bbsim/apps/drafts/` (created automatically on the first draft).

## 5. Run it as a service

```bash
sudo cp /srv/bbsim/apps/ultimatedraft/deploy/ultimatedraft.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ultimatedraft
sudo systemctl status ultimatedraft          # should say active (running)
curl -s localhost:5050/ | head -5            # should print HTML
```

Logs: `journalctl -u ultimatedraft -f`

## 6. nginx

```bash
echo '<h1>bbsim.com</h1><p><a href="/draft/">Ultimate Draft</a></p>' | sudo -u bbsim tee /srv/bbsim/www/index.html
sudo cp /srv/bbsim/apps/ultimatedraft/deploy/bbsim.nginx /etc/nginx/sites-available/bbsim
sudo nano /etc/nginx/sites-available/bbsim        # set server_name to your domain
sudo ln -s /etc/nginx/sites-available/bbsim /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

Before DNS is ready you can already test with the IP: `http://<VPS_IP>/draft/`
(nginx falls back to this site since it's the only one).

## 7. DNS

At your registrar (Hostinger's hPanel if you bought it there), set:

| Type | Name | Value |
|---|---|---|
| A | `@` | `<VPS_IP>` |
| A | `www` | `<VPS_IP>` |
| AAAA | `@` and `www` | `<VPS IPv6>` (optional, if Hostinger gave you one) |

Check it from your computer: `nslookup bbsim.com` should return the VPS IP. Usually minutes,
occasionally a few hours.

## 8. HTTPS

```bash
sudo certbot --nginx -d bbsim.com -d www.bbsim.com    # choose "redirect" if it asks
sudo certbot renew --dry-run                          # confirms auto-renewal works
```

Done: `https://bbsim.com/draft/`

---

## Updating the app later

```bash
cd /srv/bbsim/apps/ultimatedraft
sudo -u bbsim git pull
sudo systemctl restart ultimatedraft
```

Restarting stops any draft that's mid-run (they're paused in memory); the saved files are fine,
so just hit Start/Resume again.

## Adding another app later

1. Clone it to `/srv/bbsim/apps/<name>`, give it its own venv and a service on the next port (5051...).
2. Wrap the app with `ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)` like `__init__.py` does here.
3. Copy the `location /draft/ { ... }` block in `bbsim.nginx`, change `/draft` and the port.
4. `sudo nginx -t && sudo systemctl reload nginx`

Or give it a subdomain (`sim.bbsim.com`) with its own `server { }` block instead: add an A record and
rerun certbot with the extra `-d`.

## Why one worker (`-w 1`)

The running drafts list and every browser's socket connection live in the app's memory. Two worker
processes would each have their own copy and drafts would act strangely. One worker with 100
threads is plenty for this.

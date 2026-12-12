# Cloud deployment guide — AWS EC2 (private demo)

This is an optional next step after local testing. AWS resources may incur charges. Use an account you own, set a budget alert, and terminate unused resources. No resources were created as part of this package.

1. Launch an Ubuntu EC2 instance with an SSH key you control. Restrict the security group's inbound SSH port 22 to your own current IP address. Do not open ports 8000 or 3306 publicly.
2. SSH in (`ssh -i /path/to/key.pem ubuntu@YOUR_EC2_HOST`). Install Docker using the distribution's supported package instructions and Git if needed. Clone your ResolveHub repository. `cd ResolveHub`.
3. Build: `sudo docker build -t resolvehub .`.
4. Create a private environment file outside the repository (e.g. `~/.resolvehub.env`, permissions 600). Set `DEMO_MODE=0`, `SESSION_SECRET` to a generated random value (`openssl rand -hex 32`), `ADMIN_PASSWORD` and `EMPLOYEE_PASSWORD` to different strong private passwords (12+ characters), `DATABASE_URL=sqlite:////data/resolvehub.db`, and `COOKIE_SECURE=0` for the local HTTP SSH tunnel only. Credentials seed the accounts on the first startup of a new database; changing these variables does not reset existing passwords. Never upload the file to GitHub.
5. Run `sudo docker volume create resolvehub-data` then:

```bash
sudo docker run -d --name resolvehub --restart unless-stopped \
  --env-file "$HOME/.resolvehub.env" \
  -v resolvehub-data:/data -p 127.0.0.1:8000:8000 resolvehub
```

6. On your Mac, establish a private tunnel:

```bash
ssh -i /path/to/key.pem -L 8000:127.0.0.1:8000 ubuntu@YOUR_EC2_HOST
```

Visit http://127.0.0.1:8000 and sign in using the credentials you configured. Verify `/health`, create a ticket, and confirm persistence after container restart. For a public production deployment, add HTTPS via a reverse proxy, secure cookies, managed database and backups, account lifecycle, rate limiting, monitoring and hardened operational configuration. This prototype is not production-ready.

7. When finished, stop or terminate the EC2 instance as appropriate, and delete unneeded storage and other billable resources. Never publish your SSH private key.

The Dockerfile includes the optional MySQL driver. To use MySQL on cloud, supply a private reachable MySQL URL and provision its database and app account separately; use TLS and network restrictions as appropriate. This guide defaults to a persistent SQLite volume to minimize setup complexity for a private demo.

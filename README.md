# Azure Hybrid Banking System | V3

A fictional bank with a browser interface, a Python gateway on Azure App Service and a SQLite database on an Ubuntu virtual machine (VM). The goal is to let a browser use the bank without exposing an inbound port on the VM.

**Start with [bank_app_v3.py](bank_app_v3.py).** This is the original V3 application. [v3_gateway.py](v3_gateway.py) is a new companion gateway tested locally. The diagram describes the intended Azure deployment. The live cloud connection has not been verified for this revision.

## What you can try

Sign in as a demo customer to view accounts, simulate deposits and withdrawals, manage beneficiaries, transfer funds, download statements and request loans. The administrator can manage customers, review loans, revoke sessions and inspect audit records.

## Architecture

```mermaid
flowchart TD
    B[Browser] -->|HTTPS| G
    subgraph Azure
        G[App Service · v3_gateway.py] --> R[Azure Relay]
    end
    subgraph Ubuntu VM
        M[Hybrid Connection Manager] -->|Loopback port 8090| A[bank_app_v3.py]
        A --> D[(bank.db)]
        A --> S[In-memory sessions]
    end
    M -->|Outbound connection| R
```

The manager initiates an outbound connection to Relay. Gateway requests travel back over that connection to the VM. The gateway forwards the login page, JavaScript, form submissions and authenticated API calls to a fixed backend. It preserves the authorization and client headers. Only the backend opens the database.

## Local quick start

Use Python 3.11 or newer. Local runs need only the standard library. On Windows use `python` in place of `python3`.

```bash
git clone https://github.com/sourabhk2003/azure-hybrid-banking-system.git
cd azure-hybrid-banking-system
python3 -m unittest -v
python3 bank_app_v3.py
```

Open [the bank](http://127.0.0.1:8090/). On first startup the app creates `bank.db` and writes randomized logins for customer, recipient and admin to `demo_credentials.txt` next to the script. Open that file privately. Never commit or share it. Reloading the page returns you to sign-in.

To try the gateway in a second terminal from the same directory, run one of these commands.

**Bash**
```bash
BANK_HOST=127.0.0.1 python3 v3_gateway.py
```

**PowerShell**
```powershell
$env:BANK_HOST = "127.0.0.1"
python v3_gateway.py
```

Visit [the gateway](http://127.0.0.1:8080/) and sign in there. Use fictional data only.

| Route on the gateway | What it checks |
| --- | --- |
| `GET /gateway-health` | Gateway process only |
| `GET /health` | Backend connectivity and a database query |
| `GET /` | V3 sign-in page |
| `GET /bank-client.js` | Browser client |
| `/api/*` | V3 requests subject to the backend's session and permission checks |

Stop the backend with Ctrl+C. The gateway health route should still work while the bank returns 503. Restarting the backend clears in-memory sessions.

## Database and backup

SQLite stores users, accounts, ledger entries, beneficiaries, loans and audit events in six tables. Balances are in paise. A fresh database receives three fictional users and three accounts. The application stores its database next to the running backend script. The gateway has no database.

To export an existing database, run this from the **actual backend directory** on Ubuntu with the SQLite command-line tool installed. Use a fresh backup filename. The read-only option prevents accidentally creating a new source database.

```bash
umask 077
sqlite3 -readonly bank.db ".backup 'bank-v3-backup.db'"
sqlite3 -readonly bank-v3-backup.db 'PRAGMA integrity_check;'
```

Expect `ok`. Keep the backup private. Do not replace an existing database with a blank copy. If an earlier deployment ran the backend on App Service itself, check that deployment's persistent storage and backups separately.

## Azure deployment

1. On Ubuntu, copy `bank_app_v3.py` and `bank-v3.service` to a private writable directory. The unit assumes `/home/bankadmin/bank-v3` and the account `bankadmin`. Adjust both paths if needed. Back up any existing data first. Only one application can listen on port 8090.
2. From that directory, install the service and verify the backend.

```bash
sudo install -m 644 bank-v3.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bank-v3
curl -i http://127.0.0.1:8090/health
```

3. Configure `bank-backend.internal` to resolve to `127.0.0.1` on the VM running the manager. Verify with `curl -i http://bank-backend.internal:8090/health`.
4. On a Linux Python App Service plan supporting [Hybrid Connections](https://learn.microsoft.com/azure/app-service/app-service-hybrid-connections), configure the endpoint `bank-backend.internal:8090`. Register the same connection in Hybrid Connection Manager on the VM. Keep the connection string private.
5. Enable HTTPS Only and set `SCM_DO_BUILD_DURING_DEPLOYMENT=true`. Use the startup command `gunicorn --bind 0.0.0.0:8000 --workers 1 --threads 4 v3_gateway:app`. Leave BANK_HOST and BANK_PORT at their defaults for this endpoint.
6. From the repository root in Bash, deploy only the two gateway files to a dedicated lab web app. Check your subscription and target before deployment. Azure resources may incur charges.

```bash
rg="YOUR_RESOURCE_GROUP"
app="YOUR_WEB_APP"
az account show --output table
python3 -m zipfile -c v3-gateway.zip v3_gateway.py requirements.txt
az webapp deploy -g "$rg" -n "$app" --src-path v3-gateway.zip --type zip
domain=$(az webapp show -g "$rg" -n "$app" --query defaultHostName -o tsv)
curl -i "https://$domain/gateway-health"
curl -i "https://$domain/health"
```

If only the first request works, check the VM service, hostname and Relay connection. If both fail, check the startup command and App Service logs. Restrict access to lab participants and remove unused lab resources after testing.

## Test coverage and limitations

`python3 -m unittest -v test_v3` uses temporary data and two local HTTP servers. It checks sign-in, session status, the payments page, statement export, rejection of an invalid transfer request and a simulated backend timeout. It does not exercise the live Relay connection or every administrator workflow.

This educational application is for simulated transactions only. The backend uses a single SQLite file and process-local sessions. Adding gateway workers does not remove those limits.

## Earlier practice exercise

The original repository files `bank.py`, `gateway.py`, `practice-bank.service` and `test_lab.py` form a separate two-account exercise using `practice.db` and `/total`. Keep those files separate from V3. Use `v3_gateway:app` for the full application.


# Azure Hybrid Banking System

A Python gateway on Azure App Service lets a browser read the combined balance of two fictional accounts. The accounts stay in SQLite on a private Ubuntu virtual machine (VM). Only a local command on the VM can move demo funds.

This is the practice edition from *Building a Hybrid Cloud Banking Application with Microsoft Azure* by Sourabh Kushwah. The Python and service files were reconstructed from the guide's listings. The lab uses Azure App Service and Azure Relay. It does not require Azure Stack Hub.

## Architecture

```mermaid
flowchart TD
    B[Browser] -->|HTTPS GET /| G
    subgraph Azure
        G[App Service · Python gateway] -->|Hybrid Connection| R[Azure Relay]
    end
    subgraph VM[Private Ubuntu VM]
        H[Hybrid Connection Manager] -->|GET /total on loopback port 8090| S[Python bank server]
        S -->|SELECT SUM| D[(SQLite · practice.db)]
        C[Local transfer command] -->|Debit and credit in one transaction| D
    end
    H -->|Outbound connection| R
```

The manager connects outbound to Relay. A request travels back through that connection to the manager, which resolves `bank-backend.internal` locally. Run the manager on the bank VM for this loopback configuration. No inbound internet port is needed for the bank.

1. A visitor requests `/`. The gateway always asks the same backend for `/total`. Visitors cannot choose the destination.
2. The bank sums the balances and returns digits. The gateway accepts a successful response containing one to ten digits and returns `Demo bank total: 1500` on a fresh database.
3. A transfer changes the two balances but preserves their sum. **Check both rows to verify a transfer.** The public total alone cannot prove it worked.

## Run locally

Use Python 3.10 or newer in the repository root. The local demo uses the standard library. On Windows, substitute `python` for `python3`.

```bash
git clone https://github.com/sourabhk2003/azure-hybrid-banking-system.git
cd azure-hybrid-banking-system
python3 -m unittest -v
python3 bank.py 25
```

The tests use an in-memory database and a temporary local port. They check transfers and rejected amounts, rollback, gateway routes, failure responses and a real local HTTP request. No Azure subscription is needed.

On the first command-line transfer the output is `[(1, 975), (2, 525)]`. Each successful run moves funds again. The file `practice.db` persists beside `bank.py`.

| Operation | Account 1 | Account 2 | Total |
| --- | ---: | ---: | ---: |
| Initial balances | 1,000 | 500 | 1,500 |
| Send 25 | 975 | 525 | 1,500 |
| Attempt to send 1,000 | 975 | 525 | 1,500 |

The last operation raises a ValueError for insufficient funds. The debit checks the available balance. A failed credit rolls back the debit. Amounts must be whole units from 1 to 1,000.

Start the bank in one terminal with `python3 bank.py`. In another terminal, run the gateway locally with a temporary address override so you can skip Azure and hosts-file changes.

```bash
python3 -c "import gateway as g; from http.client import HTTPConnection; g.HTTPConnection = lambda host, port, timeout: HTTPConnection('127.0.0.1', port, timeout=timeout); g.make_server('127.0.0.1', 8080, g.app).serve_forever()"
```

Open [the gateway](http://127.0.0.1:8080/) and [the health check](http://127.0.0.1:8080/health). Stop the bank with Ctrl+C and refresh both pages. The home page should report 503 while the health check still returns 200. Restart the bank to recover.

## Deploy the hybrid lab

### Ubuntu VM

Copy `bank.py` and `practice-bank.service` to the VM. The sample service assumes a Linux user named `bankadmin` and the directory below. Adjust the unit if your paths differ. Stop any manual copy using port 8090 first.

```bash
cd /home/bankadmin/practice-bank
sudo install -m 644 practice-bank.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now practice-bank
curl -i http://127.0.0.1:8090/total
```

On this VM, configure `bank-backend.internal` to resolve to `127.0.0.1` in `/etc/hosts`. Check for an existing entry before editing. Verify with `getent hosts bank-backend.internal` and `curl -i http://bank-backend.internal:8090/total`.

### Azure gateway

Use a Linux Python web app on a plan that supports Hybrid Connections. Azure resources may incur charges. See [Microsoft's Hybrid Connections guide](https://learn.microsoft.com/azure/app-service/app-service-hybrid-connections) for manager installation and network prerequisites.

1. In App Service networking, add a Hybrid Connection backed by Azure Relay. Set the endpoint hostname to `bank-backend.internal` and port to `8090`.
2. Install Hybrid Connection Manager on the bank VM and register the same connection. Keep the connection string private. Confirm the connection shows as connected.
3. Enable HTTPS Only, set `SCM_DO_BUILD_DURING_DEPLOYMENT=true` and use the startup command below. Gunicorn runs the Python gateway function defined in `gateway.py`.

```bash
gunicorn --bind 0.0.0.0:8000 --workers 1 --threads 4 gateway:app
```

From the repository root in Bash, sign in with the Azure command-line interface and confirm the subscription. Deploy only the gateway and its dependency file. Replace the two placeholders.

```bash
rg="YOUR_RESOURCE_GROUP"
app="YOUR_WEB_APP"
az account show --output table
python3 -m zipfile -c gateway.zip gateway.py requirements.txt
az webapp deploy -g "$rg" -n "$app" --src-path gateway.zip --type zip
domain=$(az webapp show -g "$rg" -n "$app" --query defaultHostName -o tsv)
curl -i "https://$domain/health"
curl -i "https://$domain/"
```

## Troubleshooting

| Observation | What to check |
| --- | --- |
| `GET /health` returns 200 | The gateway runs. This check skips the bank. |
| `GET /` returns 502 | Check the bank's status code and body. An HTML sign-in page or an incorrect bank version will fail validation. |
| `GET /` returns 503 with “Bank unavailable” | Check the VM service, hostname and Relay connection. The gateway sets a four-second socket timeout. |
| Both routes fail | Inspect App Service startup logs with `az webapp log tail -g "$rg" -n "$app"`. Check Gunicorn installation and the startup command. |
| Unknown path or unsupported method | The gateway returns 404 for other GET paths and 405 for non-GET requests. |

For VM logs use `journalctl -u practice-bank -n 50 --no-pager`. A connected Relay alone does not prove that the bank can answer requests.

## Scope and cleanup

Use fictional balances only. Anyone who can reach the gateway can read the total. The demo has no customer authentication, payment audit trail or duplicate-payment protection. The single VM and SQLite file remain a dependency even if you add gateway workers.

After the lab, stop the local processes, disable the practice service if unused and remove only the dedicated Azure resources you no longer need. Keep databases, keys, deployment archives and connection strings out of Git.

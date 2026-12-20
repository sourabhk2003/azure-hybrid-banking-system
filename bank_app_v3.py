#!/usr/bin/env python3
"""Private Cloud Bank: isolated educational demo, Python standard library only."""
import re, threading, argparse, csv, datetime as dt, hashlib, hmac, html, io, json, os, secrets, sqlite3, time
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BASE = Path(__file__).resolve().parent
DB = BASE / 'bank.db'
SESSIONS = {}
SESSION_LOCK = threading.RLock()
IDLE_SECONDS = 300
MAX_SESSION_SECONDS = 3600
SENSITIVE_ACTIONS = frozenset(('/deposit','/withdraw','/transfer','/beneficiary','/card-toggle','/loan','/profile',
    '/loan-review','/admin/create','/admin/profile','/admin/reset','/admin/block','/admin/revoke','/admin/open-account','/admin/close-account'))
CLIENT_JS = '"use strict";\n(() => {\n  // Authentication is kept only in this document\'s JavaScript closure.\n  // No authentication cookie, localStorage, sessionStorage, URL token or service worker.\n  let token = null, generation = 0, busy = false, lastRequest = 0, checking = false;\n  const IDLE_MS = 300000;\n  const loginHeader = document.querySelector("header").cloneNode(true);\n  const loginMain = document.querySelector("main").cloneNode(true);\n  function statusMessage(message, error = true) {\n    if (!message) return;\n    const n = document.createElement("div");\n    n.className = "notice" + (error ? " error" : "");\n    n.setAttribute("role", "status");\n    n.textContent = message;\n    const main = document.querySelector("main");\n    main.querySelector(".client-notice")?.remove();\n    n.classList.add("client-notice");\n    main.prepend(n);\n  }\n  function loginScreen(message = "") {\n    token = null; generation++; busy = false; lastRequest = 0;\n    document.querySelector("header").replaceWith(loginHeader.cloneNode(true));\n    document.querySelector("main").replaceWith(loginMain.cloneNode(true));\n    document.title = "Sign in | Private Cloud Bank";\n    history.replaceState(null, "", "/");\n    statusMessage(message);\n  }\n  function headers(auth, post = false) {\n    const h = {"X-Bank-Client": "3"};\n    if (auth) h.Authorization = "Bearer " + auth;\n    if (post) h["Content-Type"] = "application/x-www-form-urlencoded";\n    return h;\n  }\n  async function request(path, {method = "GET", data = null, auth = token, keepalive = false} = {}) {\n    const u = new URL(path, location.origin);\n    if (u.origin !== location.origin) throw new Error("Invalid navigation");\n    return fetch("/api" + u.pathname + u.search, {\n      method, body: data, headers: headers(auth, method === "POST"),\n      credentials: "omit", cache: "no-store", redirect: "error", keepalive\n    });\n  }\n  function endSession() {\n    const old = token;\n    if (old) request("/end-session", {method:"POST",data:"",auth:old,keepalive:true}).catch(() => {});\n  }\n  function expire(message) {\n    endSession(); loginScreen(message);\n  }\n  function render(html, href, historyMode) {\n    const doc = new DOMParser().parseFromString(html, "text/html");\n    const header = doc.querySelector("header"), main = doc.querySelector("main");\n    if (!header || !main) throw new Error("Invalid page response");\n    document.querySelector("header").replaceWith(document.importNode(header,true));\n    document.querySelector("main").replaceWith(document.importNode(main,true));\n    document.title = doc.title;\n    if (historyMode === "push") history.pushState(null, "", href);\n    else if (historyMode === "replace") history.replaceState(null, "", href);\n    window.scrollTo(0,0);\n  }\n  async function navigate(path, historyMode = "push") {\n    if (!token) return loginScreen("Sign in to continue.");\n    const epoch = generation;\n    const response = await request(path);\n    if (epoch !== generation || !token) return;\n    if (response.status === 401) return loginScreen("Session expired or revoked. Please sign in again.");\n    if (!response.ok) throw new Error("Unable to open this page.");\n    lastRequest = Date.now();\n    if (response.headers.get("Content-Type")?.startsWith("text/csv")) {\n      const url = URL.createObjectURL(await response.blob());\n      if (epoch !== generation) {URL.revokeObjectURL(url);return;}\n      const a = document.createElement("a"); a.href=url; a.download="bank-statement.csv"; a.click();\n      setTimeout(() => URL.revokeObjectURL(url),1000);\n      return;\n    }\n    const html = await response.text();\n    if (epoch === generation && token) render(html,path,historyMode);\n  }\n  async function run(task) {\n    if (busy) return;\n    const epoch = generation;\n    busy = true;\n    try { await task(); }\n    catch (_) {\n      if (epoch === generation) statusMessage("The request failed. Check the server and try again.");\n    }\n    finally { if (epoch === generation) busy = false; }\n  }\n  document.addEventListener("click", ev => {\n    const link = ev.target.closest("a[href]");\n    if (!link || ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || link.target === "_blank") return;\n    const u = new URL(link.href);\n    if (u.origin !== location.origin) return;\n    ev.preventDefault();\n    if (!token) return;\n    run(() => navigate(u.pathname + u.search));\n  });\n  document.addEventListener("submit", ev => {\n    const form = ev.target;\n    if (!(form instanceof HTMLFormElement)) return;\n    ev.preventDefault();\n    const u = new URL(form.action);\n    if (u.origin !== location.origin) return;\n    const data = new URLSearchParams(new FormData(form));\n    // Clear passwords on any submit, even on errors.\n    form.querySelectorAll("input[type=password]").forEach(el => el.value = "");\n    run(async () => {\n      const epoch = generation;\n      if (form.method.toLowerCase() === "get") {\n        await navigate(u.pathname+"?"+data.toString()); return;\n      }\n      const isLogin = u.pathname === "/login";\n      const res = await request(u.pathname,{method:"POST",data,auth:isLogin?null:token});\n      if (epoch !== generation) return;\n      const result = await res.json();\n      if (epoch !== generation) return;\n      if (isLogin) {\n        if (!res.ok || !result.token) {\n          statusMessage(result.error || "Unable to sign in.");\n          return;\n        }\n        token = result.token; lastRequest = Date.now();\n        await navigate("/","replace"); return;\n      }\n      if (res.status === 401 || result.logged_out) {\n        loginScreen(result.error || "You have been signed out."); return;\n      }\n      if (!res.ok) {\n        statusMessage(result.error || "Request failed.");\n        return;\n      }\n      lastRequest = Date.now();\n      await navigate(result.next || "/","replace");\n    });\n  });\n  window.addEventListener("popstate", () => {\n    if (!token) { loginScreen(); return; }\n    run(() => navigate(location.pathname+location.search,"none"));\n  });\n  // A reload, close, navigation away or restored browser history never keeps authentication.\n  window.addEventListener("pagehide", () => {\n    endSession(); token = null; generation++; busy = false; lastRequest = 0;\n    document.querySelector("header").replaceWith(loginHeader.cloneNode(true));\n    document.querySelector("main").replaceWith(loginMain.cloneNode(true));\n  });\n  window.addEventListener("pageshow", ev => { if (ev.persisted) loginScreen("Sign in again."); });\n  setInterval(() => {\n    if (!token || !lastRequest) return;\n    if (Date.now() - lastRequest >= IDLE_MS) expire("Signed out after five minutes without a banking request.");\n  },1000);\n  // Read-only status polling detects replacement or administrator revocation without extending the idle timeout.\n  setInterval(async () => {\n    if (!token || checking || busy) return;\n    checking=true; const epoch=generation;\n    try {\n      const res=await request("/session-status");\n      if (epoch===generation && res.status===401) loginScreen("Session expired or revoked. Please sign in again.");\n    } catch (_) { /* local timeout still applies if offline */ }\n    finally {checking=false;}\n  },10000);\n})();\n'
MAX_AMOUNT = 10000000  # paise, Rs 100,000

def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def esc(x): return html.escape(str(x), quote=True)
def money(n): return ('−' if n < 0 else '') + '₹' + f'{abs(n)/100:,.2f}'
def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def password_hash(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', p.encode(), bytes.fromhex(salt), 300000).hex()
def verify(p, stored): return hmac.compare_digest(password_hash(p, stored.split(':')[0]), stored)
def audit(c, user, action, detail=''):
    c.execute('INSERT INTO audit(at,user_id,action,detail) VALUES(?,?,?,?)',(now(),user,action,detail))
def entry(c, aid, delta, kind, note, ref):
    result=c.execute('UPDATE accounts SET balance=balance+? WHERE id=? AND closed=0 AND balance+?>=0',(delta,aid,delta))
    if result.rowcount != 1: raise ValueError('Insufficient funds or invalid account.')
    bal=c.execute('SELECT balance FROM accounts WHERE id=?',(aid,)).fetchone()[0]
    c.execute('INSERT INTO ledger(at,account_id,delta,kind,note,ref,balance_after) VALUES(?,?,?,?,?,?,?)',(now(),aid,delta,kind,note,ref,bal))
def init():
    os.umask(0o077)
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('customer','admin')));
        CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), number TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, balance INTEGER NOT NULL DEFAULT 0 CHECK(balance>=0), frozen INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, at TEXT NOT NULL, account_id INTEGER REFERENCES accounts(id), delta INTEGER NOT NULL, kind TEXT NOT NULL, note TEXT NOT NULL, ref TEXT NOT NULL, balance_after INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS beneficiaries(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), account_id INTEGER REFERENCES accounts(id), nickname TEXT NOT NULL, UNIQUE(user_id,account_id));
        CREATE TABLE IF NOT EXISTS loans(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), at TEXT NOT NULL, amount INTEGER NOT NULL, purpose TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending');
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL, detail TEXT NOT NULL);''')
        # Add columns only. Existing passwords, balances and ledger rows stay intact.
        c.execute('BEGIN IMMEDIATE')
        for table_name, columns in [('users', [('blocked','INTEGER NOT NULL DEFAULT 0'),
            ('must_change','INTEGER NOT NULL DEFAULT 0'), ('auth_version','INTEGER NOT NULL DEFAULT 0'),
            ('temp_expires','INTEGER NOT NULL DEFAULT 0')]), ('accounts',[('closed','INTEGER NOT NULL DEFAULT 0')])]:
            present={r['name'] for r in c.execute(f'PRAGMA table_info({table_name})')}
            for column, sql_type in columns:
                if column not in present:
                    c.execute(f'ALTER TABLE {table_name} ADD COLUMN {column} {sql_type}')
        if c.execute('SELECT count(*) FROM users').fetchone()[0]: return
        creds=[]
        for username,name,role in [('customer','Demo Customer','customer'),('recipient','Demo Recipient','customer'),('admin','Lab Administrator','admin')]:
            pw=secrets.token_urlsafe(12); creds.append((username,pw)); c.execute('INSERT INTO users(username,name,password,role) VALUES(?,?,?,?)',(username,name,password_hash(pw),role))
        for uid,num,kind,amount in [(1,'1000001001','Savings',5000000),(1,'1000001002','Current',1500000),(2,'1000002001','Savings',2500000)]:
            aid=c.execute('INSERT INTO accounts(user_id,number,kind) VALUES(?,?,?)',(uid,num,kind)).lastrowid
            entry(c,aid,amount,'Opening balance','Fictional demo funds',secrets.token_hex(6))
        audit(c,None,'Initialize','Demo bank created')
        # Only local, owner-readable credentials; not served over HTTP.
        path=BASE/'demo_credentials.txt'; path.write_text('\n'.join(f'{u}: {p}' for u,p in creds)+'\n'); path.chmod(0o600)
        print('First run: demo logins saved in',path, flush=True)

def amount(s):
    try:
        d=Decimal(s); n=d*100
        if not d.is_finite() or n!=n.to_integral_value() or not (0<n<=MAX_AMOUNT): raise ValueError()
        return int(n)
    except (InvalidOperation,ValueError,OverflowError): raise ValueError('Enter an amount from ₹0.01 to ₹100,000 with up to two decimal places.')

def own(c,uid,aid):
    a=c.execute('SELECT * FROM accounts WHERE id=? AND user_id=? AND closed=0',(aid,uid)).fetchone()
    if not a: raise ValueError('Select one of your accounts.')
    return a

def options(rows): return ''.join(f'<option value="{a["id"]}">{esc(a["kind"])} • {esc(a["number"])} ({money(a["balance"])})</option>' for a in rows)
def table(headers, rows):
    return '<div class="tablewrap"><table><thead><tr>'+''.join(f'<th>{esc(h)}</th>' for h in headers)+'</tr></thead><tbody>'+(''.join('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in r)+'</tr>' for r in rows) or f'<tr><td colspan="{len(headers)}" class="muted">No records yet.</td></tr>')+'</tbody></table></div>'
CSS=''' .session-note{font-size:12px;color:#53647b}.login .replace{display:flex;gap:9px;align-items:center;font-weight:400;margin:14px 0}.replace input{width:auto}.notice{white-space:pre-wrap}  .detailtitle{margin-top:20px}.accountrow{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;border-bottom:1px solid #e6eaf1;padding:12px 0}.accountrow p{margin:6px 0}.notice{overflow-wrap:anywhere}.card form+form{margin-top:12px}.tablewrap .btn{font-size:13px;padding:7px 12px} *{box-sizing:border-box}body{margin:0;background:#f2f5fa;color:#172641;font:15px system-ui,sans-serif}header{background:#10233d;color:white;padding:18px max(5vw,20px);display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap}header a{color:white;text-decoration:none}header strong{font-size:21px;letter-spacing:-.5px}nav{display:flex;gap:16px;flex-wrap:wrap;align-items:center}nav a{font-size:14px;color:#dce7f7}main{max-width:1160px;margin:auto;padding:30px 20px 55px}h1{font-size:30px;margin:0 0 6px;letter-spacing:-1px}h2{font-size:19px;margin:0 0 16px}p{line-height:1.55}.muted{color:#64748b}.eyebrow{font-size:12px;font-weight:700;color:#187569;letter-spacing:1.5px;text-transform:uppercase}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:16px;margin:20px 0}.card{background:white;border:1px solid #dfe5ee;border-radius:14px;padding:22px;box-shadow:0 3px 12px #17264108;margin-bottom:16px}.grid .card{margin:0}.balance{font-size:30px;font-weight:750;letter-spacing:-1px;margin:12px 0}.account{background:linear-gradient(135deg,#133a53,#116b68);color:white;border:0}.account .muted{color:#d0e5e6}.tag{display:inline-block;font-size:12px;border-radius:20px;padding:5px 10px;background:#e5f4ed;color:#176e54;font-weight:600}.account .tag{background:#ffffff22;color:white}.btn,button{border:0;background:#126b66;color:white;padding:11px 16px;font:inherit;font-weight:650;border-radius:8px;text-decoration:none;display:inline-block;cursor:pointer}button.secondary,.btn.secondary{background:#e7edf4;color:#22384f}label{display:block;font-size:13px;font-weight:650;margin:12px 0 5px}input,select{width:100%;padding:11px;border:1px solid #c8d3df;border-radius:8px;background:white;font:inherit;color:inherit}form button{margin-top:13px}nav form button{margin:0;background:#ffffff20;font-size:13px}.tablewrap{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap}th,td{text-align:left;padding:12px 10px;border-bottom:1px solid #e6eaf1;font-size:13px}th{font-size:12px;color:#64748b;text-transform:uppercase}.notice{padding:13px 16px;border-radius:8px;background:#e4f4ed;color:#11634a;margin:12px 0}.error{background:#fee9e7;color:#a12621}.banner{background:#e9eff8;border-radius:8px;padding:12px 16px;color:#40546c;font-size:13px;margin-bottom:22px}.login{max-width:430px;margin:55px auto}.actions{display:flex;gap:9px;flex-wrap:wrap;margin:16px 0}.inline{display:inline}.foot{font-size:12px;color:#64748b;margin-top:26px}.split{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:720px){.split{grid-template-columns:1fr}header{padding:15px}main{padding:20px 12px}h1{font-size:25px}}'''

def page(title,body,user=None,csrf='',msg='',error=False):
    nav=''
    if user:
        links=[('Overview','/'),('Accounts & payments','/payments'),('Statement','/statement'),('Loans','/loans'),('Profile','/profile')] if user['role']=='customer' else [('Administration','/'),('Customers','/admin/customers'),('Loans','/admin/loans'),('Audit log','/admin/audit')]
        if user['must_change']: links=[('Change password','/profile')]
        nav='<nav>'+''.join(f'<a href="{url}">{label}</a>' for label,url in links)+f'<form method="post" action="/logout"><input type="hidden" name="csrf" value="{csrf}"><button>Sign out</button></form></nav>'
    notice = '<div class="notice %s">%s</div>' % ("error" if error else "", esc(msg)) if msg else ""
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} | Private Cloud Bank</title><style>{CSS}</style></head><body><header><a href="/"><strong>Private Cloud Bank</strong></a>{nav}</header><main><div class="banner">TRAINING ENVIRONMENT • Fictional accounts and money only • Not connected to any real bank</div>{notice}{body}<div class="foot">Hybrid cloud lab · Ubuntu virtual server · SQLite local storage · No real payments</div></main></body></html>'

def form(csrf,action,fields,label):
    if action in SENSITIVE_ACTIONS:
        fields += '<label>Confirm your password<input name="reauth" type="password" required maxlength="256" autocomplete="off"></label>'
    return f'<form method="post" action="{action}"><input type="hidden" name="csrf" value="{csrf}">{fields}<button>{label}</button></form>'
def field(name,label,typ='text',extra=''): return f'<label>{label}<input name="{name}" type="{typ}" required {extra}></label>'
def acct_select(rows): return '<label>Account</label><select name="account" required>'+options(rows)+'</select>'
def ledger_table(rows): return table(['Date (UTC)','Account','Type','Amount','Balance','Reference','Description'],[(r['at'].replace('T',' ')[:19],r['number'],r['kind'],money(r['delta']),money(r['balance_after']),r['ref'],r['note']) for r in rows])
def ledger(c,uid,limit=200): return c.execute('SELECT l.*,a.number FROM ledger l JOIN accounts a ON a.id=l.account_id WHERE a.user_id=? ORDER BY l.id DESC LIMIT ?',(uid,limit)).fetchall()

# Customer administration. All writes are called inside a database transaction.
def hidden(name, value):
    return f'<input type="hidden" name="{esc(name)}" value="{esc(value)}">'

def account_kind():
    return '<label>Account type</label><select name="kind"><option>Savings</option><option>Current</option></select>'

def open_account(c, uid, kind):
    if kind not in ('Savings', 'Current'):
        raise ValueError('Select a valid account type.')
    while True:
        number = str(1_000_000_000 + secrets.randbelow(9_000_000_000))
        if not c.execute('SELECT 1 FROM accounts WHERE number=?', (number,)).fetchone():
            break
    aid = c.execute('INSERT INTO accounts(user_id,number,kind) VALUES(?,?,?)', (uid,number,kind)).lastrowid
    entry(c, aid, 0, 'Opening balance', 'Demo account opened', secrets.token_hex(8))
    return number

def admin_customer(c, uid):
    row = c.execute("SELECT * FROM users WHERE id=? AND role='customer'", (uid,)).fetchone()
    if row is None:
        raise ValueError('Customer not found.')
    return row

def audit_rows(c, query='', action=''):
    return c.execute('''SELECT a.*, u.username FROM audit a LEFT JOIN users u ON u.id=a.user_id
        WHERE (?='' OR instr(lower(coalesce(u.username,'system')), lower(?))>0
        OR instr(lower(a.detail),lower(?))>0 OR instr(lower(a.action),lower(?))>0)
        AND (?='' OR a.action=?) ORDER BY a.id DESC LIMIT 200''',
        (query, query, query, query, action, action)).fetchall()

def audit_table(rows):
    return table(['Time (UTC)','Actor','Action','Details'],
        [(r['at'],r['username'] or 'system',r['action'],r['detail']) for r in rows])

def admin_page(c, path, query, csrf):
    if path=='/admin/customers':
        search=query.get('q',[''])[0][:100]
        status=query.get('status',['all'])[0]
        if status not in ('all','active','blocked'): status='all'
        rows=c.execute('''SELECT u.id,u.username,u.name,u.blocked,u.must_change,
            count(a.id) AS n, coalesce(sum(a.balance),0) AS bal
            FROM users u LEFT JOIN accounts a ON a.user_id=u.id
            WHERE u.role='customer' AND (?='' OR instr(lower(u.username),lower(?))>0
              OR instr(lower(u.name),lower(?))>0 OR EXISTS(SELECT 1 FROM accounts x WHERE x.user_id=u.id AND instr(x.number,?)>0))
            AND (?='all' OR u.blocked=?) GROUP BY u.id ORDER BY u.id DESC LIMIT 200''',
            (search,search,search,search,status,int(status=='blocked'))).fetchall()
        body='<h1>Customers</h1><p class="muted">Search, onboard and manage demo customers.</p><div class="card"><h2>Customer directory</h2>'
        body+=f'<form method="get" action="/admin/customers"><div class="split"><label>Search by name, username or account<input name="q" value="{esc(search)}" maxlength="100"></label><label>Status<select name="status">'+''.join(f'<option value="{x}"'+(' selected' if x==status else '')+f'>{x.title()}</option>' for x in ('all','active','blocked'))+'</select></label></div><button>Search</button> <a class="btn secondary" href="/admin/customers">Clear</a></form>'
        body+='<div class="tablewrap"><table><thead><tr><th>Customer</th><th>Username</th><th>Status</th><th>Accounts</th><th>Balance</th><th>Action</th></tr></thead><tbody>'
        for r in rows:
            state='Blocked' if r['blocked'] else ('Password change required' if r['must_change'] else 'Active')
            body+=f'<tr><td>{esc(r["name"])}</td><td>{esc(r["username"])}</td><td>{esc(state)}</td><td>{r["n"]}</td><td>{money(r["bal"])}</td><td><a class="btn secondary" href="/admin/customer?id={r["id"]}">Manage</a></td></tr>'
        if not rows: body+='<tr><td colspan="6" class="muted">No matching customers.</td></tr>'
        body+='</tbody></table></div></div><div class="card"><h2>New customer</h2><p class="muted">Creates a zero-balance demo account and a temporary password, shown once.</p>'
        body+=form(csrf,'/admin/create',field('name','Display name','text','maxlength="60"')+field('username','Username (lowercase letters, digits, underscore or hyphen)','text','minlength="3" maxlength="32" pattern="[a-z0-9_\\-]{3,32}"')+account_kind(),'Create customer')+'</div>'
        return 'Customers',body
    if path=='/admin/customer':
        try: cust=admin_customer(c,query.get('id',[''])[0])
        except ValueError: return 'Customer not found','<h1>Customer not found</h1><a class="btn" href="/admin/customers">Back to customers</a>'
        uid=cust['id']; target=hidden('customer',uid)
        state='Blocked' if cust['blocked'] else 'Active'
        body=f'<a class="btn secondary" href="/admin/customers">Back to customers</a><h1 class="detailtitle">{esc(cust["name"])}</h1><p class="muted">Username: {esc(cust["username"])} · ID {uid} · {state}</p>'
        body+='<div class="split"><div class="card"><h2>Profile</h2>'+form(csrf,'/admin/profile',target+f'<label>Display name<input name="name" value="{esc(cust["name"])}" required maxlength="60"></label>','Save profile')+'</div><div class="card"><h2>Security</h2>'
        body+=f'<p>Password change required: <b>{"Yes" if cust["must_change"] else "No"}</b></p><p class="muted">Reset generates a new temporary password and revokes existing sessions.</p>'
        body+=form(csrf,'/admin/reset',target+hidden('confirm','yes'),'Generate temporary password')
        body+=form(csrf,'/admin/block',target+hidden('blocked',0 if cust['blocked'] else 1),'Unblock customer' if cust['blocked'] else 'Block customer')
        body+=form(csrf,'/admin/revoke',target,'Sign out all sessions')+'</div></div>'
        body+='<div class="card"><h2>Bank accounts</h2>'
        rows=c.execute('SELECT * FROM accounts WHERE user_id=? ORDER BY id',(uid,)).fetchall()
        for a in rows:
            status='Closed' if a['closed'] else 'Open'
            body+=f'<div class="accountrow"><div><b>{esc(a["kind"])} · {esc(a["number"])}</b><p class="muted">{status} · Card {"frozen" if a["frozen"] else "active"} · {money(a["balance"])}</p></div>'
            if not a['closed'] and a['balance']==0:
                body+=form(csrf,'/admin/close-account',target+hidden('account',a['id']),'Close empty account')
            elif not a['closed']: body+='<span class="muted">Balance must be zero to close.</span>'
            body+='</div>'
        if not rows: body+='<p class="muted">No accounts.</p>'
        body+=form(csrf,'/admin/open-account',target+account_kind(),'Open another account')+'</div>' if not cust['blocked'] else '<p class="muted">Unblock the customer before opening another account.</p></div>'
        body+='<div class="card"><h2>Recent transactions</h2>'+ledger_table(ledger(c,uid,30))+'</div>'
        body+='<div class="card"><h2>Loan requests</h2>'+table(['Date (UTC)','Amount','Purpose','Status'],[(r['at'],money(r['amount']),r['purpose'],r['status']) for r in c.execute('SELECT * FROM loans WHERE user_id=? ORDER BY id DESC',(uid,))])+'</div>'
        return 'Manage customer',body
    if path=='/admin/audit':
        search=query.get('q',[''])[0][:100]; action=query.get('action',[''])[0][:100]
        actions=[r[0] for r in c.execute('SELECT DISTINCT action FROM audit ORDER BY action')]
        body='<h1>Audit log</h1><p class="muted">Review recent actions by actor, target or action type. Up to 200 matching records.</p><div class="card">'
        body+=f'<form method="get" action="/admin/audit"><div class="split"><label>Search<input name="q" maxlength="100" value="{esc(search)}"></label><label>Action<select name="action"><option value="">All actions</option>'+''.join(f'<option value="{esc(a)}"'+(' selected' if a==action else '')+f'>{esc(a)}</option>' for a in actions)+'</select></label></div><button>Filter</button> <a class="btn secondary" href="/admin/audit">Clear</a></form>'
        return 'Audit log',body+audit_table(audit_rows(c,search,action))+'</div>'
    if path=='/admin/loans':
        body='<h1>Loan review</h1><p class="muted">Approval does not disburse any real or demo money.</p><div class="card"><h2>Requests</h2>'
        for r in c.execute('SELECT l.*,u.name FROM loans l JOIN users u ON l.user_id=u.id ORDER BY l.id DESC LIMIT 200'):
            body+=f'<div class="accountrow"><div><b>#{r["id"]} · {esc(r["name"])}</b><p>{money(r["amount"])} · {esc(r["purpose"])} · {esc(r["status"])}</p></div>'
            if r['status']=='Pending': body+=form(csrf,'/loan-review',hidden('loan',r['id'])+'<label>Decision<select name="decision"><option>Approved</option><option>Rejected</option></select></label>','Save decision')
            body+='</div>'
        return 'Loan review',body+'</div>'
    if path=='/':
        users=c.execute("SELECT count(*),coalesce(sum(blocked),0) FROM users WHERE role='customer'").fetchone()
        counts=c.execute('SELECT count(*),coalesce(sum(balance),0) FROM accounts WHERE closed=0').fetchone()
        pending=c.execute("SELECT count(*) FROM loans WHERE status='Pending'").fetchone()[0]
        body=f'<h1>Administration</h1><p class="muted">Manage fictional customer accounts, security and operations.</p><div class="grid"><div class="card">Customers<div class="balance">{users[0]}</div><span class="muted">{users[1]} blocked</span></div><div class="card">Open accounts<div class="balance">{counts[0]}</div></div><div class="card">Demo balances<div class="balance">{money(counts[1])}</div></div><div class="card">Pending loans<div class="balance">{pending}</div></div></div>'
        body+='<div class="actions"><a class="btn" href="/admin/customers">Manage customers</a><a class="btn secondary" href="/admin/loans">Review loans</a><a class="btn secondary" href="/admin/audit">Audit log</a></div><div class="card"><h2>Recent activity</h2>'+audit_table(audit_rows(c)[:15])+'</div>'
        return 'Administration',body
    return 'Not found','<h1>Page not found</h1>'

def admin_action(c, actor, path, f):
    if path=='/loan-review':
        if f.get('decision') not in ('Approved','Rejected') or c.execute("UPDATE loans SET status=? WHERE id=? AND status='Pending'",(f.get('decision'),f.get('loan'))).rowcount!=1:
            raise ValueError('Invalid decision or loan no longer pending.')
        audit(c,actor,'Loan reviewed',f"#{f.get('loan')} {f['decision']}")
        return '/admin/loans','Loan decision saved.'
    if path=='/admin/create':
        username=f.get('username','').strip(); name=f.get('name','').strip()
        if not re.fullmatch(r'[a-z0-9_-]{3,32}',username) or not 1<=len(name)<=60:
            raise ValueError('Enter a valid username and display name.')
        pw=secrets.token_urlsafe(18)
        uid=c.execute("INSERT INTO users(username,name,password,role,must_change,temp_expires) VALUES(?,?,?,'customer',1,?)",(username,name,password_hash(pw),int(time.time()+86400))).lastrowid
        number=open_account(c,uid,f.get('kind'))
        audit(c,actor,'Customer created',f'{username} (ID {uid}); account {number}')
        return f'/admin/customer?id={uid}',f'Customer created. Username: {username}. Temporary password (shown once; expires in 24 hours): {pw}. Share privately with this demo customer.'
    if path not in ('/admin/profile','/admin/reset','/admin/block','/admin/revoke','/admin/open-account','/admin/close-account'):
        raise ValueError('Invalid administrator action.')
    cust=admin_customer(c,f.get('customer')); uid=cust['id']; target=f"{cust['username']} (ID {uid})"; back=f'/admin/customer?id={uid}'
    if path=='/admin/profile':
        name=f.get('name','').strip()
        if not 1<=len(name)<=60: raise ValueError('Enter a valid display name.')
        c.execute('UPDATE users SET name=? WHERE id=?',(name,uid)); audit(c,actor,'Customer profile updated',target)
        return back,'Profile updated.'
    if path=='/admin/reset':
        if f.get('confirm')!='yes': raise ValueError('Password reset not confirmed.')
        pw=secrets.token_urlsafe(18)
        c.execute('UPDATE users SET password=?,must_change=1,temp_expires=?,auth_version=auth_version+1 WHERE id=?',(password_hash(pw),int(time.time()+86400),uid))
        audit(c,actor,'Customer password reset',target)
        return back,f'Temporary password for {cust["username"]} (shown once; expires in 24 hours): {pw}. Existing sessions revoked. The customer must change it at next login.'
    if path=='/admin/block':
        if f.get('blocked') not in ('0','1'): raise ValueError('Select a valid status.')
        blocked=int(f['blocked']); c.execute('UPDATE users SET blocked=?,auth_version=auth_version+1 WHERE id=?',(blocked,uid))
        audit(c,actor,'Customer blocked' if blocked else 'Customer unblocked',target)
        return back,'Customer blocked. All sessions revoked.' if blocked else 'Customer unblocked. Sign in again.'
    if path=='/admin/revoke':
        c.execute('UPDATE users SET auth_version=auth_version+1 WHERE id=?',(uid,));audit(c,actor,'Customer sessions revoked',target)
        return back,'All customer sessions revoked.'
    if path=='/admin/open-account':
        if cust['blocked']: raise ValueError('Unblock customer first.')
        number=open_account(c,uid,f.get('kind'));audit(c,actor,'Account opened',f'{target}; account {number}')
        return back,f'Account {number} opened with zero balance.'
    a=c.execute('SELECT * FROM accounts WHERE id=? AND user_id=?',(f.get('account'),uid)).fetchone()
    if not a or a['closed'] or a['balance']!=0: raise ValueError('Only open accounts with zero balance can be closed.')
    c.execute('UPDATE accounts SET closed=1,frozen=1 WHERE id=?',(a['id'],));audit(c,actor,'Account closed',f'{target}; account {a["number"]}')
    return back,'Account closed. Transaction history retained.'

def login_document():
    body='<div class="login card"><h1>Sign in</h1><p class="muted">This tab has its own session. Reloading or closing the tab signs you out.</p><form method="post" action="/login">'+field('username','Username','text','autocomplete="username" maxlength="32"')+field('password','Password','password','autocomplete="current-password" maxlength="256"')+'<label class="replace"><input type="checkbox" name="replace_session" value="yes"> Replace my existing active session</label><button>Sign in</button></form><p class="session-note">Sessions expire after five minutes without an authenticated banking request.</p></div>'
    return page('Sign in',body).replace('</body>','<script src="/bank-client.js" defer></script></body>')

class Handler(BaseHTTPRequestHandler):
    server_version='PrivateCloudBank/3.0'
    def log_message(self,fmt,*args): print(f'{now()} {self.client_address[0]} {fmt%args}',flush=True)
    def response(self,body,status=200,typ='text/html; charset=utf-8',extra=None):
        if isinstance(body,str): body=body.encode()
        self.send_response(status)
        for key,value in [('Content-Type',typ),('Content-Length',str(len(body))),('Cache-Control','no-store'),
                ('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'),
                ('Content-Security-Policy',"default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")]:
            self.send_header(key,value)
        if extra:
            for k,v in extra.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def json_response(self,value,status=200):
        self.response(json.dumps(value),status,typ='application/json; charset=utf-8')
    def redirect(self,path='/'):
        self.json_response({'next':path})
    def session(self):
        authorization=self.headers.get('Authorization','')
        if not authorization.startswith('Bearer '): return None,None
        sid=authorization[7:]
        if not 20<=len(sid)<=128: return None,None
        with SESSION_LOCK:
            s=SESSIONS.get(sid)
            now_mono=time.monotonic()
            if s and s['expires']>now_mono and s['absolute']>now_mono:
                return sid,s
            if s: SESSIONS.pop(sid,None)
            return None,None
    def get_user(self,c,s):
        if not s: return None
        with SESSION_LOCK:
            if SESSIONS.get(s['sid']) is not s or min(s['expires'],s['absolute'])<=time.monotonic():
                return None
        u=c.execute('SELECT * FROM users WHERE id=? AND blocked=0',(s['uid'],)).fetchone()
        return u if u and u['auth_version']==s['version'] and (not u['must_change'] or u['temp_expires']>time.time()) else None
    def touch(self,s):
        with SESSION_LOCK:
            if SESSIONS.get(s['sid']) is s:
                s['expires']=time.monotonic()+IDLE_SECONDS
    def login_page(self,msg='Session expired or revoked. Sign in again.',error=True):
        self.json_response({'error':msg},401)
    def sign_in(self,c,f):
        # Serialize login and database writes; one active session per user, even under simultaneous logins.
        c.execute('BEGIN IMMEDIATE')
        username=f.get('username',''); pw=f.get('password','')
        u=c.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if not u or u['blocked'] or (u['must_change'] and u['temp_expires']<=time.time()) or len(pw)>256 or not verify(pw,u['password']):
            audit(c,None,'Login failed','Invalid credentials');c.commit()
            time.sleep(.3);self.login_page('Invalid username or password.');return
        with SESSION_LOCK:
            mono=time.monotonic()
            for sid,s in list(SESSIONS.items()):
                if min(s['expires'],s['absolute'])<=mono: SESSIONS.pop(sid,None)
            existing=[sid for sid,s in SESSIONS.items() if s['uid']==u['id'] and s['version']==u['auth_version']]
            if existing and f.get('replace_session')!='yes':
                audit(c,u['id'],'Concurrent login rejected','An active session already exists');c.commit()
                result={'error':'An active session already exists. Select Replace my existing active session and sign in again if you want to end it.'}
                status=409
            else:
                if existing: audit(c,u['id'],'Previous session revoked','Explicit session replacement')
                version=u['auth_version']+1
                c.execute('UPDATE users SET auth_version=? WHERE id=?',(version,u['id']))
                audit(c,u['id'],'Login','Tab-specific session');c.commit()
                for sid,s in list(SESSIONS.items()):
                    if s['uid']==u['id']: SESSIONS.pop(sid,None)
                sid=secrets.token_urlsafe(32)
                SESSIONS[sid]={'sid':sid,'uid':u['id'],'version':version,'csrf':secrets.token_urlsafe(32),
                              'expires':mono+IDLE_SECONDS,'absolute':mono+MAX_SESSION_SECONDS}
                result={'token':sid,'next':'/'};status=200
        self.json_response(result,status)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/health':
            try:
                with db() as c: c.execute('SELECT count(*) FROM accounts')
                self.response(json.dumps({'status':'ok','database':'available'}),typ='application/json')
            except sqlite3.Error: self.response('{"status":"unavailable"}',503,typ='application/json')
            return
        if path=='/bank-client.js':
            self.response(CLIENT_JS,typ='text/javascript; charset=utf-8');return
        if not path.startswith('/api/'):
            # A full document visit, even to a private route, starts with a fresh login screen.
            self.response(login_document());return
        if self.headers.get('X-Bank-Client')!='3':
            self.json_response({'error':'Invalid client request.'},403);return
        path=path[4:]
        with db() as c:
            sid,s=self.session(); u=self.get_user(c,s)
            if not u: self.login_page(); return
            if path=='/session-status':
                self.json_response({'status':'active'});return
            self.touch(s)
            if path=='/login': path='/'
            csrf=s['csrf']; flash=s.pop('flash',('',False)); uid=u['id']; body=''
            if u['must_change']:
                body='<div class="login card"><h1>Set your new password</h1><p>For security, change your temporary password before using your account.</p>'+form(csrf,'/password',field('current','Temporary password','password')+field('new','New password (12–128 characters)','password','minlength="12" maxlength="128"')+field('confirm','Confirm new password','password','minlength="12" maxlength="128"'),'Change password')+'</div>'
                self.response(page('Change password',body,u,csrf,*flash));return
            if u['role']=='admin':
                title,body=admin_page(c,path,parse_qs(urlsplit(self.path).query),csrf)
                self.response(page(title,body,u,csrf,*flash));return
            else:
                accounts=c.execute('SELECT * FROM accounts WHERE user_id=? AND closed=0 ORDER BY id',(uid,)).fetchall()
                if path=='/':
                    body=f'<div class="eyebrow">Personal banking</div><h1>Welcome, {esc(u["name"])}</h1><p class="muted">Your balances and recent activity, all in one place.</p><div class="card"><div class="muted">Total available balance</div><div class="balance">{money(sum(a["balance"] for a in accounts))}</div><div class="actions"><a class="btn" href="/payments">Make a payment</a><a class="btn secondary" href="/statement">View statement</a></div></div><div class="grid">'
                    for a in accounts: body+=f'<div class="card account"><span class="tag">{esc(a["kind"])}</span><p class="muted">Account {esc(a["number"])}</p><div class="balance">{money(a["balance"])}</div><small>Local demo account</small></div>'
                    body+='</div><div class="card"><h2>Recent transactions</h2>'+ledger_table(ledger(c,uid,8))+'</div>'
                elif path=='/payments':
                    bens=c.execute('SELECT b.id,b.nickname,a.number FROM beneficiaries b JOIN accounts a ON b.account_id=a.id JOIN users dest_user ON dest_user.id=a.user_id WHERE b.user_id=? AND a.closed=0 AND dest_user.blocked=0',(uid,)).fetchall(); dest=''.join(f'<option value="{esc(a["number"])}">My {esc(a["kind"])} · {esc(a["number"])}</option>' for a in accounts)+''.join(f'<option value="{esc(b["number"])}">{esc(b["nickname"])} · {esc(b["number"])}</option>' for b in bens)
                    amt=field('amount','Amount (INR)','number','min="0.01" max="100000" step="0.01"'); body='<h1>Accounts & payments</h1><p class="muted">All money movements are simulated. Per-transaction maximum ₹100,000.</p><div class="split"><div class="card"><h2>Transfer funds</h2>'+form(csrf,'/transfer',acct_select(accounts)+'<label>Destination account</label><select name="destination" required>'+dest+'</select>'+amt+field('note','Description','text','maxlength="100"'),'Transfer demo funds')+'</div><div class="card"><h2>Manage beneficiaries</h2>'+form(csrf,'/beneficiary',field('number','Demo account number','text','maxlength="10"')+field('nickname','Nickname','text','maxlength="50"'),'Add beneficiary')+'<p class="muted">Try recipient demo account 1000002001.</p>'+table(['Nickname','Account'],[(b['nickname'],b['number']) for b in bens])+'</div><div class="card"><h2>Deposit demo cash</h2>'+form(csrf,'/deposit',acct_select(accounts)+amt,'Deposit')+'</div><div class="card"><h2>Withdraw demo cash</h2>'+form(csrf,'/withdraw',acct_select(accounts)+amt,'Withdraw')+'</div></div><div class="card"><h2>Simulated card controls</h2><p class="muted">Freezing disables demo cash withdrawals from that account, not transfers or deposits.</p>'
                    for a in accounts: body+=f'<p>{esc(a["kind"])} • {esc(a["number"])} · <b>{"Frozen" if a["frozen"] else "Active"}</b></p>'+form(csrf,'/card-toggle',f'<input type="hidden" name="account" value="{a["id"]}">','Unfreeze card' if a['frozen'] else 'Freeze card')
                    body+='</div>'
                elif path=='/statement': body='<h1>Transaction statement</h1><p class="muted">Latest 200 transactions. Download the complete statement for your accounts.</p><div class="actions"><a class="btn" href="/statement.csv">Download CSV</a></div><div class="card">'+ledger_table(ledger(c,uid))+'</div>'
                elif path=='/statement.csv':
                    out=io.StringIO(); w=csv.writer(out); w.writerow(['Date UTC','Account','Type','Amount INR','Balance INR','Reference','Description'])
                    for r in ledger(c,uid,2147483647):
                        note=r['note']; note="'"+note if note.lstrip().startswith(('=','+','-','@','\t','\r')) else note
                        w.writerow([r['at'],r['number'],r['kind'],f'{r["delta"]/100:.2f}',f'{r["balance_after"]/100:.2f}',r['ref'],note])
                    self.response(out.getvalue(),typ='text/csv; charset=utf-8',extra={'Content-Disposition':'attachment; filename="bank-statement.csv"'});return
                elif path=='/loans':
                    body='<h1>Loan requests</h1><p class="muted">Demo review workflow only. Approval does not issue money or create a real loan.</p><div class="card"><h2>Request a loan</h2>'+form(csrf,'/loan',field('amount','Amount (INR)','number','min="0.01" max="100000" step="0.01"')+field('purpose','Purpose','text','maxlength="100"'),'Submit request')+'</div><div class="card"><h2>Your requests</h2>'+table(['Date','Amount','Purpose','Status'],[(r['at'],money(r['amount']),r['purpose'],r['status']) for r in c.execute('SELECT * FROM loans WHERE user_id=? ORDER BY id DESC',(uid,))])+'</div>'
                elif path=='/profile': body=f'<h1>Profile & security</h1><div class="card"><p>Username: <b>{esc(u["username"])}</b></p><p>Display name: <b>{esc(u["name"])}</b></p>'+form(csrf,'/profile',field('name','New display name','text','maxlength="60"'),'Update profile')+'</div><div class="card"><h2>Change password</h2>'+form(csrf,'/password',field('current','Current password','password')+field('new','New password (minimum 12 characters)','password','minlength="12" maxlength="128"'),'Change password')+'</div>'
                else: self.response(page('Not found','<h1>Page not found</h1>',u,csrf),404);return
            self.response(page('Dashboard',body,u,csrf,*flash))
    def do_POST(self):
        path=urlsplit(self.path).path
        if not path.startswith('/api/') or self.headers.get('X-Bank-Client')!='3':
            self.json_response({'error':'Invalid client request.'},403);return
        path=path[4:]
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<0 or n>16384: raise ValueError()
            if self.headers.get_content_type()!='application/x-www-form-urlencoded': raise ValueError()
            f={k:v[0] for k,v in parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=30).items()}
        except (ValueError,UnicodeError):
            self.json_response({'error':'Invalid request.'},400);return
        with db() as c:
            if path=='/login':
                self.sign_in(c,f);return
            sid,s=self.session()
            if not self.get_user(c,s):
                self.login_page();return
            if path!='/end-session' and not hmac.compare_digest(s['csrf'],f.get('csrf','')):
                self.json_response({'error':'Invalid or expired request. Sign in again.'},403);return
            uid=s['uid']; back='/payments'; msg='Saved.'
            try:
                c.execute('BEGIN IMMEDIATE')
                u=self.get_user(c,s)
                if not u:
                    c.rollback();self.login_page();return
                if path in ('/logout','/end-session'):
                    with SESSION_LOCK:
                        SESSIONS.pop(sid,None)
                    audit(c,uid,'Logout','Tab closed or signed out' if path=='/end-session' else 'Explicit sign out')
                    c.commit();self.json_response({'logged_out':True});return
                self.touch(s)
                if u['role']=='admin':
                    back='/admin/customers' if path.startswith('/admin/') else '/admin/loans'
                    if f.get('customer','').isdigit(): back=f"/admin/customer?id={int(f['customer'])}"
                elif path in ('/loan',): back='/loans'
                elif path in ('/password','/profile'): back='/profile'
                if u['must_change'] and path!='/password':
                    raise ValueError('Change your temporary password first.')
                if path in SENSITIVE_ACTIONS:
                    confirm_password=f.get('reauth','')
                    if len(confirm_password)>256 or not verify(confirm_password,u['password']):
                        audit(c,uid,'Password confirmation failed',path)
                        c.commit();s['flash']=('Incorrect confirmation password. No change was made.',True)
                        self.redirect(back);return
                if u['role']=='admin':
                    back,msg=admin_action(c,uid,path,f)
                elif path in ('/deposit','/withdraw','/transfer'):
                    a=own(c,uid,f.get('account')); n=amount(f.get('amount','')); ref=secrets.token_hex(8)
                    if path=='/deposit': entry(c,a['id'],n,'Deposit','Simulated cash deposit',ref)
                    elif path=='/withdraw':
                        if a['frozen']: raise ValueError('Simulated card is frozen.')
                        entry(c,a['id'],-n,'Withdrawal','Simulated cash withdrawal',ref)
                    else:
                        dest=c.execute('SELECT a.* FROM accounts a JOIN users u ON a.user_id=u.id WHERE a.number=? AND a.closed=0 AND u.blocked=0',(f.get('destination'),)).fetchone()
                        if not dest or dest['id']==a['id']: raise ValueError('Select a different valid destination account.')
                        if dest['user_id']!=uid and not c.execute('SELECT 1 FROM beneficiaries WHERE user_id=? AND account_id=?',(uid,dest['id'])).fetchone(): raise ValueError('Add the recipient as a beneficiary first.')
                        note=f.get('note','')[:100];entry(c,a['id'],-n,'Transfer sent',f'To {dest["number"]}: {note}',ref);entry(c,dest['id'],n,'Transfer received',f'From {a["number"]}: {note}',ref)
                    audit(c,uid,path[1:].title(),f'{money(n)} · {ref}');msg=f'{path[1:].title()} successful. Reference: {ref}'
                elif path=='/beneficiary':
                    a=c.execute('SELECT a.* FROM accounts a JOIN users u ON a.user_id=u.id WHERE a.number=? AND a.closed=0 AND u.blocked=0',(f.get('number'),)).fetchone(); nick=f.get('nickname','').strip()[:50]
                    if not a or a['user_id']==uid or not nick: raise ValueError('Enter a valid other demo account and nickname.')
                    c.execute('INSERT INTO beneficiaries(user_id,account_id,nickname) VALUES(?,?,?)',(uid,a['id'],nick));audit(c,uid,'Beneficiary added',a['number']);msg='Beneficiary added.'
                elif path=='/card-toggle':
                    a=own(c,uid,f.get('account'));c.execute('UPDATE accounts SET frozen=1-frozen WHERE id=?',(a['id'],));audit(c,uid,'Card toggled',a['number']);msg='Simulated card status updated.'
                elif path=='/loan':
                    back='/loans'; n=amount(f.get('amount','')); purpose=f.get('purpose','').strip()[:100]
                    if not purpose: raise ValueError('Enter a purpose.')
                    c.execute('INSERT INTO loans(user_id,at,amount,purpose) VALUES(?,?,?,?)',(uid,now(),n,purpose));audit(c,uid,'Loan requested',money(n));msg='Loan request submitted.'
                elif path=='/profile':
                    back='/profile';name=f.get('name','').strip()[:60]
                    if not name: raise ValueError('Enter a name.')
                    c.execute('UPDATE users SET name=? WHERE id=?',(name,uid));audit(c,uid,'Profile updated')
                elif path=='/password':
                    back='/profile'; pw=f.get('new','');current=f.get('current','')
                    if len(current)>256 or not verify(current,u['password']) or not 12<=len(pw)<=128 or pw==current or (u['must_change'] and f.get('confirm')!=pw): raise ValueError('Check your current password, choose a different 12–128 character password and confirm it when requested.')
                    c.execute('UPDATE users SET password=?,must_change=0,temp_expires=0,auth_version=auth_version+1 WHERE id=?',(password_hash(pw),uid));audit(c,uid,'Password changed');msg='Password changed. Other sessions signed out.'
                    with SESSION_LOCK:
                        c.commit();s['version']=u['auth_version']+1
                else: raise ValueError('Unknown action.')
                c.commit();s['flash']=(msg,False)
            except (ValueError,sqlite3.IntegrityError) as e:
                c.rollback();s['flash']=(str(e) if isinstance(e,ValueError) else 'That record already exists or is invalid.',True)
            self.redirect(back)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bind',default='127.0.0.1');p.add_argument('--port',type=int,default=8090);a=p.parse_args();init();print(f'Bank demo listening on http://{a.bind}:{a.port} (Ctrl+C to stop)',flush=True)
    try: ThreadingHTTPServer((a.bind,a.port),Handler).serve_forever()
    except KeyboardInterrupt: print('\nServer stopped.')
if __name__=='__main__': main()

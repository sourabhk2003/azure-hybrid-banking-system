from pathlib import Path
import sqlite3, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

db = sqlite3.connect(Path(__file__).with_name("practice.db"))
with db:
    db.execute("CREATE TABLE IF NOT EXISTS accounts "
               "(id INTEGER PRIMARY KEY, amount INTEGER "
               "NOT NULL CHECK(amount >= 0))")
    db.execute("INSERT OR IGNORE INTO accounts VALUES (1,1000),(2,500)")

def transfer(n):
    if not 1 <= n <= 1000:
        raise ValueError("Use 1 to 1000 whole demo units")
    with db:
        debit = db.execute("UPDATE accounts SET amount=amount-? "
                            "WHERE id=1 AND amount>=?", (n, n))
        if debit.rowcount != 1:
            raise ValueError("Insufficient funds or missing account")
        credit = db.execute("UPDATE accounts SET amount=amount+? "
                             "WHERE id=2", (n,))
        if credit.rowcount != 1:
            raise ValueError("Missing account")

class Bank(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/total":
            self.send_error(404)
            return
        row = db.execute("SELECT SUM(amount) FROM accounts").fetchone()
        body = str(row[0]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    if len(sys.argv) == 2:
        transfer(int(sys.argv[1]))
    elif len(sys.argv) != 1:
        sys.exit("Use bank.py or bank.py 25")
    else:
        HTTPServer(("127.0.0.1", 8090), Bank).serve_forever()
    print(db.execute("SELECT * FROM accounts ORDER BY id").fetchall())

from http.client import HTTPConnection, HTTPException
from wsgiref.simple_server import make_server

def read_total():
    link = HTTPConnection("bank-backend.internal", 8090, timeout=4)
    try:
        link.request("GET", "/total")
        reply = link.getresponse()
        data = reply.read(32)
        if reply.status != 200 or not data.isdigit() or len(data) > 10:
            return "502 Bad Gateway", b"Unexpected bank reply"
        return "200 OK", b"Demo bank total: " + data
    except (OSError, HTTPException):
        return "503 Service Unavailable", b"Bank unavailable"
    finally:
        link.close()

def app(env, start):
    if env["REQUEST_METHOD"] != "GET":
        status, body = "405 Method Not Allowed", b"GET only"
    elif env["PATH_INFO"] == "/health":
        status, body = "200 OK", b"Gateway ready"
    elif env["PATH_INFO"] == "/":
        status, body = read_total()
    else:
        status, body = "404 Not Found", b"Unknown page"
    start(status, [("Content-Type", "text/plain"),
                   ("Cache-Control", "no-store")])
    return [body]

if __name__ == "__main__":
    make_server("127.0.0.1", 8080, app).serve_forever()

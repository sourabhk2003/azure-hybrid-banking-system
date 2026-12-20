"""Fixed-destination gateway for the V3 lab. Deploy this file alone with requirements.txt."""
import os
from http.client import HTTPConnection, HTTPException, responses
from urllib.parse import quote
from wsgiref.simple_server import make_server

HOST = os.getenv("BANK_HOST", "bank-backend.internal")
PORT = int(os.getenv("BANK_PORT", "8090"))
ALLOWED = {"content-type", "content-disposition", "cache-control", "x-frame-options",
           "referrer-policy", "x-content-type-options", "content-security-policy"}


def app(env, start):
    def reply(code, body):
        start(f"{code} {responses[code]}", [("Content-Type", "text/plain"),
                                           ("Cache-Control", "no-store")])
        return [body]

    path = env["PATH_INFO"]
    method = env["REQUEST_METHOD"]
    if method not in ("GET", "POST"):
        return reply(405, b"GET or POST only")
    if path == "/gateway-health" and method == "GET":
        return reply(200, b"Gateway ready")
    if not path.startswith("/api/") and (method != "GET" or path not in (
            "/", "/login", "/bank-client.js", "/health")):
        return reply(404, b"Unknown route")
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return reply(400, b"Invalid length")
    if not 0 <= size <= 16384:
        return reply(413, b"Invalid body size")
    body = env["wsgi.input"].read(size) if method == "POST" and size else None
    target = quote(path)
    if env.get("QUERY_STRING"):
        target += "?" + env["QUERY_STRING"]
    headers = {name: env[key] for key, name in [
        ("HTTP_AUTHORIZATION", "Authorization"), ("HTTP_X_BANK_CLIENT", "X-Bank-Client"),
        ("CONTENT_TYPE", "Content-Type")] if env.get(key)}
    link = HTTPConnection(HOST, PORT, timeout=10)
    try:
        link.request(method, target, body, headers)
        response = link.getresponse()
        data = response.read()
        outgoing = [(k, v) for k, v in response.getheaders() if k.lower() in ALLOWED]
        start(f"{response.status} {response.reason}", outgoing)
        return [data]
    except (OSError, HTTPException):
        return reply(503, b"Bank unavailable")
    finally:
        link.close()


if __name__ == "__main__":
    make_server("127.0.0.1", 8080, app).serve_forever()

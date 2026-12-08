# servir_frontend.py
import functools
import http.server


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".css": "text/css",
        ".js": "text/javascript",
        ".html": "text/html",
    }


servidor = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 5500), functools.partial(Handler, directory="frontend")
)
print("Servindo o frontend em http://127.0.0.1:5500")
servidor.serve_forever()
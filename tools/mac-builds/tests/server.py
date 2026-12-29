"""Small HTTP server for the installer tests: serves one folder on 127.0.0.1 and can misbehave on request.

server.py <folder> <first port> <last port> <port file> <log file> <rules file>
Rules file, read at every request, one rule per line:
  cut <file name> <bytes> <times>    announce the full length, close the connection after <bytes>, <times> times
  slow <file name> <bytes>           send <bytes>, then wait up to 60 seconds
"""
import http.server
import sys
import time
from pathlib import Path

folder, first, last = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
port_file, log_file, rules_file = (Path(p) for p in sys.argv[4:7])
used = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.rsplit("/", 1)[1]
        with log_file.open("a") as log:
            log.write(f"GET {name}\n")
        path = folder / name
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        for line in rules_file.read_text().splitlines():
            rule = line.split()
            if rule[1] != name:
                continue
            if rule[0] == "cut" and used.get(line, 0) < int(rule[3]):
                used[line] = used.get(line, 0) + 1
                self.wfile.write(data[:int(rule[2])])
                self.close_connection = True
                return
            if rule[0] == "slow":
                self.wfile.write(data[:int(rule[2])])
                self.wfile.flush()
                time.sleep(60)
                return
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True   # a port that was used a moment ago is fine, one in use is not

    def handle_error(self, request, client_address):
        pass   # the client went away: part of the tests


for port in range(first, last + 1):
    try:
        server = Server(("127.0.0.1", port), Handler)
        break
    except OSError:
        continue
else:
    sys.exit(f"no free port between {first} and {last}")
port_file.write_text(str(port))
server.serve_forever()

import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LIMITED=set(sys.argv[2].split(',')) if len(sys.argv)>2 and sys.argv[2] else set()
UNTIL=time.time()+float(sys.argv[3]) if len(sys.argv)>3 else 1e18
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*a): pass
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        m=b['model']
        if m in LIMITED and time.time()<UNTIL:
            d=json.dumps({'error':{'message':'Rate limit reached for model '+m+'. Please try again in 700ms.'}}).encode()
            self.send_response(429); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(d))); self.end_headers(); self.wfile.write(d); return
        d=json.dumps({'model':m,'choices':[{'message':{'content':'from '+m}}]}).encode()
        self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(d))); self.end_headers(); self.wfile.write(d)
ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()

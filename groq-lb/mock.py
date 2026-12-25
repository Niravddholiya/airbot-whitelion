import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LIMITED=set(sys.argv[2].split(',')) if len(sys.argv)>2 and sys.argv[2] else set()
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*a): pass
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        m=b['model']
        if m in LIMITED:
            d=json.dumps({'error':{'message':'Rate limit reached for model '+m,'code':'rate_limit_exceeded'}}).encode()
            self.send_response(429); self.send_header('retry-after','7'); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(d))); self.end_headers(); self.wfile.write(d); return
        self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.send_header('Transfer-Encoding','chunked'); self.end_headers()
        for piece in ['Hello ','from ',m]:
            c=('data: '+json.dumps({'model':m,'choices':[{'delta':{'content':piece}}]})+'\n\n').encode()
            self.wfile.write(b'%x\r\n'%len(c)+c+b'\r\n'); self.wfile.flush()
        c=b'data: [DONE]\n\n'; self.wfile.write(b'%x\r\n'%len(c)+c+b'\r\n0\r\n\r\n'); self.wfile.flush()
ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()

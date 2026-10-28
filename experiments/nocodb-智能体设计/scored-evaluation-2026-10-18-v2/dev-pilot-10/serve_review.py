"""只读盲评资料服务；只绑定127.0.0.1，路由白名单隔离裁判及凭据。"""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent/'public-review'
FILES={'/':'index.html','/index.html':'index.html','/cases.json':'cases.json','/human-review.csv':'human-review.csv','/plan.schema.json':'plan.schema.json','/tools.json':'tools.json'}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        if self.headers.get('Host') not in ['127.0.0.1:15502','localhost:15502']:self.send_error(403);return
        name=FILES.get(urlsplit(self.path).path)
        if not name or not (ROOT/name).is_file():self.send_error(404);return
        body=(ROOT/name).read_bytes();self.send_response(200)
        self.send_header('Content-Type',{'html':'text/html; charset=utf-8','json':'application/json; charset=utf-8','csv':'text/csv; charset=utf-8'}[name.split('.')[-1]])
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
if __name__=='__main__':
    print('Blind review: http://127.0.0.1:15502',flush=True);ThreadingHTTPServer(('127.0.0.1',15502),Handler).serve_forever()

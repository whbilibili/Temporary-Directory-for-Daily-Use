"""Loopback-only UI/API for a single trusted local user."""
import argparse
import json
import secrets
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit
from app.core import Store,Error,ROOT


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data,ctype='application/json; charset=utf-8'):
        body=json.dumps(data,ensure_ascii=False).encode() if ctype.startswith('application/json') else data.encode()
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers();self.wfile.write(body)
    def host_ok(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        try:
            if not self.host_ok():raise Error('非法访问来源',403)
            path=urlsplit(self.path).path
            if path=='/api/session':return self.send(200,dict(token=self.server.token))
            if path=='/api/projects':return self.send(200,self.server.store.list())
            parts=path.strip('/').split('/')
            if len(parts)>=3 and parts[:2]==['api','projects']:
                pid=parts[2]
                if len(parts)==3:return self.send(200,self.server.store.get(pid))
                if len(parts)==5 and parts[3]=='artifacts':return self.send(200,self.server.store.artifact(pid,parts[4]))
                if len(parts)==4 and parts[3]=='context':return self.send(200,dict(content=self.server.store.context(pid)))
            files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
            if path in files:
                filename,ctype=files[path];return self.send(200,(ROOT/'web'/filename).read_text(),ctype)
            raise Error('页面不存在',404)
        except Error as e:self.send(e.status,dict(error=e.message))
        except (OSError,ValueError):self.send(500,dict(error='读取失败，请检查工作区文件与服务记录'))
    def do_POST(self):
        try:
            if not self.host_ok():raise Error('非法访问来源',403)
            origin=f'http://127.0.0.1:{self.server.server_port}'
            if self.headers.get('Origin')!=origin or not secrets.compare_digest(self.headers.get('X-PM-Token',''),self.server.token):raise Error('请求来源或会话校验失败，请刷新页面',403)
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise Error('仅接受JSON')
            length=int(self.headers.get('Content-Length','0'))
            if length<1 or length>600000:raise Error('请求大小非法',413)
            d=json.loads(self.rfile.read(length))
            if not isinstance(d,dict):raise Error('请求必须为对象')
            path=urlsplit(self.path).path;parts=path.strip('/').split('/');s=self.server.store
            if path=='/api/projects':return self.send(201,s.create(d.get('name'),d.get('goal')))
            if len(parts)<4 or parts[:2]!=['api','projects']:raise Error('接口不存在',404)
            pid=parts[2];action=parts[3];revision=d.get('revision')
            if action=='artifacts' and len(parts)==5:result=s.save(pid,parts[4],d.get('content'),d.get('expected_hash'),revision)
            elif action=='tasks' and len(parts)==4:result=s.add_task(pid,d.get('stage'),d.get('title'),d.get('done_when'),revision)
            elif action=='tasks' and len(parts)==5:result=s.task_state(pid,parts[4],d.get('status'),d.get('proof',''),revision)
            elif action=='evidence':result=s.add_evidence(pid,d.get('stage'),d.get('title'),d.get('kind'),d.get('locator'),d.get('note'),revision)
            elif action=='decisions':result=s.add_decision(pid,d.get('stage'),d.get('title'),d.get('rationale'),d.get('actor'),revision)
            elif action=='approve':result=s.approve(pid,d.get('stage'),d.get('reviewer'),d.get('note'),revision)
            elif action=='handoff':result=s.handoff(pid)
            else:raise Error('接口不存在',404)
            self.send(200,result)
        except Error as e:self.send(e.status,dict(error=e.message))
        except (ValueError,TypeError,KeyError):self.send(400,dict(error='请求格式不正确'))
        except OSError:self.send(500,dict(error='工作区写入失败'))


def make_server(port=4318,workspace=None):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.store=Store(workspace);server.token=secrets.token_urlsafe(32)
    return server


def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=4318);p.add_argument('--workspace');a=p.parse_args()
    server=make_server(a.port,a.workspace);print(f'AI PM Workbench: http://127.0.0.1:{server.server_port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()

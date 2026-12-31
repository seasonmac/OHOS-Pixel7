from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import time
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path=='/slow':time.sleep(2)
  data=b'{"value":42}'
  code=200
  if self.path=='/segment':
   if self.headers.get('range')!='bytes=3-7':return self.send_error(416)
   data=bytes([3,4,5,6,7]);code=206
  elif self.path=='/json':
   if self.headers.get('x-probe')!='pixel':return self.send_error(400)
  elif self.path=='/missing':code=404
  elif self.path=='/echo':
   data=self.rfile.read(int(self.headers.get('content-length',0)))
  elif self.path!='/slow':return self.send_error(404)
  self.send_response(code)
  self.send_header('Content-Length',str(len(data)))
  self.send_header('Content-Type','application/octet-stream' if code==206 else 'application/json')
  if code==206:self.send_header('Content-Range','bytes 3-7/10')
  self.end_headers()
  if self.command!='HEAD':
   try:self.wfile.write(data)
   except (BrokenPipeError,ConnectionResetError):pass
 do_POST=do_PUT=do_DELETE=do_HEAD=do_GET
ThreadingHTTPServer(('127.0.0.1',18761),Handler).serve_forever()

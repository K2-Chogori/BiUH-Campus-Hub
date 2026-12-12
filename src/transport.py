"""Adapted from BiUH自动重连/reconnect.py. No independent scheduler or log."""
import ctypes
import http.client
from html.parser import HTMLParser
import json
import os
import socket
import ssl
import struct
import subprocess
import urllib.parse

POWERSHELL = os.path.join(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
FLAGS = 0x08000000

class DNSFailure(Exception): pass
class RouteChange(Exception): pass
class NoAccount(Exception): pass

def routes_here(ip, idx):
    out = ctypes.c_ulong()
    dest = int.from_bytes(socket.inet_aton(ip), 'little')
    return ctypes.windll.iphlpapi.GetBestInterface(ctypes.c_ulong(dest), ctypes.byref(out)) == 0 and out.value == idx

def trusted(url):
    u=urllib.parse.urlsplit(url)
    return u.scheme=='https' and u.netloc.lower()=='nac.hibiuh.edu.cn:19008' and not u.fragment

def run_ps(command):
    return subprocess.check_output([POWERSHELL, '-NoProfile', '-NonInteractive', '-Command', command], creationflags=FLAGS, timeout=14, stderr=subprocess.DEVNULL).decode('utf-8-sig')

def resolve(host, dns, source):
    transaction = os.urandom(2)
    packet = transaction + b'\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00' + b''.join(bytes([len(x)]) + x.encode('ascii') for x in host.split('.')) + b'\0\0\x01\0\x01'
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((source, 0)); s.settimeout(5); s.connect((dns, 53)); s.send(packet); data = s.recv(4096)
    if data[:2] != transaction or data[3] & 15: raise ValueError('DNS 查询失败')
    pos = 12
    def skip_name(pos):
        while data[pos]:
            if data[pos] & 0xc0 == 0xc0: return pos + 2
            pos += 1 + data[pos]
        return pos + 1
    for _ in range(struct.unpack('!H', data[4:6])[0]): pos = skip_name(pos) + 4
    for _ in range(struct.unpack('!H', data[6:8])[0]):
        pos = skip_name(pos); typ, cls, ttl, size = struct.unpack('!HHIH', data[pos:pos+10]); pos += 10
        if typ == 1 and cls == 1 and size == 4: return socket.inet_ntoa(data[pos:pos+4])
        pos += size
    raise ValueError('DNS 未返回 IPv4 地址')

class BoundHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, source):
        super().__init__(host, port, timeout=12, context=ssl.create_default_context()); self.ip=ip; self.source=source
    def connect(self):
        raw = socket.create_connection((self.ip, self.port), self.timeout, (self.source, 0))
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)

def request(url, interface, method='GET', body=None, headers=None):
    u=urllib.parse.urlsplit(url)
    if u.scheme not in ('http', 'https') or not u.hostname: raise ValueError('无效网址')
    try:
        ip=resolve(u.hostname, interface['dns'], interface['ip'])
    except (OSError, ValueError, IndexError, struct.error) as exc:
        raise DNSFailure from exc
    if not routes_here(ip, interface['idx']):
        raise RouteChange
    port=u.port or (443 if u.scheme == 'https' else 80)
    conn = BoundHTTPS(u.hostname, port, ip, interface['ip']) if u.scheme == 'https' else http.client.HTTPConnection(ip, port, timeout=12, source_address=(interface['ip'], 0))
    path=urllib.parse.urlunsplit(('', '', u.path or '/', u.query, ''))
    h={'Host': u.netloc, 'User-Agent': 'BiUH-Reconnect/1.0', 'Cache-Control': 'no-cache'}
    h.update(headers or {})
    try:
        conn.request(method,path,body=body,headers=h); response=conn.getresponse()
        return response.status, dict(response.getheaders()), response.read(100000).decode('utf-8', errors='replace')
    finally: conn.close()

def probe(interface, url, expected):
    status, headers, body = request(url, interface)
    if status == 200 and body.strip() == expected: return 'online', None
    location = next((v for k,v in headers.items() if k.lower() == 'location'), '')
    if status == 200 and not location:
        class RefreshParser(HTMLParser):
            def __init__(self): super().__init__(); self.url = ''
            def handle_starttag(self, tag, attrs):
                attrs=dict(attrs)
                if tag.lower() == 'meta' and attrs.get('http-equiv', '').lower() == 'refresh':
                    value=attrs.get('content', '')
                    if ';' in value:
                        part=value.split(';', 1)[1].strip()
                        if part.lower().startswith('url='): self.url=part[4:].strip().strip('\"\'')
        parser=RefreshParser(); parser.feed(body); location=parser.url
    u=urllib.parse.urlsplit(location)
    if status in (200,301,302,303,307,308) and u.hostname == 'nac.hibiuh.edu.cn' and u.scheme == 'https' and u.port == 19008:
        return 'portal', location
    return ('server' if status >= 500 else 'unknown'), None

def login(interface, portal, campus_account, allowed):
    if not trusted(portal) or not interface.get('campus'): raise RouteChange
    if interface.get('kind')=='ethernet':
        expected='BiUH-Dorm'  # Monitor has already required a local wired binding.
    elif interface.get('kind')=='wifi' and interface.get('ssid') in ('BiUH-Dorm','BiUH-Student'):
        expected=interface['ssid']
    else:
        raise RouteChange
    def challenge(url):
        params=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query,keep_blank_values=True)
        if any(len(params.get(k,[]))>1 for k in ('ssid','uaddress','pushPageId','ac-ip')):
            raise RouteChange
        if params.get('ssid',[''])[0] not in ('',expected) or params.get('uaddress',[interface['ip']])[0]!=interface['ip']:
            raise RouteChange
        return params
    challenge(portal)
    status, headers, _ = request(portal, interface)
    location = next((v for k,v in headers.items() if k.lower() == 'location'), '')
    page=urllib.parse.urljoin(portal, location)
    u=urllib.parse.urlsplit(page)
    if status not in (301,302,303,307,308) or u.scheme != 'https' or u.hostname != 'nac.hibiuh.edu.cn' or u.port != 19008:
        raise ValueError('认证页面跳转异常')
    params=challenge(page)
    def q(name): return params.get(name, [''])[0]
    if not q('pushPageId') or not q('uaddress') or not q('ac-ip'): raise ValueError('认证页面缺少网络参数')
    if not trusted(page) or q('uaddress') != interface['ip']:
        raise RouteChange
    if not allowed(): raise RouteChange
    # The portal sends agreed=1 only after the user checks the BiUH code of practice.
    if not callable(campus_account):
        raise NoAccount
    credentials=campus_account()
    if not isinstance(credentials,dict) or not credentials.get('user') or not credentials.get('password'):
        raise NoAccount
    fields={'pushPageId':q('pushPageId'),'userName':credentials['user'],'userPass':credentials['password'], 'authType':q('authType') or '1','ssid':q('ssid'),'uaddress':q('uaddress'),'umac':q('umac'),'acip':q('ac-ip'),'esn':q('esn'),'apmac':q('apmac'),'armac':q('armac'),'accessMac':q('accessMac'),'businessType':q('businessType'),'agreed':'1','registerCode':'','dynamicValidCode':'','validCode':''}
    body=urllib.parse.urlencode(fields).encode('utf-8')
    if not allowed(): raise RouteChange
    status, _, result=request('https://nac.hibiuh.edu.cn:19008/portalauth/login',interface,'POST',body,{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','Referer':page})
    if status != 200: return 'rejected'
    try:
        response=json.loads(result)
        if not isinstance(response,dict):
            return 'invalid'
    except ValueError:
        return 'invalid'
    return str(response.get('errorcode', ''))

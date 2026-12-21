#!/usr/bin/env python3
"""Serve ChirpNote on this device. Only --gateway enables web previews."""
from __future__ import annotations

import argparse
import http.client
import ipaddress
import json
from pathlib import Path
import re
import secrets
import socket
import ssl
import time
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
MAX_INPUT = 256 * 1024
MAX_REPLY = 570
LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')


class PlainText(HTMLParser):
    """Read text only. Never load a page's scripts, images or styles."""
    SKIP = {'script', 'style', 'svg', 'template', 'noscript', 'iframe', 'canvas',
            'nav', 'footer', 'form', 'object'}
    BREAK = {'p', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'article',
             'main', 'section', 'div', 'br', 'tr', 'td', 'title'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.hidden.append(tag)
        elif not self.hidden and tag in self.BREAK:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
        elif tag in self.BREAK:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(re.sub(r'\s+', ' ', data))


def excerpt(data, mime):
    if mime == 'text/html':
        p = PlainText()
        p.feed(data)
        p.close()
        data = ''.join(p.parts)
    lines = (' '.join(line.split()) for line in data.splitlines())
    body = '\n'.join(line for line in lines if line)
    if not body:
        raise ValueError('No readable text found. Try a static public page.')
    raw = body.encode('utf-8')
    if len(raw) > MAX_REPLY:
        body = raw[:MAX_REPLY-3].decode('utf-8', errors='ignore').rstrip() + '…'
    return body


def split_public_url(url):
    if (not isinstance(url, str) or not url.isascii() or len(url) > MAX_REPLY or
            '\\' in url or any(ord(c) <= 32 or ord(c) == 127 for c in url)):
        raise ValueError('Invalid URL. Send a public HTTPS address.')
    parts = urlsplit(url)
    host = parts.hostname or ''
    if (parts.scheme != 'https' or parts.netloc.lower() not in (host, host + ':443')
            or len(host) > 253 or '.' not in host or parts.fragment
            or not all(LABEL.fullmatch(label) for label in host.split('.'))
            or host.endswith(('.localhost', '.local', '.internal', '.home.arpa'))
            or not re.fullmatch('[a-z][a-z0-9-]+', host.split('.')[-1])):
        raise ValueError('Use a public HTTPS domain on port 443 without credentials.')
    target = urlunsplit(('', '', parts.path or '/', parts.query, ''))
    return host, target


def resolve_public(host):
    # Resolve once, reject mixed public/private answers, and connect to the
    # validated address directly. Keep the original hostname for SNI and TLS.
    found = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    addresses = [row[4][0] for row in found]
    if not addresses:
        raise ValueError('The site has no IPv4 address.')
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (ip.version != 4 or not ip.is_global or ip.is_multicast or ip.is_reserved
                or ip.is_loopback or ip.is_link_local or ip.is_unspecified
                or ip in ipaddress.ip_network('192.0.0.0/24')):
            raise ValueError('Only public web hosts are permitted.')
    return addresses[0]


class PublicHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, port=443, timeout=6, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def preview(url):
    host, target = split_public_url(url)
    address = resolve_public(host)
    conn = PublicHTTPS(host, address)
    try:
        conn.request('GET', target, headers={
            'Accept': 'text/html, text/plain',
            'Accept-Encoding': 'identity',
            'User-Agent': 'ChirpNote/1.0 (text preview)',
            'Connection': 'close',
        })
        response = conn.getresponse()
        if 300 <= response.status < 400:
            raise ValueError('Redirect refused. Send the final public HTTPS URL.')
        if response.status != 200:
            raise ValueError('The site returned HTTP %s.' % response.status)
        mime = response.headers.get_content_type()
        if (mime not in ('text/html', 'text/plain') or
                response.getheader('Content-Encoding', 'identity').lower() != 'identity'):
            raise ValueError('Use an uncompressed HTML or plain-text page.')
        # Read a limited prefix. Even a small excerpt can take seconds on air.
        raw = bytearray()
        deadline = time.monotonic() + 7
        while len(raw) < MAX_INPUT:
            if time.monotonic() > deadline:
                raise ValueError('Website timed out.')
            piece = response.read1(min(16384, MAX_INPUT-len(raw)))
            if not piece:
                break
            raw.extend(piece)
        enc = response.headers.get_content_charset() or 'utf-8'
        if enc not in ('utf-8', 'utf8', 'ascii', 'us-ascii', 'iso-8859-1', 'windows-1252'):
            enc = 'utf-8'
        return excerpt(raw.decode(enc, errors='replace'), mime)
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Avoid logging URLs or messages.
        pass

    def respond(self, code, data):
        if isinstance(data, bytes):
            kind = 'text/html; charset=utf-8'
        else:
            kind = 'application/json; charset=utf-8'
            data = json.dumps(data).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Permissions-Policy', 'microphone=(self), camera=()')
        self.send_header('Content-Security-Policy',
            "default-src 'none'; script-src 'unsafe-inline' blob:; "
            "style-src 'unsafe-inline'; connect-src 'self'; worker-src blob:; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != self.server.local_host:
            return self.respond(403, {'error': 'Open the exact printed address.'})
        if self.path not in ('/', '/ChirpNote.html'):
            return self.respond(404, {'error': 'Not found.'})
        self.respond(200, self.server.page)

    def do_POST(self):
        if self.path != '/preview' or not self.server.token:
            return self.respond(404, {'error': 'Gateway is off.'})
        if (self.headers.get('Host') != self.server.local_host or
                self.headers.get('Origin') != 'http://' + self.server.local_host or
                self.headers.get('X-ChirpNote') != self.server.token or
                self.headers.get_content_type() != 'application/json' or
                self.headers.get('Transfer-Encoding')):
            return self.respond(403, {'error': 'Request refused. Reload the local page.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 4096:
                raise ValueError('Incorrect request length.')
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict) or set(request) != {'url'}:
                raise ValueError('Expected a single URL.')
            result = preview(request['url'])
        except (ValueError, RecursionError) as error:
            return self.respond(400, {'error': str(error)})
        except (OSError, http.client.HTTPException):
            return self.respond(502, {'error': 'Could not reach or verify this HTTPS page.'})
        self.respond(200, {'text': result})


def make_server(port, gateway=False):
    page = (ROOT / 'ChirpNote.html').read_text(encoding='utf-8')
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.local_host = '127.0.0.1:%d' % server.server_port
    server.token = secrets.token_urlsafe(32) if gateway else ''
    server.page = page.replace('data-gateway=""', 'data-gateway="' + server.token + '"', 1).encode('utf-8')
    return server


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gateway', action='store_true', help='allow confirmed public HTTPS text previews')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    with make_server(args.port, args.gateway) as server:
        print('Open http://%s/ on this device.' % server.local_host, flush=True)
        print('Web previews %s. Press Ctrl+C to stop.' % ('enabled' if args.gateway else 'disabled'), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


"""No outside requests. Exercise the localhost HTTP interface and stub the website."""
import http.client
import json
import socket
import sys
import threading
import unittest
from contextlib import contextmanager
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import start


@contextmanager
def local(enabled):
    with start.make_server(0, enabled) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def call(server, method='GET', path='/', overrides=None):
    con = http.client.HTTPConnection(server.local_host, timeout=3)
    headers = {'X-ChirpNote': server.token, 'Origin': 'http://' + server.local_host,
               'Content-Type': 'application/json'}
    headers.update(overrides or {})
    body = json.dumps({'url': 'https://example.com/'}) if method == 'POST' else None
    con.request(method, path, body, headers)
    reply = con.getresponse()
    result = reply.status, reply.read().decode('utf-8')
    con.close()
    return result


class GatewayTests(unittest.TestCase):
    def test_local_only(self):
        with local(False) as server:
            code, page = call(server)
            self.assertEqual(code, 200)
            self.assertIn('data-gateway=""', page)
            self.assertEqual(call(server, 'POST', '/preview')[0], 404)
            self.assertEqual(call(server, path='/start.py')[0], 404)
            self.assertEqual(call(server, overrides={'Host': 'example.com'})[0], 403)

    def test_origin_token_and_host(self):
        with local(True) as server, patch.object(start, 'preview') as fetch:
            self.assertIn('data-gateway="' + server.token + '"', call(server)[1])
            for bad in [{'X-ChirpNote': ''}, {'Host': 'example.com'},
                        {'Origin': 'https://example.com'}, {'Content-Type': 'text/plain'}]:
                self.assertEqual(call(server, 'POST', '/preview', bad)[0], 403)
            fetch.assert_not_called()
            fetch.return_value = 'Sample text'
            code, raw = call(server, 'POST', '/preview')
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(raw)['text'], 'Sample text')
            fetch.assert_called_once_with('https://example.com/')

    def test_addresses(self):
        for url in ['http://example.org/', 'https://user:pass@example.org/',
                    'https://example.org:8080/', 'https://localhost/', 'file:///a',
                    'https://127.0.0.1/', 'https://[::1]/', 'https://example.com/\r\n',
                    'https://example.com\\@localhost/', 'https://home.local/']:
            with self.assertRaises(ValueError):
                start.split_public_url(url)
        self.assertEqual(start.split_public_url('https://example.org/hi?q=test'),
                         ('example.org', '/hi?q=test'))

    def test_mixed_dns(self):
        def addr(ip):
            return (socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 443))
        for ip in ['127.0.0.1', '10.0.0.1', '169.254.169.254', '224.0.0.1', '100.64.1.1']:
            with patch.object(socket, 'getaddrinfo', return_value=[addr('1.1.1.1'), addr(ip)]):
                with self.assertRaises(ValueError):
                    start.resolve_public('example.com')

    def test_text(self):
        html = '<title>Title</title><nav>Skip</nav><script>Ignore</script><p>Hello &amp; <b>welcome</b></p>'
        self.assertEqual(start.excerpt(html, 'text/html'), 'Title\nHello & welcome')
        result = start.excerpt('🌍' * 200, 'text/plain')
        self.assertTrue(result.endswith('…'))
        self.assertLessEqual(len(result.encode()), start.MAX_REPLY)

    def test_preview_with_mock_https(self):
        with patch.object(start, 'resolve_public', return_value='1.1.1.1'), \
                patch.object(start, 'PublicHTTPS') as connection:
            r = connection.return_value.getresponse.return_value
            r.headers = Message()
            r.headers['Content-Type'] = 'text/html; charset=utf-8'
            r.getheader.return_value = 'identity'
            r.read1.side_effect = BytesIO(b'<p>Hello <strong>there</strong></p>').read1
            r.status = 200
            self.assertEqual(start.preview('https://example.org/path'), 'Hello there')
            connection.assert_called_once_with('example.org', '1.1.1.1')
            r.status = 302
            with self.assertRaisesRegex(ValueError, 'Redirect'):
                start.preview('https://example.org/')

if __name__ == '__main__':
    unittest.main()


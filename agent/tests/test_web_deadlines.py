"""Offline review regressions below HTTP Core and during HTML parsing."""
import socket
import ssl
import subprocess
import sys
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase, override_settings

from agent.tests.web_support import FetchFixture
from agent.tools.web._fetch_content import ReadableHTML
from agent.tools.web._fetch_policy import Budget, FetchRefused
from agent.tools.web._fetch_transport import DeadlineStream, mapped_errors
from agent.tools.web.fetch import fetch_page, html_to_text


class HtmlReviewTests(FetchFixture, SimpleTestCase):
    def test_implicit_head_closure_and_first_title(self):
        for html in ('<head><title>T</title><body><p>Visible</p>',
                     '<head><title>T</title><p>Visible</p>',
                     '<head><title>T<body><p>Visible</p>',
                     '<head><head><title>T</title></head><title>Ignored</title><p>Visible</p>',
                     '<title>T</title><title>Ignored</title><p>Visible</p>'):
            with self.subTest(html=html):
                self.assertEqual(html_to_text(html), 'T\nVisible')

    def test_malformed_suppression_does_not_leak(self):
        self.assertEqual(html_to_text('<head><head><style>secret</style><script>secret</script>'
                                      '<title>T</title><body><p>A &amp; B</p></head>End'),
                         'T\nA & B\nEnd')

    def test_unfinished_tokens_and_raw_text_have_a_fixed_limit(self):
        for prefix in ('<a x="', '<!--', '<script>', '<style>'):
            with self.subTest(prefix=prefix), self.assertRaises(FetchRefused):
                html_to_text(prefix + 'x' * 100000)

    def test_feed_boundaries_preserve_entities_tags_and_raw_text(self):
        text = '<p>' + 'x' * 4088 + '&amp; end</p><script>' + 's' * 10000 + '</script><p>Visible</p>'
        self.assertEqual(html_to_text(text), 'x' * 4088 + '& end\nVisible')

    def test_adversarial_documents_complete_with_generous_process_deadline(self):
        # A subprocess bounds a regression's cost: the original nested-head case
        # took 44 seconds. Django setup loads models but does no database I/O.
        script = '''
import os
os.environ.update(BASE_URL='', API_KEY='', MODEL_ID='', DJANGO_SETTINGS_MODULE='main.settings')
import django
django.setup()
from agent.tools.web.fetch import html_to_text
from agent.tools.web._fetch_policy import FetchRefused
assert html_to_text('<head>' * 200000 + '<title>x</title>' * 20000) == 'x'
for text in ('<a x="' + 'x' * 1500000, '<!--' + 'x' * 1500000,
             '<script>' + 'x' * 1500000, '<' * 1500000):
    try:
        html_to_text(text)
    except FetchRefused:
        pass
'''
        result = subprocess.run([sys.executable, '-c', script], capture_output=True, timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))

    @override_settings(AGENT={'WEB': {'fetch_timeout_s': 1}})
    def test_shared_deadline_interrupts_parsing_not_just_final_result(self):
        now, calls = [0.0], [0]
        original = ReadableHTML.handle_starttag

        def tick(parser, tag, attrs):
            now[0] += .01
            calls[0] += 1
            return original(parser, tag, attrs)

        with patch('time.monotonic', side_effect=lambda: now[0]), patch.object(
                ReadableHTML, 'handle_starttag', tick):
            with self.assertRaises(FetchRefused):
                self.fetch(handler=lambda request: httpx.Response(200,
                    text='<p>x</p>' * 10000, headers={'content-type': 'text/html'}))
        self.assertLess(calls[0], 1000)


class FakeSocket:
    def __init__(self, now, *, send_delay=.01, send_size=7, error=None, read_delay=.1):
        self.now, self.send_delay, self.send_size = now, send_delay, send_size
        self.error, self.read_delay = error, read_delay
        self.timeouts, self.written, self.closed = [], bytearray(), False
        self.response = bytearray(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\n\r\nok')

    def settimeout(self, timeout):
        self.timeout = timeout

    def setsockopt(self, *args):
        pass

    def fileno(self):
        return -1  # closed/readable sentinel; never pass a real fd to select

    def send(self, data):
        if self.send_size == 0 and self.timeouts:
            raise AssertionError('zero send must fail immediately, not spin')
        self.timeouts.append(('write', self.timeout))
        if self.error:
            raise self.error
        if self.send_delay > self.timeout:
            self.now[0] += self.timeout
            raise socket.timeout()
        self.now[0] += self.send_delay
        count = min(self.send_size, len(data))
        self.written.extend(data[:count])
        return count

    def recv(self, size):
        self.timeouts.append(('read', self.timeout))
        if self.read_delay > self.timeout:
            self.now[0] += self.timeout
            raise socket.timeout()
        self.now[0] += self.read_delay
        data = bytes(self.response[:1])  # headers drip through real HTTP Core
        del self.response[:1]
        return data

    def close(self):
        self.closed = True


class SocketDeadlineTests(SimpleTestCase):
    def exercise(self, sock, *, seconds=20, scheme='http'):
        def connect(address, timeout, **kwargs):
            self.assertEqual(address, ('93.184.216.34', 443 if scheme == 'https' else 80))
            self.assertLessEqual(timeout, seconds)
            sock.now[0] += .05
            return sock

        with patch('time.monotonic', side_effect=lambda: sock.now[0]), patch(
                'socket.create_connection', side_effect=connect), patch(
                'socket.getaddrinfo', side_effect=AssertionError('real DNS forbidden')):
            with override_settings(AGENT={'WEB': {'fetch_timeout_s': seconds}}):
                return fetch_page(f'{scheme}://example.org/page', max_chars=100,
                                  resolver=lambda host: ['93.184.216.34'])

    def test_partial_writes_expire_inside_real_syncstream(self):
        sock = FakeSocket([0.0], send_delay=.75, send_size=1)
        with self.assertRaises((httpx.WriteTimeout, FetchRefused)):
            self.exercise(sock, seconds=1)
        self.assertLessEqual(sock.now[0], 1)
        self.assertLess(sock.timeouts[1][1], sock.timeouts[0][1])
        self.assertTrue(sock.closed)

    def test_successful_partial_writes_and_header_read_progression(self):
        sock = FakeSocket([0.0])
        self.assertEqual(self.exercise(sock).text, 'ok')
        self.assertIn(b'Host: example.org\r\n', sock.written)
        values = [timeout for kind, timeout in sock.timeouts]
        self.assertTrue(all(a > b for a, b in zip(values, values[1:])))
        self.assertTrue(sock.closed)

    def test_header_drip_expires_and_closes(self):
        sock = FakeSocket([0.0], read_delay=.3)
        with self.assertRaises((httpx.ReadTimeout, FetchRefused)):
            self.exercise(sock, seconds=1)
        self.assertLessEqual(sock.now[0], 1)
        self.assertTrue(sock.closed)

    def test_tls_keeps_verified_context_and_original_sni(self):
        sock = FakeSocket([0.0])
        seen = []

        def wrap(context, raw, *, server_hostname):
            from types import SimpleNamespace
            from unittest.mock import Mock
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertIs(raw, sock)
            seen.append(server_hostname)
            sock.now[0] += .1
            wrapped = Mock(spec=ssl.SSLSocket, wraps=sock)
            wrapped._sslobj = SimpleNamespace(selected_alpn_protocol=lambda: 'http/1.1')
            return wrapped  # No real TLS/socket I/O; production upgrade path is real.

        with patch.object(ssl.SSLContext, 'wrap_socket', wrap):
            self.assertEqual(self.exercise(sock, scheme='https').text, 'ok')
        self.assertEqual(seen, ['example.org'])
        self.assertIn(b'Host: example.org\r\n', sock.written)
        self.assertTrue(sock.closed)

    def test_socket_errors_and_zero_send_map_to_httpx_and_close(self):
        from httpcore._backends.sync import SyncStream
        for error, expected in ((socket.timeout(), httpx.WriteTimeout),
                                (ssl.SSLError('failed'), httpx.WriteError),
                                (OSError('failed'), httpx.WriteError), (None, httpx.WriteError)):
            with self.subTest(error=error):
                sock = FakeSocket([0.0], error=error, send_size=0)
                with self.assertRaises(expected):
                    with mapped_errors(), patch('time.monotonic', side_effect=lambda: sock.now[0]):
                        DeadlineStream(SyncStream(sock), Budget(1)).write(b'abc')
                self.assertTrue(sock.closed)

    def test_unsupported_stream_fails_closed_without_write_fallback(self):
        import httpcore
        from unittest.mock import Mock
        stream = Mock(spec=httpcore.NetworkStream)
        stream.get_extra_info.return_value = None
        with mapped_errors(), self.assertRaises(httpcore.WriteError):
            DeadlineStream(stream, Budget(1)).write(b'abc')
        stream.write.assert_not_called()
        stream.close.assert_called_once()

    def test_sslobject_stream_cannot_bypass_encryption_via_raw_socket(self):
        import httpcore
        from unittest.mock import Mock
        sock = FakeSocket([0.0])
        stream = Mock(spec=httpcore.NetworkStream)
        stream.get_extra_info.side_effect = lambda name: sock if name == 'socket' else object()
        with self.assertRaises(httpx.WriteError), mapped_errors():
            DeadlineStream(stream, Budget(1)).write(b'secret')
        self.assertEqual(sock.written, b'')
        stream.write.assert_not_called()
        stream.close.assert_called_once()

"""HTTPX transport over HTTP Core's public network interfaces.

Every blocking connect/TLS/read/write receives the *remaining* operation budget.
No proxies, retries, UDS, HTTP/2 coalescing, or hostname connection fallback.
"""
from contextlib import contextmanager
import ipaddress
import socket
import ssl

import httpcore
import httpx


@contextmanager
def mapped_errors():
    try:
        yield
    except (httpcore.TimeoutException, httpcore.NetworkError, httpcore.ProtocolError,
            httpcore.ProxyError, httpcore.UnsupportedProtocol) as error:
        cls = getattr(httpx, type(error).__name__, httpx.TransportError)
        raise cls("Page transport failed.") from error


class DeadlineStream(httpcore.NetworkStream):
    def __init__(self, stream, budget):
        self.stream, self.budget = stream, budget

    def read(self, max_bytes, timeout=None):
        return self.stream.read(min(max_bytes, 65536), timeout=self.budget.remaining())

    def write(self, buffer, timeout=None):
        if not buffer:
            return
        try:
            # SyncStream.write resets its timeout in an internal partial-send
            # loop (httpcore 1.0.9). Use the exposed socket, never that loop.
            # A TLS-in-TLS SSLObject would expose the *unencrypted* outer socket;
            # refuse it. This backend supports direct TCP and socket TLS only.
            sock = self.stream.get_extra_info('socket')
            tls = self.stream.get_extra_info('ssl_object')
            if (not callable(getattr(sock, 'send', None)) or
                    not callable(getattr(sock, 'settimeout', None)) or
                    (tls is not None and not isinstance(sock, ssl.SSLSocket))):
                raise httpcore.WriteError('Bounded socket writes are unavailable.')
            view = memoryview(buffer)
            while view:
                sock.settimeout(self.budget.remaining())
                sent = sock.send(view[:16384])
                if sent <= 0:
                    raise httpcore.WriteError('Socket write made no progress.')
                view = view[sent:]
                self.budget.remaining()
        except socket.timeout as error:
            self.close()
            raise httpcore.WriteTimeout('Page socket write timed out.') from error
        except OSError as error:
            self.close()
            raise httpcore.WriteError('Page socket write failed.') from error
        except BaseException:
            self.close()
            raise

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        self.stream = self.stream.start_tls(ssl_context, server_hostname=server_hostname,
                                            timeout=self.budget.remaining())
        return self

    def get_extra_info(self, info):
        return self.stream.get_extra_info(info)

    def close(self):
        self.stream.close()


class DeadlineBackend(httpcore.NetworkBackend):
    def __init__(self, budget):
        self.budget = budget
        self.backend = httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        ipaddress.ip_address(host)  # Never let HTTP Core connect to a hostname.
        stream = self.backend.connect_tcp(host, port, timeout=self.budget.remaining(),
                                          local_address=local_address, socket_options=socket_options)
        return DeadlineStream(stream, self.budget)


class ResponseStream(httpx.SyncByteStream):
    def __init__(self, stream):
        self.stream = stream

    def __iter__(self):
        with mapped_errors():
            yield from self.stream

    def close(self):
        with mapped_errors():
            self.stream.close()


class DeadlineTransport(httpx.BaseTransport):
    def __init__(self, budget):
        self.pool = httpcore.ConnectionPool(network_backend=DeadlineBackend(budget),
                                            max_keepalive_connections=0, retries=0)

    def handle_request(self, request):
        core_request = httpcore.Request(
            method=request.method,
            url=httpcore.URL(scheme=request.url.raw_scheme, host=request.url.raw_host,
                             port=request.url.port, target=request.url.raw_path),
            headers=request.headers.raw, content=request.stream, extensions=request.extensions)
        with mapped_errors():
            response = self.pool.handle_request(core_request)
        return httpx.Response(response.status, headers=response.headers,
                              stream=ResponseStream(response.stream), extensions=response.extensions)

    def close(self):
        self.pool.close()

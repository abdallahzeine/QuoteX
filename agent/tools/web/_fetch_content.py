"""Bounded raw content decoding and standard-library HTML extraction."""
from html.parser import HTMLParser
import zlib

from ._fetch_policy import FetchRefused


class ReadableHTML(HTMLParser):
    blocks = set("address article aside blockquote br div dl dt dd footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section table tr td th ul".split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.title = []
        self.body = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.hidden.append(tag)
        if tag == "title" and not any(t in self.hidden for t in ("script", "style")):
            self.in_title = True
        if not self.hidden and tag in self.blocks:
            self.body.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in self.hidden:
            self.hidden = self.hidden[:self.hidden.index(tag)]
        if not self.hidden and tag in self.blocks:
            self.body.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.hidden:
            self.body.append("".join(" " if c.isspace() else c for c in data))

    def text(self):
        title = " ".join("".join(self.title).split())
        lines = [" ".join(line.split()) for line in "".join(self.body).splitlines()]
        return "\n".join(([title] if title else []) + [line for line in lines if line])


def html_to_text(html):
    parser = ReadableHTML()
    parser.feed(html)
    parser.close()
    return parser.text()


def read_content(response, limit, budget):
    encoding = response.headers.get("content-encoding", "identity").lower().strip()
    if encoding not in ("identity", "gzip", "deflate", ""):
        raise FetchRefused("Unsupported page content encoding.")
    decoder = zlib.decompressobj(31 if encoding == "gzip" else 15) if encoding in ("gzip", "deflate") else None
    data = bytearray()
    received = 0
    # Mock/preloaded responses have already been decoded by HTTPX. Real streaming
    # responses always take iter_raw so HTTPX cannot allocate an inflated bomb.
    chunks = iter([response.content]) if response.is_stream_consumed else response.iter_raw()
    if response.is_stream_consumed:
        decoder = None
    try:
        while True:
            budget.remaining()
            try:
                chunk = next(chunks)
            except StopIteration:
                break
            budget.remaining()
            received += len(chunk)
            if received > limit:
                raise FetchRefused("Page exceeds the byte limit.")
            output = decoder.decompress(chunk, limit - len(data) + 1) if decoder else chunk
            data.extend(output)
            if len(data) > limit or (decoder and decoder.unconsumed_tail):
                raise FetchRefused("Page exceeds the decompressed byte limit.")
        if decoder and (not decoder.eof or decoder.unused_data):
            raise FetchRefused("Invalid or concatenated compressed page content.")
    except zlib.error as error:
        raise FetchRefused("Invalid compressed page content.") from error
    return bytes(data)

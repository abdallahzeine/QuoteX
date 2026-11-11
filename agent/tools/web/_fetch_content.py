"""Bounded raw content decoding and standard-library HTML extraction."""
from html.parser import HTMLParser
import zlib

from ._fetch_policy import FetchRefused


class ReadableHTML(HTMLParser):
    blocks = set("address article aside blockquote br div dl dt dd footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section table tr td th ul".split())
    head_tags = set('html head title base basefont bgsound link meta noframes noscript script style template'.split())
    # Recover an omitted </title> at body/content tags, including on Python
    # versions whose HTMLParser otherwise treats title as escapable raw text.
    RCDATA_CONTENT_ELEMENTS = ('textarea',)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_head = False
        self.hidden = None
        self.title = []
        self.body = []
        self.in_title = False
        self.seen_title = False
        self.keep_title = False

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            return
        if tag not in self.head_tags:
            self.in_head = False
            self.in_title = False
        if tag == 'head':
            self.in_head = True
        if tag in ('script', 'style'):
            self.hidden = tag
        if tag == 'title':
            self.keep_title = not self.seen_title
            self.seen_title = True
            self.in_title = True
        if not self.hidden and not self.in_head and tag in self.blocks:
            self.body.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden:
                self.hidden = None
            return
        if tag == "title":
            self.in_title = False
        if tag == 'head':
            self.in_head = False
            self.in_title = False
        if not self.in_head and tag in self.blocks:
            self.body.append("\n")

    def handle_data(self, data):
        if self.hidden:
            return
        if self.in_title:
            if self.keep_title:
                self.title.append(data)
        elif not self.in_head:
            self.body.append("".join(" " if c.isspace() else c for c in data))

    def text(self):
        title = " ".join("".join(self.title).split())
        lines = [" ".join(line.split()) for line in "".join(self.body).splitlines()]
        return "\n".join(([title] if title else []) + [line for line in lines if line])


def html_to_text(html):
    return _bounded_html_to_text(html)


def _bounded_html_to_text(html, budget=None):
    """Fixed-size feeds and capped pending tokens bound HTMLParser rescans.

    Refuse an unfinished token/raw-text span above 64 KiB rather than repeatedly
    rescanning an ever-growing rawdata buffer. This also bounds malformed input.
    The public convenience function retains its one-argument contract.
    """
    parser = ReadableHTML()
    for start in range(0, len(html), 4096):
        if budget:
            budget.remaining()
        parser.feed(html[start:start + 4096])
        if len(parser.rawdata) > 65536:
            raise FetchRefused('Page HTML token exceeds the parsing limit.')
    if budget:
        budget.remaining()
    parser.close()
    text = parser.text()
    if budget:
        budget.remaining()
    return text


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

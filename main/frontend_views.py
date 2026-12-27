"""
Views that serve the built React frontend from inside Django.

The whole product runs as a single process on a single local address: Django
serves the API, the admin, the user's uploaded media, the collected static
assets (admin CSS/JS), and the built React app — all from the same origin so
the browser never sees a backend boundary and there are no cross-origin
concerns.

`serve_frontend` is wired as the catch-all route (after api/, admin/, media/,
static/). It serves any real file found in the frontend build directory (the
hashed JS/CSS bundles under /assets/, the logo under /logo/, etc.) and falls
back to index.html for everything else, which is what makes client-side
routing survive a deep-link refresh.
"""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404

# Make sure mimetypes knows the web-asset extensions we care about; Windows
# sometimes lacks .mjs/.svg/etc. defaults which would break module workers.
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
# The PDF engine and its fonts: WebAssembly streaming compilation is refused
# unless the server says application/wasm.
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")

# Files served directly from the build dir; everything else is an SPA route.
_INDEX = "index.html"


def serve_frontend(request, catch: str = ""):
    dist = Path(settings.FRONTEND_DIST_DIR).resolve()
    if not dist.is_dir():
        raise Http404(
            "Frontend build not found. Run `npm run build` in the frontend/ "
            "directory (or, for the packaged build, ensure the build is bundled)."
        )

    # Resolve the requested path under the build dir and guard against traversal.
    candidate = (dist / catch).resolve()
    try:
        candidate.relative_to(dist)
    except ValueError:
        raise Http404("Invalid path.")

    if candidate.is_file():
        ctype, _ = mimetypes.guess_type(str(candidate))
        resp = FileResponse(
            candidate.open("rb"),
            content_type=ctype or "application/octet-stream",
        )
        # Cached hashed bundles are safe to cache aggressively; index.html is
        # not, so never cache that.
        if candidate.name != _INDEX:
            resp["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp

    # SPA fallback: return index.html and let React Router handle the route.
    index = dist / _INDEX
    if not index.is_file():
        raise Http404("Frontend index.html not found in build directory.")
    return FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")

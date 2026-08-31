from django.db import transaction
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..ai_crypto import decrypt_secret
from ..froms import product_form
from ..models import Product, UserAISettings
from ..vlm_extract import extract_products_from_images
from .api_ai_settings_views import validate_ai_base_url

MAX_FILES = 10
MAX_TOTAL_BYTES = 25 * 1024 * 1024
ALLOWED_MIME = {
    "application/pdf": "pdf",
    "image/png": "png",
    "image/jpeg": "jpeg",
    "image/jpg": "jpeg",
    "image/webp": "webp",
}
ALLOWED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def _form_errors(form):
    return {field: [str(e) for e in errs] for field, errs in form.errors.items()}


def find_duplicate(*, manfacturer: str, model_number: str, name: str):
    mfg = (manfacturer or "").strip()
    model = (model_number or "").strip()
    nm = (name or "").strip()
    if mfg and model:
        hit = Product.objects.filter(
            manfacturer__iexact=mfg, model_number__iexact=model
        ).first()
        if hit:
            return {"id": hit.id, "name": hit.name}
    if mfg and nm:
        hit = Product.objects.filter(manfacturer__iexact=mfg, name__iexact=nm).first()
        if hit:
            return {"id": hit.id, "name": hit.name}
    return None


def _guess_mime(upload) -> str:
    ctype = (getattr(upload, "content_type", None) or "").split(";")[0].strip().lower()
    if ctype in ALLOWED_MIME:
        return ctype
    name = (getattr(upload, "name", "") or "").lower()
    if name.endswith(".pdf"):
        return "application/pdf"
    if name.endswith(".png"):
        return "image/png"
    if name.endswith(".webp"):
        return "image/webp"
    if name.endswith(".jpg") or name.endswith(".jpeg"):
        return "image/jpeg"
    return ctype


def _pdf_to_png_pages(data: bytes) -> list[bytes]:
    import fitz  # PyMuPDF

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        # ponytail: 2x render; drop scale if memory becomes an issue
        pages = []
        for i in range(len(doc)):
            pix = doc.load_page(i).get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            pages.append(pix.tobytes("png"))
        return pages
    finally:
        doc.close()


def _collect_images(files) -> tuple[list[tuple[str, bytes]] | None, str | None]:
    if not files:
        return None, "At least one file is required."
    if len(files) > MAX_FILES:
        return None, f"At most {MAX_FILES} files allowed."

    total = 0
    images: list[tuple[str, bytes]] = []
    for f in files:
        mime = _guess_mime(f)
        if mime not in ALLOWED_MIME:
            return None, "Only PDF, PNG, JPEG, and WebP files are allowed."
        name = (getattr(f, "name", "") or "").lower()
        if name and not any(name.endswith(ext) for ext in ALLOWED_EXT):
            return None, "Only PDF, PNG, JPEG, and WebP files are allowed."
        size = getattr(f, "size", 0) or 0
        if total + size > MAX_TOTAL_BYTES:
            return None, "Total upload size exceeds 25 MB."
        data = f.read()
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            return None, "Total upload size exceeds 25 MB."
        if mime == "application/pdf":
            try:
                pages = _pdf_to_png_pages(data)
            except Exception:
                return None, "Could not read PDF file."
            for page in pages:
                images.append(("image/png", page))
        else:
            images.append((mime if mime != "image/jpg" else "image/jpeg", data))
    if not images:
        return None, "No processable pages/images found."
    return images, None


def _user_ai_ready(user) -> tuple[dict | None, Response | None]:
    row = UserAISettings.objects.filter(user=user).first()
    if not row:
        return None, Response(
            {"detail": "Configure AI settings before importing."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    err = validate_ai_base_url(row.base_url)
    if err:
        return None, Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
    if not (row.model_id or "").strip():
        return None, Response(
            {"detail": "model_id is required in AI settings."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    key = decrypt_secret(row.encrypted_api_key)
    if not key:
        return None, Response(
            {"detail": "API key is required in AI settings."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return {
        "base_url": row.base_url.strip(),
        "model_id": row.model_id.strip(),
        "api_key": key,
    }, None


class ProductImportExtractView(APIView):
    def post(self, request):
        cfg, err = _user_ai_ready(request.user)
        if err:
            return err

        files = request.FILES.getlist("files") or request.FILES.getlist("file")
        if not files and request.FILES:
            files = list(request.FILES.values())

        images, msg = _collect_images(files)
        if msg:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        try:
            extracted = extract_products_from_images(
                images=images,
                base_url=cfg["base_url"],
                model_id=cfg["model_id"],
                api_key=cfg["api_key"],
            )
        except Exception as exc:
            # Never echo credentials; keep message actionable.
            text = str(exc).lower()
            if any(x in text for x in ("401", "403", "auth", "api key", "unauthorized")):
                return Response(
                    {"detail": "AI provider rejected the API key or request."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            if any(x in text for x in ("timeout", "timed out", "connection")):
                return Response(
                    {"detail": "AI provider unreachable. Check base_url and try again."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            return Response(
                {"detail": "AI extraction failed. Check model_id and provider support for vision + structured output."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        products = []
        for item in extracted:
            name = (item.name or "").strip()
            if not name:
                continue
            manfacturer = (item.manufacturer or "").strip()
            model_number = (item.model_number or "").strip()
            products.append(
                {
                    "name": name,
                    "description": (item.description or "").strip(),
                    "product_type": (item.product_type or "").strip(),
                    "manfacturer": manfacturer,
                    "model_number": model_number,
                    "detected_price": (item.detected_price or "").strip(),
                    "source": (item.source or "").strip(),
                    "duplicate": find_duplicate(
                        manfacturer=manfacturer,
                        model_number=model_number,
                        name=name,
                    ),
                }
            )
        return Response({"products": products})


class ProductImportCommitView(APIView):
    def post(self, request):
        raw = request.data.get("products")
        if not isinstance(raw, list) or not raw:
            return Response(
                {"detail": "products must be a non-empty list."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        forms = []
        errors = []
        for i, row in enumerate(raw):
            if not isinstance(row, dict):
                errors.append(
                    {"index": i, "fields": {"non_field_errors": ["Invalid product row."]}}
                )
                forms.append(None)
                continue
            form = product_form(data=row)
            if form.is_valid():
                forms.append(form)
            else:
                forms.append(None)
                errors.append({"index": i, "fields": _form_errors(form)})

        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            for form in forms:
                form.save()
        return Response({"created": len(forms)})


urlpatterns = [
    path(
        "api/products/import/extract/",
        ProductImportExtractView.as_view(),
        name="api_product_import_extract",
    ),
    path(
        "api/products/import/commit/",
        ProductImportCommitView.as_view(),
        name="api_product_import_commit",
    ),
]

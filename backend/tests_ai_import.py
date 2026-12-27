from decimal import Decimal
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from unittest.mock import patch

import fitz
import httpx
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

from backend.ai_crypto import decrypt_secret, encrypt_secret
from backend.models import Product, UserAISettings
from backend.vlm_extract import (
    EXTRACTION_SYSTEM,
    ExtractedProduct,
    VLMExtractionError,
    extract_products_from_images,
)

TEST_AI_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")

@override_settings(
    AI_ENCRYPTION_KEY=TEST_AI_ENCRYPTION_KEY,
    AI_ALLOW_PRIVATE_BASE_URLS=True,
)
class AISettingsApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="aiuser", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.url = reverse("api_ai_settings")

    def test_get_defaults_when_missing(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "base_url": "",
                "model_id": "",
                "has_api_key": False,
                "api_key_hint": "",
            },
        )

    def test_put_encrypts_key_and_masks_on_get(self):
        response = self.client.put(
            self.url,
            {
                "base_url": "https://api.openai.com/v1",
                "model_id": "gpt-4o",
                "api_key": "sk-test-secret-key-1234",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["has_api_key"])
        self.assertEqual(body["api_key_hint"], "...1234")
        self.assertNotIn("api_key", body)
        self.assertNotIn("sk-test-secret-key-1234", str(body))

        row = UserAISettings.objects.get(user=self.user)
        self.assertNotEqual(row.encrypted_api_key, "sk-test-secret-key-1234")
        self.assertEqual(decrypt_secret(row.encrypted_api_key), "sk-test-secret-key-1234")

        # blank/omitted key preserves existing
        response = self.client.put(
            self.url,
            {
                "base_url": "https://api.openai.com/v1",
                "model_id": "gpt-4o-mini",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        row.refresh_from_db()
        self.assertEqual(decrypt_secret(row.encrypted_api_key), "sk-test-secret-key-1234")
        self.assertEqual(row.model_id, "gpt-4o-mini")

    def test_put_rejects_credentials_in_url(self):
        response = self.client.put(
            self.url,
            {
                "base_url": "https://user:pass@api.example.com/v1",
                "model_id": "m",
                "api_key": "k",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("base_url", response.json())

    @override_settings(AI_ALLOW_PRIVATE_BASE_URLS=False)
    def test_put_rejects_private_provider_url(self):
        response = self.client.put(
            self.url,
            {
                "base_url": "https://127.0.0.1/v1",
                "model_id": "model",
                "api_key": "key",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("base_url", response.json())

    def test_first_put_requires_api_key(self):
        response = self.client.put(
            self.url,
            {
                "base_url": "https://api.openai.com/v1",
                "model_id": "gpt-4o",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("api_key", response.json())

    def test_requires_auth(self):
        anon = APIClient()
        self.assertEqual(anon.get(self.url).status_code, 403)


class ProductImportCommitTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="importer", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.url = reverse("api_product_import_commit")

    def test_commit_atomic_validation(self):
        good = {
            "name": "Widget",
            "description": "A widget",
            "product_type": "Hardware",
            "manfacturer": "ACME",
            "model_number": "W-1",
            "cost_price": "10.00",
            "selling_price": "20.00",
        }
        bad = {
            "name": "Broken",
            "description": "x",
            "product_type": "x",
            "manfacturer": "x",
            "model_number": "x",
            "cost_price": "0",
            "selling_price": "5.00",
        }
        response = self.client.post(
            self.url, {"products": [good, bad]}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertIn("errors", body)
        self.assertEqual(body["errors"][0]["index"], 1)
        self.assertEqual(Product.objects.count(), 0)

    def test_commit_creates_all(self):
        rows = [
            {
                "name": f"P{i}",
                "description": "d",
                "product_type": "t",
                "manfacturer": "M",
                "model_number": f"M-{i}",
                "cost_price": "1.00",
                "selling_price": "2.00",
            }
            for i in range(2)
        ]
        response = self.client.post(self.url, {"products": rows}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"created": 2})
        self.assertEqual(Product.objects.count(), 2)


@override_settings(
    AI_ENCRYPTION_KEY=TEST_AI_ENCRYPTION_KEY,
    AI_ALLOW_PRIVATE_BASE_URLS=True,
)
class ProductImportExtractTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="extractor", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.url = reverse("api_product_import_extract")
        UserAISettings.objects.create(
            user=self.user,
            base_url="https://api.openai.com/v1",
            model_id="gpt-4o",
            encrypted_api_key=encrypt_secret("sk-test"),
        )
        Product.objects.create(
            name="Existing Pump",
            description="d",
            product_type="Pump",
            manfacturer="Grundfos",
            model_number="CR-15",
            cost_price=Decimal("100.00"),
            selling_price=Decimal("150.00"),
        )

    def test_invalid_upload_type(self):
        f = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
        response = self.client.post(self.url, {"files": f}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_extract_maps_and_marks_duplicate(self):
        fake = [
            ExtractedProduct(
                name="Existing Pump",
                description="desc",
                product_type="Pump",
                manufacturer="grundfos",
                model_number="cr-15",
                detected_price="150",
                source="page 1",
            ),
            ExtractedProduct(
                name="New Valve",
                description="",
                product_type="",
                manufacturer="Other",
                model_number="V-1",
                detected_price="",
                source="page 1",
            ),
        ]
        png = SimpleUploadedFile(
            "scan.png",
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
            content_type="image/png",
        )
        with patch(
            "backend.views.api_product_import_views.extract_products_from_images",
            return_value=fake,
        ) as mocked:
            response = self.client.post(self.url, {"files": png}, format="multipart")
        self.assertEqual(response.status_code, 200)
        mocked.assert_called_once()
        products = response.json()["products"]
        self.assertEqual(len(products), 2)
        self.assertEqual(products[0]["manfacturer"], "grundfos")
        self.assertIsNotNone(products[0]["duplicate"])
        self.assertEqual(products[0]["duplicate"]["name"], "Existing Pump")
        self.assertIsNone(products[1]["duplicate"])

    def test_extract_requires_auth(self):
        anon = APIClient()
        response = anon.post(self.url, {}, format="multipart")
        self.assertEqual(response.status_code, 403)

    @override_settings(AI_ALLOW_PRIVATE_BASE_URLS=False)
    def test_extract_rejects_private_base_url_before_http(self):
        UserAISettings.objects.filter(user=self.user).update(
            base_url="https://127.0.0.1:9999/v1"
        )
        png = SimpleUploadedFile(
            "scan.png",
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
            content_type="image/png",
        )
        with patch(
            "backend.views.api_product_import_views.extract_products_from_images"
        ) as mocked:
            response = self.client.post(self.url, {"files": png}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertIn("public address", response.json()["detail"].lower())
        mocked.assert_not_called()

    @override_settings(DEBUG=True)
    def test_extract_end_to_end_pdf_against_local_server(self):
        captured: list[dict] = []

        def handler(path, headers, body):
            captured.append({"path": path, "headers": headers, "body": body})
            return (
                200,
                {},
                {
                    "id": "chatcmpl-local-1",
                    "object": "chat.completion",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {
                                        "products": [
                                            {
                                                "name": "Existing Pump",
                                                "description": "Centrifugal",
                                                "product_type": "Pump",
                                                "manufacturer": "Grundfos",
                                                "model_number": "CR-15",
                                                "detected_price": "$150.00",
                                                "source": "page 1",
                                            }
                                        ]
                                    }
                                ),
                            },
                            "finish_reason": "stop",
                        }
                    ],
                },
            )

        with _LocalFakeOpenAIServer(handler) as base_url:
            UserAISettings.objects.filter(user=self.user).update(
                base_url=base_url,
                model_id="qwen2.5-vl",
                encrypted_api_key=encrypt_secret("sk-local-secret-999"),
            )
            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((72, 72), "Grundfos CR-15 Pump $150.00")
            pdf_bytes = doc.tobytes()
            doc.close()

            pdf = SimpleUploadedFile(
                "quote.pdf", pdf_bytes, content_type="application/pdf"
            )
            response = self.client.post(self.url, {"files": pdf}, format="multipart")

        self.assertEqual(response.status_code, 200)
        products = response.json()["products"]
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["name"], "Existing Pump")
        self.assertEqual(products[0]["manfacturer"], "Grundfos")
        self.assertIsNotNone(products[0]["duplicate"])
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["path"], "/v1/chat/completions")
        self.assertEqual(
            captured[0]["headers"].get("authorization"), "Bearer sk-local-secret-999"
        )
        req_body = captured[0]["body"]
        self.assertEqual(req_body["model"], "qwen2.5-vl")
        self.assertEqual(req_body["temperature"], 0.0)
        self.assertFalse(req_body["stream"])
        self.assertEqual(req_body["response_format"]["type"], "json_schema")
        self.assertTrue(req_body["response_format"]["json_schema"]["strict"])
        self.assertEqual(req_body["messages"][0]["role"], "system")
        self.assertEqual(req_body["messages"][0]["content"], EXTRACTION_SYSTEM)
        user_parts = req_body["messages"][1]["content"]
        self.assertEqual(user_parts[1]["type"], "image_url")
        self.assertTrue(
            user_parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
        )

    @override_settings(DEBUG=True)
    def test_extract_maps_auth_error_without_leaking_key(self):
        secret = "sk-never-echo-this-secret-42"

        def handler(_path, _headers, _body):
            return (401, {}, {"error": {"message": f"Invalid key {secret}"}})

        with _LocalFakeOpenAIServer(handler) as base_url:
            UserAISettings.objects.filter(user=self.user).update(
                base_url=base_url,
                encrypted_api_key=encrypt_secret(secret),
            )
            png = SimpleUploadedFile(
                "scan.png",
                b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
                content_type="image/png",
            )
            response = self.client.post(self.url, {"files": png}, format="multipart")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            response.json()["detail"],
            "AI provider rejected the API key or request.",
        )
        self.assertNotIn(secret, response.content.decode("utf-8"))

    @override_settings(DEBUG=True)
    def test_extract_maps_refusal_to_extraction_failed(self):
        def handler(_path, _headers, _body):
            return (
                200,
                {},
                {
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "refusal": "Cannot process image",
                            },
                        }
                    ]
                },
            )

        with _LocalFakeOpenAIServer(handler) as base_url:
            UserAISettings.objects.filter(user=self.user).update(base_url=base_url)
            png = SimpleUploadedFile(
                "scan.png",
                b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
                content_type="image/png",
            )
            response = self.client.post(self.url, {"files": png}, format="multipart")

        self.assertEqual(response.status_code, 502)
        self.assertIn("AI extraction failed", response.json()["detail"])

    @override_settings(DEBUG=True)
    def test_extract_maps_connection_error_to_unreachable(self):
        UserAISettings.objects.filter(user=self.user).update(
            base_url="http://127.0.0.1:1/v1"
        )
        png = SimpleUploadedFile(
            "scan.png",
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
            content_type="image/png",
        )
        with patch("backend.vlm_extract.time.sleep"):
            response = self.client.post(self.url, {"files": png}, format="multipart")

        self.assertEqual(response.status_code, 502)
        self.assertIn("AI provider unreachable", response.json()["detail"])


class _LocalFakeOpenAIServer:
    """Tiny local HTTP server for testing direct httpx calls without real AI APIs."""

    def __init__(self, handler):
        self._handler = handler
        self._server = None
        self._thread = None

    def __enter__(self) -> str:
        outer_handler = self._handler

        class _RequestHandler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                body = json.loads(raw.decode("utf-8")) if raw else None
                lower_headers = {k.lower(): v for k, v in self.headers.items()}
                status_code, extra_headers, payload = outer_handler(
                    self.path, lower_headers, body
                )
                self.send_response(status_code)
                for key, value in (extra_headers or {}).items():
                    self.send_header(key, value)
                if isinstance(payload, (bytes, bytearray)):
                    encoded = bytes(payload)
                elif isinstance(payload, str):
                    encoded = payload.encode("utf-8")
                else:
                    encoded = json.dumps(payload).encode("utf-8")
                    self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def log_message(self, format, *args):  # noqa: A002
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _RequestHandler)
        port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return f"http://127.0.0.1:{port}/v1"

    def __exit__(self, exc_type, exc, tb):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)


class VlmExtractHttpTests(SimpleTestCase):
    def _sample_images(self):
        return [("image/png", b"\x89PNG\r\n\x1a\nDATA")]

    def test_strict_schema_and_response_parsing(self):
        captured = []

        def handler(path, headers, body):
            captured.append((path, headers, body))
            return (
                200,
                {},
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {
                                        "products": [
                                            {
                                                "name": "Valve X",
                                                "manufacturer": "ACME",
                                            }
                                        ]
                                    }
                                ),
                            }
                        }
                    ]
                },
            )

        with _LocalFakeOpenAIServer(handler) as base_url:
            products = extract_products_from_images(
                images=self._sample_images(),
                base_url=base_url + "/",
                model_id="gpt-4o",
                api_key="sk-secret-abc",
            )

        self.assertEqual(len(products), 1)
        self.assertEqual(products[0].name, "Valve X")
        self.assertEqual(products[0].manufacturer, "ACME")
        self.assertEqual(products[0].description, "")

        path, _headers, body = captured[0]
        self.assertEqual(path, "/v1/chat/completions")
        schema = body["response_format"]["json_schema"]["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["required"], ["products"])
        item_schema = schema["$defs"]["ExtractedProduct"]
        self.assertFalse(item_schema["additionalProperties"])
        self.assertEqual(
            set(item_schema["required"]),
            {
                "name",
                "description",
                "product_type",
                "manufacturer",
                "model_number",
                "detected_price",
                "source",
            },
        )

    def test_does_not_follow_redirects(self):
        calls = []

        def handler(path, headers, _body):
            calls.append((path, headers.get("authorization")))
            return (302, {"Location": "/v1/steal-key"}, "")

        with _LocalFakeOpenAIServer(handler) as base_url:
            with self.assertRaises(VLMExtractionError) as ctx:
                extract_products_from_images(
                    images=self._sample_images(),
                    base_url=base_url,
                    model_id="gpt-4o",
                    api_key="sk-top-secret-redirect",
                )

        self.assertEqual(len(calls), 1)
        self.assertIn("redirect", str(ctx.exception).lower())
        self.assertNotIn("sk-top-secret-redirect", str(ctx.exception))

    def test_retries_transient_server_error_and_succeeds(self):
        attempts = {"count": 0}

        def handler(_path, _headers, _body):
            attempts["count"] += 1
            if attempts["count"] < 3:
                return (503, {}, {"error": {"message": "busy"}})
            return (
                200,
                {},
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps({"products": []}),
                            }
                        }
                    ]
                },
            )

        with patch("backend.vlm_extract.time.sleep") as mocked_sleep:
            with _LocalFakeOpenAIServer(handler) as base_url:
                products = extract_products_from_images(
                    images=self._sample_images(),
                    base_url=base_url,
                    model_id="gpt-4o",
                    api_key="sk-retry-test",
                )

        self.assertEqual(products, [])
        self.assertEqual(attempts["count"], 3)
        self.assertEqual(mocked_sleep.call_count, 2)

    def test_respects_x_should_retry_false(self):
        attempts = {"count": 0}

        def handler(_path, _headers, _body):
            attempts["count"] += 1
            return (503, {"x-should-retry": "false"}, {"error": "down"})

        with patch("backend.vlm_extract.time.sleep") as mocked_sleep:
            with _LocalFakeOpenAIServer(handler) as base_url:
                with self.assertRaises(VLMExtractionError):
                    extract_products_from_images(
                        images=self._sample_images(),
                        base_url=base_url,
                        model_id="gpt-4o",
                        api_key="sk-no-retry",
                    )

        self.assertEqual(attempts["count"], 1)
        mocked_sleep.assert_not_called()

    def test_rejects_empty_content_and_invalid_json(self):
        for payload in (
            {"choices": [{"message": {"role": "assistant", "content": ""}}]},
            {"choices": [{"message": {"role": "assistant", "content": None}}]},
            {"choices": [{"message": {"role": "assistant", "content": "{broken"}}]},
            {"choices": [{"message": {"role": "assistant", "content": '{"products": [{}]}'}}]},
            {"choices": []},
        ):
            with self.subTest(payload=payload):
                with _LocalFakeOpenAIServer(lambda _p, _h, _b, pl=payload: (200, {}, pl)) as base_url:
                    with self.assertRaises(VLMExtractionError):
                        extract_products_from_images(
                            images=self._sample_images(),
                            base_url=base_url,
                            model_id="gpt-4o",
                            api_key="sk-bad-json",
                        )

    def test_timeout_error_message_matches_view_contract(self):
        def failing_transport(_request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out")

        real_client = httpx.Client

        def fake_client(*args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(failing_transport)
            return real_client(*args, **kwargs)

        with patch("backend.vlm_extract.httpx.Client", side_effect=fake_client), patch(
            "backend.vlm_extract.time.sleep"
        ):
            with self.assertRaises(VLMExtractionError) as ctx:
                extract_products_from_images(
                    images=self._sample_images(),
                    base_url="https://example.test/v1",
                    model_id="gpt-4o",
                    api_key="sk-timeout-secret",
                )

        self.assertIn("timed out", str(ctx.exception).lower())
        self.assertNotIn("sk-timeout-secret", str(ctx.exception))

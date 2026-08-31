from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

from backend.ai_crypto import decrypt_secret, encrypt_secret
from backend.models import Product, UserAISettings
from backend.vlm_extract import ExtractedProduct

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

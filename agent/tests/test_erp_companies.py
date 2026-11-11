"""Company tools, including address names, partial updates and forced deletion."""

from backend.payloads.companies import company_payload, company_stats_payload
from backend.services import companies, delivery_notes, invoices, quotes, sales_orders

from agent.tests.erp_support import DocumentTestCase


NAMES = {"add_no": "additional_number"}


class CompanyTests(DocumentTestCase):
    def test_list_pages_filters_and_maps_address_number(self):
        for index in range(11):
            companies.create_company({"name": f"Branch {index:02}", "city": "Zarqa",
                                       "add_no": str(index), "is_active": index != 0})
        for number in (1, 2, 999):
            result = self.call("company_list", {"search": "Zarqa", "status": "active", "page": number})
            self.assert_page(result, companies.list_companies("Zarqa", "active", number),
                             company_payload, "company", "company", lambda row: row["name"],
                             plural="companies", names=NAMES)
        self.assert_uses({"company_list": ("companies.list_companies",)})

    def test_list_inactive_and_no_matches(self):
        inactive = companies.create_company({"name": "Closed", "is_active": False})
        for search, status in (("", "inactive"), ("missing", "active")):
            result = self.call("company_list", {"search": search, "status": status})
            self.assert_page(result, companies.list_companies(search, status), company_payload,
                             "company", "company", lambda row: row["name"], plural="companies",
                             names=NAMES)
        self.assertFalse(companies.get_company(inactive.id).is_active)

    def test_get_with_real_document_statistics(self):
        self.create_quote()
        result = self.call("company_get", {"company_id": self.company.id})
        saved = companies.get_company(self.company.id)
        payload = {**company_payload(saved), "stats": company_stats_payload(
            companies.get_company_stats(saved.id))}
        self.assert_record(result, payload, "company", "Issuer", names=NAMES, summary=("Issuer",))
        self.assertEqual(result.content["stats"]["quotes"], {"count": 1, "total": 25.0})
        self.assert_uses({"company_get": ("companies.get_company", "companies.get_company_stats")})

    def test_get_unknown(self):
        self.assert_missing(self.call("company_get", {"company_id": 999999}), "Company")

    def test_create_maps_additional_number_and_defaults_active(self):
        result = self.call("company_create", {"name": "Branch", "additional_number": "1234",
            "email": "branch@example.test", "terms": "Net 30", "city": "Amman"})
        saved = companies.get_company(result.content["id"])
        self.assert_record(result, company_payload(saved), "company", "Branch", names=NAMES,
                           summary=("Created", "Branch"))
        self.assertEqual((saved.add_no, saved.terms, saved.is_active), ("1234", "Net 30", True))
        self.assert_uses({"company_create": ("companies.create_company",)})

    def test_create_address_validation_uses_tool_field_name(self):
        result = self.call("company_create", {"name": "Invalid", "additional_number": "x" * 51})
        self.assert_error(result)
        self.assertIn("additional_number", result.content["details"])
        self.assertNotIn("add_no", result.content["details"])
        self.assertEqual(companies.list_companies().count, 1)

    def test_update_one_field_keeps_all_other_fields_and_inactive_status(self):
        company = companies.create_company({"name": "Branch", "email": "a@example.test",
            "terms": "Net 30", "add_no": "1234", "city": "Amman", "is_active": False})
        result = self.call("company_update", {"company_id": company.id, "additional_number": "5678"})
        saved = companies.get_company(company.id)
        self.assert_record(result, company_payload(saved), "company", "Branch", names=NAMES,
                           summary=("Updated", "Branch"))
        self.assertEqual((saved.name, saved.email, saved.terms, saved.city, saved.is_active, saved.add_no),
                         ("Branch", "a@example.test", "Net 30", "Amman", False, "5678"))
        self.assert_uses({"company_update": ("companies.get_company", "companies.update_company")})

    def test_update_validation_error_uses_tool_field_name_and_keeps_the_record(self):
        result = self.call("company_update", {"company_id": self.company.id,
                                              "additional_number": "x" * 51})
        self.assert_error(result)
        self.assertIn("additional_number", result.content["details"])
        self.assertNotIn("add_no", result.content["details"])
        self.assertEqual(companies.get_company(self.company.id).add_no, None)

    def test_update_unknown(self):
        self.assert_missing(self.call("company_update", {"company_id": 999999, "city": "Amman"}), "Company")

    def test_delete_unused_without_force(self):
        result = self.call("company_delete", {"company_id": self.company.id})
        self.assert_deleted(result, "company", self.company.id, "Issuer")
        self.assert_gone(companies.get_company, self.company.id)
        self.assert_uses({"company_delete": ("companies.get_company", "companies.delete_company")})

    def test_delete_linked_without_force_returns_conflict_and_preserves_links(self):
        quote = self.create_quote()
        result = self.call("company_delete", {"company_id": self.company.id, "force": False})
        self.assert_error(result, 'Cannot delete company "Issuer" because it has linked documents.',
                          fields={"code": "restricted", "stats": {"quotes": 1, "sales_orders": 0,
                                                                    "invoices": 0}})
        self.assertEqual(quotes.get_quote(quote.id).company_profile_id, self.company.id)

    def test_force_delete_detaches_all_documents_without_deleting_them(self):
        quote = self.create_quote()
        order = sales_orders.create_sales_order_from_quote(quote.id)
        note = delivery_notes.create_delivery_note_from_sales_order(order.id)
        invoice = invoices.create_invoice_from_sales_order(order.id, note.id)
        result = self.call("company_delete", {"company_id": self.company.id, "force": True})
        self.assert_deleted(result, "company", self.company.id, "Issuer")
        self.assert_gone(companies.get_company, self.company.id)
        for document in (quotes.get_quote(quote.id), sales_orders.get_sales_order(order.id),
                         invoices.get_invoice(invoice.id)):
            self.assertIsNone(document.company_profile_id)
        self.assertEqual(delivery_notes.get_delivery_note(note.id).sales_order_id, order.id)

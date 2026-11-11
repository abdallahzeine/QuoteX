"""Customer profiles and follow-up actions through the ERP tool boundary."""

from backend.payloads.common import customer_brief
from backend.payloads.customers import customer_action_payload, customer_profile_payload
from backend.services import customers

from agent.tests.erp_support import DocumentTestCase, ref


class CustomerTests(DocumentTestCase):
    def test_search_pages_phone_filter_and_ordering(self):
        for index in range(10):
            customers.create_customer({"name": f"Buyer {index:02}", "phone": "555"})
        for page_number in (1, 2, 999):
            result = self.call("customer_search", {"search": "555", "ordering": "-name",
                                                    "page": page_number})
            self.assert_page(result, customers.list_customers("555", "-name", page_number),
                             customer_brief, "customer", "customer", lambda row: row["name"])
        self.assert_uses({"customer_search": ("customers.list_customers",)})

    def test_search_no_matches_is_an_empty_page(self):
        result = self.call("customer_search", {"search": "absent"})
        self.assert_page(result, customers.list_customers("absent"), customer_brief,
                         "customer", "customer", lambda row: row["name"])

    def test_get_profile_includes_documents_stats_and_actions(self):
        self.create_quote()
        customers.create_customer_action(self.customer.id, {"title": "Follow up"})
        result = self.call("customer_get", {"customer_id": self.customer.id})
        expected = customer_profile_payload(customers.get_customer_profile(self.customer.id))
        self.assert_success(result, "Acme", "1", "action", "document")
        self.assertEqual(result.content, expected)
        self.assertEqual(result.refs, (ref("customer", self.customer.id, "Acme"),))
        self.assertEqual(result.content["stats"]["outstanding_balance"], "0.00")
        self.assertEqual(result.content["stats"]["quotes"]["total"], "28.75")
        self.assert_uses({"customer_get": ("customers.get_customer_profile",)})

    def test_get_unknown_customer(self):
        self.assert_missing(self.call("customer_get", {"customer_id": 999999}), "Coustomer")

    def test_create_trims_name_and_saves_phone(self):
        result = self.call("customer_create", {"name": "  Buyer  ", "phone": "987"})
        saved = customers.get_customer(result.content["id"])
        self.assert_record(result, customer_brief(saved), "customer", "Buyer",
                           summary=("Created", "Buyer"))
        self.assertEqual((saved.name, saved.phone), ("Buyer", "987"))
        self.assert_uses({"customer_create": ("customers.create_customer",)})

    def test_create_blank_name_returns_validation_and_saves_nothing(self):
        result = self.call("customer_create", {"name": "  "})
        self.assert_error(result, fields={"name": ["This field is required."]})
        self.assertEqual(customers.list_customers().count, 1)

    def test_update_only_phone_preserves_name(self):
        result = self.call("customer_update", {"customer_id": self.customer.id, "phone": "456"})
        saved = customers.get_customer(self.customer.id)
        self.assert_record(result, customer_brief(saved), "customer", "Acme",
                           summary=("Updated", "Acme"))
        self.assertEqual((saved.name, saved.phone), ("Acme", "456"))
        self.assert_uses({"customer_update": ("customers.update_customer",)})

    def test_update_blank_name_returns_validation_and_keeps_the_record(self):
        result = self.call("customer_update", {"customer_id": self.customer.id, "name": "  "})
        self.assert_error(result, fields={"name": ["This field is required."]})
        self.assertEqual(customers.get_customer(self.customer.id).name, "Acme")

    def test_update_unknown_customer(self):
        self.assert_missing(self.call("customer_update", {"customer_id": 999999, "name": "X"}),
                            "Coustomer")

    def test_delete_unused_customer(self):
        result = self.call("customer_delete", {"customer_id": self.customer.id})
        self.assert_deleted(result, "customer", self.customer.id, "Acme")
        self.assert_gone(customers.get_customer, self.customer.id)
        self.assert_uses({"customer_delete": ("customers.get_customer", "customers.delete_customer")})

    def test_delete_customer_used_on_quote_is_refused(self):
        self.create_quote()
        result = self.call("customer_delete", {"customer_id": self.customer.id})
        self.assert_error(result, 'Cannot delete customer "Acme" because they have associated quotes.')
        self.assertEqual(customers.get_customer(self.customer.id).name, "Acme")

    def test_action_create_saves_all_fields_and_links_to_customer(self):
        result = self.call("customer_action_create", {"customer_id": self.customer.id,
            "title": "Call buyer", "note": "About valve", "due_date": "2026-12-01"})
        action, = customers.list_customer_actions(self.customer.id)
        self.assert_success(result, "Created", "Call buyer")
        self.assertEqual(result.content, customer_action_payload(action))
        self.assertEqual(result.refs, (ref("customer", self.customer.id, "Call buyer"),))
        self.assertEqual((action.note, action.due_date.isoformat(), action.done),
                         ("About valve", "2026-12-01", False))
        self.assert_uses({"customer_action_create": ("customers.create_customer_action",)})

    def test_action_create_unknown_customer(self):
        self.assert_missing(self.call("customer_action_create", {"customer_id": 999999,
                                                                "title": "Call"}), "Coustomer")

    def test_action_update_preserves_fields_and_null_clears_date(self):
        action = customers.create_customer_action(self.customer.id, {"title": "Call",
                                 "note": "Keep", "due_date": "2026-12-01"})
        for change in ({"done": True}, {"due_date": None}):
            result = self.call("customer_action_update", {"customer_id": self.customer.id,
                                                          "action_id": action.id, **change})
            saved, = customers.list_customer_actions(self.customer.id)
            self.assert_success(result, "Updated", "Call")
            self.assertEqual(result.content, customer_action_payload(saved))
            self.assertEqual(result.refs, (ref("customer", self.customer.id, "Call"),))
            self.assertEqual((saved.title, saved.note, saved.done), ("Call", "Keep", True))
            self.assertEqual(saved.due_date.isoformat() if saved.due_date else None,
                             None if "due_date" in change else "2026-12-01")
        self.assert_uses({"customer_action_update": ("customers.update_customer_action",)})

    def test_action_update_cannot_cross_customers(self):
        other = customers.create_customer({"name": "Other"})
        action = customers.create_customer_action(other.id, {"title": "Private"})
        self.assert_missing(self.call("customer_action_update", {"customer_id": self.customer.id,
                                         "action_id": action.id, "done": True}), "CustomerAction")
        self.assertFalse(customers.list_customer_actions(other.id)[0].done)

    def test_action_delete_reports_action_id_and_customer_url(self):
        action = customers.create_customer_action(self.customer.id, {"title": "Call"})
        result = self.call("customer_action_delete", {"customer_id": self.customer.id,
                                                     "action_id": action.id})
        self.assert_success(result, "Deleted", action.id)
        self.assertEqual(result.content, {"deleted": True, "kind": "customer_action",
                                          "id": action.id, "label": str(action.id)})
        self.assertEqual(result.refs, (ref("customer", self.customer.id, str(action.id)),))
        self.assertEqual(customers.list_customer_actions(self.customer.id), ())
        self.assert_uses({"customer_action_delete": ("customers.delete_customer_action",)})

    def test_action_delete_cannot_cross_customers(self):
        other = customers.create_customer({"name": "Other"})
        action = customers.create_customer_action(other.id, {"title": "Private"})
        self.assert_missing(self.call("customer_action_delete", {"customer_id": self.customer.id,
                                         "action_id": action.id}), "CustomerAction")
        self.assertEqual(len(customers.list_customer_actions(other.id)), 1)

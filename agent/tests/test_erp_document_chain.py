"""The whole document chain driven through the tools only, forwards and back."""

from backend.services import invoices, quotes

from agent.tests.erp_support import ErpTestCase, ref

LOCKED = "Quote is locked because it has been converted. Revert the linked documents to edit it."


class ChainTestCase(ErpTestCase):
    def ok(self, name, args=None):
        result = self.call(name, args)
        self.assertFalse(result.is_error, f"{name}: {result.content}")
        return result

    def build_quote(self):
        """Master data and a quote, created through the tools."""
        tax = self.ok("tax_create", {"name": "VAT", "rate": "0.15"}).content
        customer = self.ok("customer_create", {"name": "Acme", "phone": "123"}).content
        company = self.ok("company_create", {"name": "Issuer", "city": "Amman"}).content
        product = self.ok("product_create", {"name": "Valve", "manufacturer": "Maker",
                                             "cost_price": "8.50",
                                             "selling_price": "12.50"}).content
        quote = self.ok("quote_create", {
            "customer_id": customer["id"], "company_id": company["id"], "tax_id": tax["id"],
            "items": [{"product_id": product["id"], "quantity": 2, "unit_price": "12.50"}]}
        ).content
        self.ids = {"tax": tax["id"], "customer": customer["id"], "company": company["id"],
                    "product": product["id"], "quote": quote["id"]}
        return quote

    def build_chain(self):
        """Quote, sales order, delivery note and unpaid invoice, through the tools."""
        quote = self.build_quote()
        order = self.ok("sales_order_create", {"quote_id": quote["id"]}).content
        note = self.ok("delivery_note_create", {"source": "sales_order",
                                                "source_id": order["id"]}).content
        invoice = self.ok("invoice_create", {"source": "delivery_note",
                                             "source_id": note["id"]}).content
        self.ids.update(order=order["id"], note=note["id"], invoice=invoice["id"])
        return self.ids


class ForwardChainTests(ChainTestCase):
    def test_quote_to_paid_invoice(self):
        quote = self.build_quote()
        self.assertEqual((quote["status"], quote["total"]), ("active", "28.75"))
        accepted = self.ok("quote_set_status", {"quote_id": quote["id"], "status": "accepted"})
        self.assertEqual(accepted.content["status"], "accepted")

        created = self.ok("sales_order_create", {"quote_id": quote["id"]})
        order = created.content
        self.assertEqual(created.refs, (ref("sales_order", order["id"],
                                            order["order_number"]),))
        self.assertEqual((order["quote"]["id"], order["status"], order["total"]),
                         (quote["id"], "confirmed", "28.75"))

        made = self.ok("delivery_note_create", {"source": "sales_order",
                                                "source_id": order["id"]})
        note = made.content
        self.assertEqual(made.refs, (ref("delivery_note", note["id"],
                                         note["delivery_number"]),))
        self.assertEqual((note["status"], note["sales_order"]["id"]), ("pending", order["id"]))
        delivered = self.ok("delivery_note_set_status", {
            "delivery_note_id": note["id"], "status": "delivered", "received_by": "Sam"})
        self.assertEqual((delivered.content["status"], delivered.content["received_by"]),
                         ("delivered", "Sam"))

        billed = self.ok("invoice_create", {"source": "delivery_note",
                                            "source_id": note["id"]})
        invoice = billed.content
        self.assertEqual(billed.refs, (ref("invoice", invoice["id"],
                                           invoice["invoice_number"]),))
        self.assertEqual((invoice["status"], invoice["total"], invoice["sales_order"]["id"],
                          invoice["delivery_note"]["id"]),
                         ("unpaid", "28.75", order["id"], note["id"]))
        paid = self.ok("invoice_set_payment", {"invoice_id": invoice["id"], "paid": True,
                                               "payment_method": "bank transfer",
                                               "payment_reference": "TR-1"})
        self.assertEqual((paid.content["status"], paid.content["payment_method"]),
                         ("paid", "bank transfer"))
        self.ok("sales_order_set_status", {"sales_order_id": order["id"],
                                           "status": "fulfilled"})

        # Every tool sees the same chain afterwards.
        full_quote = self.ok("quote_get", {"quote_id": quote["id"]}).content
        self.assertEqual(full_quote["sales_order"]["id"], order["id"])
        # The quote lists only documents made directly from it; these hang off the order.
        self.assertEqual((full_quote["delivery_notes"], full_quote["invoices"]), ([], []))
        order_now = self.ok("sales_order_get", {"sales_order_id": order["id"]}).content
        self.assertEqual((order_now["status"], order_now["invoice"]["id"]),
                         ("fulfilled", invoice["id"]))
        self.assertEqual([n["id"] for n in order_now["delivery_notes"]], [note["id"]])
        self.assertEqual(self.ok("invoice_list", {"status": "paid"}).content["count"], 1)
        self.assertEqual(self.ok("invoice_list", {"status": "unpaid"}).content["count"], 0)
        self.assertEqual(self.ok("delivery_note_list", {"status": "delivered"})
                         .content["count"], 1)
        profile = self.ok("customer_get", {"customer_id": self.ids["customer"]}).content
        self.assertEqual(profile["stats"]["invoices"]["paid"], 1)
        self.assertEqual(profile["stats"]["outstanding_balance"], "0.00")
        self.assertEqual(profile["stats"]["total_documents"], 4)
        self.assertEqual(self.ok("company_get", {"company_id": self.ids["company"]})
                         .content["stats"]["invoices"], {"count": 1, "total": 25.0, "paid": 1})

    def test_unpaid_invoices_count_as_outstanding_for_the_customer(self):
        ids = self.build_chain()
        profile = self.ok("customer_get", {"customer_id": ids["customer"]}).content
        self.assertEqual(profile["stats"]["outstanding_balance"], "28.75")
        self.ok("invoice_set_payment", {"invoice_id": ids["invoice"], "paid": True})
        profile = self.ok("customer_get", {"customer_id": ids["customer"]}).content
        self.assertEqual(profile["stats"]["outstanding_balance"], "0.00")

    def test_converted_documents_lock_their_sources(self):
        ids = self.build_chain()
        args = {"quote_id": ids["quote"], "customer_id": ids["customer"],
                "company_id": ids["company"], "tax_id": ids["tax"], "items": [
                    {"product_id": ids["product"], "quantity": 1, "unit_price": "1.00",
                     "cost_price": "0.50"}]}
        self.assertEqual(self.call("quote_update", args).content["error"], LOCKED)
        self.assertTrue(self.call("quote_delete", {"quote_id": ids["quote"]}).is_error)
        self.assertEqual(self.call("sales_order_create", {"quote_id": ids["quote"]})
                         .content["details"], {"sales_order": ids["order"]})
        self.assertEqual(self.call("invoice_create", {"source": "quote",
                                                      "source_id": ids["quote"]})
                         .content["details"], {"invoice": ids["invoice"]})
        blocked = self.call("product_delete", {"product_ids": [ids["product"]]})
        self.assertEqual(blocked.content, {"deleted": 0, "blocked": 1, "not_found": 0})
        in_use = self.call("customer_delete", {"customer_id": ids["customer"]})
        self.assertTrue(in_use.is_error)
        self.assertEqual(self.call("tax_delete", {"tax_id": ids["tax"]}).is_error, True)
        self.assertEqual(self.call("company_delete", {"company_id": ids["company"]})
                         .content["details"]["code"], "restricted")


class RevertChainTests(ChainTestCase):
    def test_reverting_in_the_allowed_order_unlocks_the_quote_step_by_step(self):
        ids = self.build_chain()
        self.ok("invoice_set_payment", {"invoice_id": ids["invoice"], "paid": True})

        self.ok("invoice_revert", {"invoice_id": ids["invoice"]})
        self.assertEqual(self.call("invoice_get", {"invoice_id": ids["invoice"]})
                         .content["error"], "No Invoice matches the given query.")
        note = self.ok("delivery_note_get", {"delivery_note_id": ids["note"]}).content
        self.assertEqual(note["invoices"], [])

        self.ok("delivery_note_revert", {"delivery_note_id": ids["note"]})
        order = self.ok("sales_order_get", {"sales_order_id": ids["order"]}).content
        self.assertEqual((order["delivery_notes"], order["invoice"]), ([], None))
        self.assertTrue(self.call("delivery_note_get",
                                  {"delivery_note_id": ids["note"]}).is_error)

        reverted = self.ok("sales_order_revert", {"sales_order_id": ids["order"]})
        self.assertIsNone(reverted.content["quote"]["sales_order"])
        self.assertEqual(reverted.content["quote"]["id"], ids["quote"])
        self.assertTrue(self.call("sales_order_get", {"sales_order_id": ids["order"]}).is_error)

        edited = self.ok("quote_update", {
            "quote_id": ids["quote"], "customer_id": ids["customer"],
            "company_id": ids["company"], "tax_id": ids["tax"], "items": [
                {"product_id": ids["product"], "quantity": 5, "unit_price": "12.50",
                 "cost_price": "8.50"}]})
        self.assertEqual(edited.content["total"], "71.88")  # 62.50 plus the kept 15% tax
        self.ok("quote_delete", {"quote_id": ids["quote"]})
        self.assertEqual(quotes.list_quotes().count, 0)
        self.assertEqual(invoices.list_invoices().count, 0)

    def test_reverting_the_sales_order_first_removes_everything_below_it(self):
        ids = self.build_chain()
        self.ok("sales_order_revert", {"sales_order_id": ids["order"]})
        for tool, key, arg in (("delivery_note_get", "note", "delivery_note_id"),
                               ("invoice_get", "invoice", "invoice_id")):
            self.assertTrue(self.call(tool, {arg: ids[key]}).is_error, tool)
        self.assertEqual(self.ok("quote_get", {"quote_id": ids["quote"]}).content["status"],
                         "active")

    def test_a_reverted_quote_can_walk_the_chain_again(self):
        ids = self.build_chain()
        self.ok("sales_order_revert", {"sales_order_id": ids["order"]})
        order = self.ok("sales_order_create", {"quote_id": ids["quote"]}).content
        note = self.ok("delivery_note_create", {"source": "sales_order",
                                                "source_id": order["id"]}).content
        invoice = self.ok("invoice_create", {"source": "sales_order",
                                             "source_id": order["id"],
                                             "delivery_note_id": note["id"]}).content
        self.assertEqual(invoice["delivery_note"]["id"], note["id"])
        self.assertNotEqual(order["id"], ids["order"])

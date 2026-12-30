"""bench --site <test site> run-tests --app procureawesome"""

import json
import random
import subprocess
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from procureawesome import account, api, grid, items, pricing, schedule
from procureawesome.setup import install

PO, PR, PI = "Purchase Order", "Purchase Receipt", "Purchase Invoice"
CO = "PA Test Store"


def make(doctype, name, **values):
	if frappe.db.exists(doctype, name):
		return name
	return frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True).name


class TestFlow(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		make("Company", CO, company_name=CO, abbr="PATS", default_currency="PKR", country="Pakistan",
			create_chart_of_accounts_based_on="Standard Template", chart_of_accounts="Standard")  # fmt: skip
		cls.wh = make("Warehouse", "PA Main - PATS", warehouse_name="PA Main", company=CO)
		cls.wh2 = make("Warehouse", "PA Other - PATS", warehouse_name="PA Other", company=CO)
		root = frappe.db.get_value("Item Group", {"is_group": 1, "parent_item_group": ["in", ["", None]]})
		for group in ("PA Allowed", "PA Blocked"):
			make("Item Group", group, item_group_name=group, parent_item_group=root)
		if not frappe.db.exists("UOM", "Carton"):
			make("UOM", "Carton", uom_name="Carton")
		sgroup = frappe.db.get_value("Supplier Group", {"is_group": 0}) or make(
			"Supplier Group", "PA SG", supplier_group_name="PA SG")  # fmt: skip
		for s in ("PA Vendor", "PA Vendor 2"):
			make("Supplier", s, supplier_name=s, supplier_group=sgroup)
		for i in range(1, 4):
			make("Item", f"PA Item {i}", item_code=f"PA Item {i}", item_group="PA Allowed", stock_uom="Nos", is_stock_item=1,
				barcodes=[{"barcode": f"PATEST{i}"}], uoms=[{"uom": "Carton", "conversion_factor": 12}])  # fmt: skip
		make("Item", "PA Blocked Item", item_code="PA Blocked Item", item_group="PA Blocked", stock_uom="Nos")
		for pl, kind in (("PA Buying", "buying"), ("PA Sale", "selling"), ("PA MRP", "selling")):
			make("Price List", pl, price_list_name=pl, currency="PKR", enabled=1, **{kind: 1})
		for pl, rate in (("PA Buying", 88.33), ("PA Sale", 110), ("PA MRP", 120)):
			if not frappe.db.exists("Item Price", {"item_code": "PA Item 1", "price_list": pl}):
				frappe.get_doc({"doctype": "Item Price", "item_code": "PA Item 1", "price_list": pl, "price_list_rate": rate}).insert()
		if not frappe.db.exists("User", "pa.buyer@example.com"):
			frappe.get_doc({"doctype": "User", "email": "pa.buyer@example.com", "first_name": "Buyer", "send_welcome_email": 0,
				"roles": [{"role": r} for r in ("Purchase User", "Purchase Manager", "Stock User", "Accounts User", "Item Manager")]}).insert()  # fmt: skip

	def setUp(self):
		frappe.set_user("Administrator")
		self.profile = "PA Profile"
		frappe.delete_doc_if_exists("Procurement Profile", self.profile, force=1)
		self.set_profile()

	def tearDown(self):
		frappe.set_user("Administrator")

	def set_profile(self, **values):
		if frappe.db.exists("Procurement Profile", self.profile):
			doc = frappe.get_doc("Procurement Profile", self.profile)
		else:
			doc = frappe.new_doc("Procurement Profile", __newname=self.profile, company=CO, allow_cancel=1,
				buying_price_list="PA Buying", sale_price_list="PA Sale", mrp_price_list="PA MRP")  # fmt: skip
			doc.append("users", {"user": "pa.buyer@example.com"})
			doc.append("warehouses", {"warehouse": self.wh, "is_default": 1})
			doc.append("item_groups", {"item_group": "PA Allowed"})
		doc.update(values)
		doc.save()
		frappe.set_user("pa.buyer@example.com")

	def as_admin(self, **values):
		frappe.set_user("Administrator")
		self.set_profile(**values)

	def order(self, rows=((1, 10),), submit=1, **header):
		doc = {"doctype": PO, "company": CO, "supplier": "PA Vendor", "currency": "PKR", "conversion_rate": 1,
			"transaction_date": nowdate(), "schedule_date": nowdate(), "set_warehouse": self.wh, "items": [], **header}  # fmt: skip
		for n, qty, *extra in rows:
			doc["items"].append({"item_code": f"PA Item {n}", "qty": qty, "uom": "Nos", "conversion_factor": 1,
				"unit_price": 100, "discount_percentage_up": 10, "gst_": 18, "tax_on": "DA", "discount_on": "GA", **(extra[0] if extra else {})})  # fmt: skip
		return api.save_doc(self.profile, json.dumps(doc), submit)

	def next(self, target, *docs, submit=1, edit=None):
		packed = api.make_next(self.profile, target, json.dumps([{"doctype": d["doctype"], "name": d["name"]} for d in docs]))
		doc = json.loads(frappe.as_json(packed["doc"]))
		if edit:
			edit(doc)
		doc["bill_no"] = frappe.generate_hash(length=6)
		return api.save_doc(self.profile, json.dumps(doc), submit)

	def stock(self, item="PA Item 1"):
		return flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": self.wh}, "actual_qty"))

	# ------------------------------------------------------------------ flow
	def test_receipt_flow(self):
		before = self.stock()
		po = self.order()
		self.assertEqual(po["next"], PR)
		row = po["doc"]["items"][0]
		self.assertAlmostEqual(row["rate"], 106.2)  # 100 - 10% + 18%
		self.assertAlmostEqual(po["doc"]["grand_total"], 1062)

		pr = self.next(PR, po["doc"], edit=lambda d: d["items"][0].update(qty=4))
		self.assertEqual(self.stock(), before + 4)
		self.assertAlmostEqual(pr["doc"]["items"][0]["gst_amount"], 64.8)
		self.assertAlmostEqual(pr["doc"]["gst_amount"], 64.8)
		self.assertEqual(pr["next"], PI)
		pi = self.next(PI, pr["doc"])
		self.assertEqual(pi["doc"]["update_stock"], 0)
		self.assertAlmostEqual(pi["doc"]["grand_total"], 424.8)
		self.assertEqual(self.stock(), before + 4)

		pr2 = self.next(PR, po["doc"])
		self.assertEqual(pr2["doc"]["items"][0]["qty"], 6)
		self.next(PI, pr2["doc"])
		self.assertEqual(frappe.db.get_value(PO, po["doc"]["name"], "status"), "Completed")

	def test_bypass_flow(self):
		self.as_admin(bypass_purchase_receipt=1)
		before = self.stock()
		po = self.order()
		self.assertEqual(po["next"], PI)
		self.assertRaises(frappe.ValidationError, self.next, PR, po["doc"])
		pi = self.next(PI, po["doc"])
		self.assertEqual(pi["doc"]["update_stock"], 1)
		self.assertEqual(self.stock(), before + 10)
		self.assertEqual(frappe.db.get_value(PO, po["doc"]["name"], "status"), "Completed")

	def test_switching_to_bypass_does_not_double_stock(self):
		before = self.stock()
		po = self.order()
		pr = self.next(PR, po["doc"], edit=lambda d: d["items"][0].update(qty=4))
		self.as_admin(bypass_purchase_receipt=1)
		pi = self.next(PI, po["doc"])
		self.assertEqual(pi["doc"]["items"][0]["qty"], 6)
		self.assertEqual(self.stock(), before + 10)
		from_receipt = self.next(PI, pr["doc"])
		self.assertEqual(from_receipt["doc"]["update_stock"], 0)
		self.assertEqual(self.stock(), before + 10)

	def test_invoice_from_two_receipts(self):
		a = self.next(PR, self.order()["doc"])
		b = self.next(PR, self.order(rows=((2, 5),))["doc"])
		pi = self.next(PI, a["doc"], b["doc"])
		self.assertEqual(len(pi["doc"]["items"]), 2)
		self.assertAlmostEqual(pi["doc"]["grand_total"], 1062 + 531)

	def test_order_discount_is_used_once(self):
		po = self.order(discount_amount=100)
		self.assertAlmostEqual(po["doc"]["grand_total"], 962)
		a = self.next(PR, po["doc"], edit=lambda d: d["items"][0].update(qty=4))
		b = self.next(PR, po["doc"])
		self.assertAlmostEqual(a["doc"]["grand_total"] + b["doc"]["grand_total"], 962)

	def discount_to_account(self, on=1, **values):
		frappe.set_user("Administrator")
		root = frappe.db.get_value("Account", {"company": CO, "root_type": "Income", "is_group": 1, "parent_account": ["is", "set"]})
		self.account = make("Account", "Discount on Purchase - PATS", account_name="Discount on Purchase", company=CO, parent_account=root)
		self.set_profile(discount_in_taxes=on, discount_account=self.account, **values)

	def discount_row(self, doc):
		return [(t["category"], t["add_deduct_tax"], t["charge_type"], t["tax_amount"]) for t in doc["taxes"] if t["account_head"] == self.account]

	def test_order_discount_in_taxes_table(self):
		self.discount_to_account()
		po = self.order(discount_amount=100)["doc"]
		stored = frappe.get_doc(PO, po["name"])
		self.assertEqual((stored.discount_amount, stored.additional_discount_percentage), (0, 0))
		self.assertEqual(self.discount_row(po), [("Total", "Deduct", "Actual", 100)])
		self.assertEqual((stored.total, stored.grand_total, stored.items[0].net_rate), (1062, 962, 106.2))
		self.assertTrue(stored.taxes[0].cost_center)
		self.assertEqual(po["discount_amount"], 100)  # what the screen shows

		first = self.next(PR, po, edit=lambda d: (d["items"][0].update(qty=4), d.update(discount_amount=40)))["doc"]
		self.assertAlmostEqual(first["grand_total"], 384.8)
		second = self.next(PR, po)["doc"]
		self.assertEqual(self.discount_row(second), [("Total", "Deduct", "Actual", 60)])
		self.assertAlmostEqual(first["grand_total"] + second["grand_total"], 962)
		pi = self.next(PI, first, second)["doc"]
		self.assertEqual(self.discount_row(pi), [("Total", "Deduct", "Actual", 100)])
		self.assertAlmostEqual(pi["grand_total"], 962)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("GL Entry", {"voucher_no": pi["name"], "account": self.account}, "credit"), 100)
		self.assertEqual(frappe.db.get_value("GL Entry", {"voucher_no": pi["name"], "account": ["like", "Creditors%"]}, "credit"), 962)

	def test_discount_row_on_bypass_edit_and_percent(self):
		self.discount_to_account(bypass_purchase_receipt=1)
		draft = self.order(submit=0, additional_discount_percentage=10)["doc"]
		self.assertEqual(self.discount_row(draft), [("Total", "Deduct", "Actual", 106.2)])
		draft = api.save_doc(self.profile, frappe.as_json({**draft, "discount_amount": 62}))["doc"]
		self.assertEqual((self.discount_row(draft), draft["grand_total"]), ([("Total", "Deduct", "Actual", 62)], 1000))
		draft = api.save_doc(self.profile, frappe.as_json(draft), 1)["doc"]
		pi = self.next(PI, draft)["doc"]
		self.assertEqual((pi["update_stock"], pi["grand_total"], self.discount_row(pi)), (1, 1000, [("Total", "Deduct", "Actual", 62)]))
		self.assertRaises(frappe.ValidationError, self.order, discount_amount=5000)
		none = self.order(submit=0)["doc"]
		self.assertEqual(self.discount_row(none), [])

	def test_switching_the_discount_setting(self):
		self.discount_to_account(on=0)
		old = self.order(discount_amount=100)["doc"]
		self.assertEqual((self.discount_row(old), frappe.db.get_value(PO, old["name"], "discount_amount")), ([], 100))
		self.discount_to_account()
		a = self.next(PR, old, edit=lambda d: d["items"][0].update(qty=4))["doc"]
		b = self.next(PR, old)["doc"]
		self.assertEqual((self.discount_row(a), self.discount_row(b)), ([("Total", "Deduct", "Actual", 100)], []))
		po = self.order(discount_amount=100)["doc"]
		self.discount_to_account(on=0)
		pr = self.next(PR, po)["doc"]
		self.assertEqual((self.discount_row(pr), pr["grand_total"]), ([], 962))

	def test_discount_row_keeps_the_tax_template(self):
		self.discount_to_account()
		frappe.set_user("Administrator")
		frappe.db.set_single_value("Accounts Settings", "add_taxes_from_taxes_and_charges_template", 1)
		template = frappe.get_doc({"doctype": "Purchase Taxes and Charges Template", "title": "PA Freight", "company": CO,
			"taxes": [{"category": "Total", "add_deduct_tax": "Add", "charge_type": "On Net Total", "rate": 1, "description": "Freight",
			"account_head": frappe.db.get_value("Account", {"company": CO, "account_name": "Freight and Forwarding Charges"})}]}).insert()  # fmt: skip
		self.set_profile()
		plain = self.order(submit=0, taxes_and_charges=template.name)
		both = self.order(submit=0, taxes_and_charges=template.name, discount_amount=100)
		self.assertAlmostEqual(plain["doc"]["grand_total"], 1072.62)
		self.assertAlmostEqual(plain["doc"]["grand_total"] - both["doc"]["grand_total"], 100)
		self.assertAlmostEqual(both["other_taxes"], 10.62)
		self.assertEqual(len(both["doc"]["taxes"]), 2)

	def test_direct_documents(self):
		def direct(doctype, **extra):
			return api.save_doc(self.profile, json.dumps({"doctype": doctype, "company": CO, "supplier": "PA Vendor", "currency": "PKR",
				"conversion_rate": 1, "set_warehouse": self.wh, "bill_no": frappe.generate_hash(length=6), **extra,
				"items": [{"item_code": "PA Item 3", "qty": 2, "uom": "Nos", "conversion_factor": 1, "unit_price": 50}]}), 1)  # fmt: skip

		self.assertRaises(frappe.PermissionError, direct, PR)
		self.assertRaises(frappe.PermissionError, direct, PI)
		self.as_admin(allow_direct_receipt=1, allow_direct_invoice=1)
		before = self.stock("PA Item 3")
		direct(PR)
		self.assertEqual(self.stock("PA Item 3"), before + 2)
		self.assertEqual(direct(PI, update_stock=1)["doc"]["update_stock"], 0)
		self.as_admin(bypass_purchase_receipt=1)
		self.assertEqual(direct(PI, update_stock=1)["doc"]["update_stock"], 1)
		self.assertEqual(direct(PI, update_stock=0)["doc"]["update_stock"], 0)
		self.assertEqual(self.stock("PA Item 3"), before + 4)

	def test_cannot_skip_receipt_by_hand(self):
		po = self.order()["doc"]
		doc = {"doctype": PI, "company": CO, "supplier": "PA Vendor", "currency": "PKR", "conversion_rate": 1, "set_warehouse": self.wh,
			"update_stock": 1, "items": [{"item_code": "PA Item 1", "qty": 1, "uom": "Nos", "conversion_factor": 1, "unit_price": 1,
			"purchase_order": po["name"], "po_detail": po["items"][0]["name"]}]}  # fmt: skip
		self.assertRaises(frappe.PermissionError, api.save_doc, self.profile, json.dumps(doc))

	# ------------------------------------------------------------------ GST and FED
	def taxes_to_accounts(self, on=1, perpetual=1, **values):
		frappe.set_user("Administrator")
		root = frappe.db.get_value("Account", {"company": CO, "root_type": "Asset", "is_group": 1, "parent_account": ["is", "set"]})
		self.gst, self.fed = (make("Account", f"{n} - PATS", account_name=n, company=CO, parent_account=root) for n in ("PA Input GST", "PA FED"))
		frappe.db.set_value("Company", CO, "enable_perpetual_inventory", perpetual)
		frappe.clear_cache(doctype="Company")
		frappe.local.enable_perpetual_inventory = {}  # ERPNext keeps it for the request
		self.set_profile(gst_in_taxes=on, fed_in_taxes=on, gst_account_head=self.gst, fed_account_head=self.fed, **values)

	def ledger(self, name):
		out = {}
		for r in frappe.db.get_all("GL Entry", {"voucher_no": name, "is_cancelled": 0}, ["account", "debit", "credit"]):
			out[r.account] = flt(out.get(r.account, 0) + r.debit - r.credit, 2)
		return out

	# 18% on 100 - 10%; GST inside an M.R.P of 150; no tax at all
	MIXED = ((1, 10, {"advance_tax": 2}), (2, 7, {"tax_on": "MRP", "maximum_retail_price": 150, "special_discount": 3}), (3, 3, {"gst_": 0}))

	def test_gst_and_fed_in_taxes_table(self):
		self.taxes_to_accounts(bypass_purchase_receipt=1)
		plain = self.order(rows=self.MIXED, submit=0)["doc"]
		po = self.order(rows=self.MIXED)
		self.assertEqual(po["other_taxes"], 0)
		po = po["doc"]
		row = {t["procure_tax"]: t for t in po["taxes"]}
		self.assertEqual(list(row), ["GST", "FED"])
		for kind, total, account in (("GST", po["gst_amount"], self.gst), ("FED", po["fed_amount"], self.fed)):
			t = row[kind]
			self.assertEqual((t["included_in_print_rate"], t["category"], t["add_deduct_tax"], t["account_head"]), (1, "Total", "Add", account))
			self.assertEqual(t["cost_center"], frappe.db.get_value("Company", CO, "cost_center"))
			self.assertAlmostEqual(t["tax_amount"], total, 2)
		self.assertAlmostEqual(po["grand_total"], po["total"], 2)  # nothing on top
		self.assertAlmostEqual(po["grand_total"], plain["grand_total"], 2)
		# every item is split by its own tax, not by an average
		self.assertAlmostEqual(po["items"][0]["net_amount"], 900, 1)
		self.assertAlmostEqual(po["items"][2]["net_amount"], 270, 2)
		self.assertAlmostEqual(po["items"][0]["rate"], 108.324, 1)

		pi = self.next(PI, po)["doc"]
		gl = self.ledger(pi["name"])
		self.assertAlmostEqual(gl[self.gst], po["gst_amount"], 2)
		self.assertAlmostEqual(gl[self.fed], po["fed_amount"], 2)
		stock = sum(v for k, v in gl.items() if k.startswith("Stock In Hand"))
		self.assertAlmostEqual(stock, pi["net_total"], 1)
		self.assertAlmostEqual(sum(gl.values()), 0, 2)

	def test_gst_with_partial_receipts_and_discount_account(self):
		self.discount_to_account()
		self.taxes_to_accounts()
		po = self.order(rows=self.MIXED, discount_amount=50)["doc"]
		self.assertAlmostEqual(po["grand_total"], po["total"] - 50, 2)
		self.assertAlmostEqual(next(t for t in po["taxes"] if t["procure_tax"] == "GST")["tax_amount"], po["gst_amount"], 2)
		first = self.next(PR, po, edit=lambda d: d["items"][0].update(qty=4))["doc"]
		second = self.next(PR, po)["doc"]
		self.assertAlmostEqual(first["gst_amount"] + second["gst_amount"], po["gst_amount"], 2)
		pi = self.next(PI, first, second)["doc"]
		self.assertAlmostEqual(pi["grand_total"], po["grand_total"], 1)
		self.assertAlmostEqual(self.ledger(pi["name"])[self.gst], po["gst_amount"], 2)
		srbnb = lambda n: sum(v for k, v in self.ledger(n).items() if k.startswith("Stock Received"))  # noqa: E731
		self.assertAlmostEqual(srbnb(first["name"]) + srbnb(second["name"]) + srbnb(pi["name"]), 0, 1)

		# standard return: the tax is taken back with it
		frappe.set_user("Administrator")
		from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import make_debit_note

		note = make_debit_note(pi["name"])
		note.set("taxes", [t for t in note.taxes if t.procure_tax])
		note.insert()
		self.assertAlmostEqual(sum(t.tax_amount for t in note.taxes if t.procure_tax == "GST"), -po["gst_amount"], 1)

	def test_invoice_follows_its_receipt(self):
		self.taxes_to_accounts(on=0)
		before = self.next(PR, self.order()["doc"])["doc"]
		self.taxes_to_accounts()
		after = self.next(PR, self.order()["doc"])["doc"]
		self.assertRaises(frappe.ValidationError, self.next, PI, before, after)
		self.assertEqual(self.next(PI, before)["doc"]["taxes"], [])
		self.taxes_to_accounts(on=0)
		self.assertEqual([t["procure_tax"] for t in self.next(PI, after)["doc"]["taxes"]], ["GST"])
		# without perpetual inventory a receipt posts nothing, so the setting decides
		self.taxes_to_accounts(on=0, perpetual=0)
		old = self.next(PR, self.order()["doc"])["doc"]
		self.taxes_to_accounts(perpetual=0)
		self.assertEqual([t["procure_tax"] for t in self.next(PI, old)["doc"]["taxes"]], ["GST"])

	def test_gst_edit_and_switch_off(self):
		self.taxes_to_accounts()
		draft = self.order(submit=0)["doc"]
		draft["items"][0]["qty"] = 20
		draft = api.save_doc(self.profile, frappe.as_json(draft))["doc"]
		self.assertEqual([(t["procure_tax"], t["tax_amount"]) for t in draft["taxes"]], [("GST", 324)])
		self.taxes_to_accounts(on=0)
		draft = api.save_doc(self.profile, frappe.as_json(draft))["doc"]
		self.assertEqual((draft["taxes"], draft["net_total"], draft["grand_total"]), ([], 2124, 2124))
		frappe.set_user("Administrator")
		self.assertRaises(frappe.ValidationError, self.set_profile, gst_in_taxes=1, fed_in_taxes=1, fed_account_head=self.gst)

	# ------------------------------------------------------------------ printing
	def printed(self, doc, **profile):
		from bs4 import BeautifulSoup

		out = {}
		for name in frappe.get_all("Print Format", {"doc_type": doc["doctype"], "module": "ProcureAwesome"}, pluck="name"):
			html = frappe.get_print(doc["doctype"], doc["name"], name)
			self.assertNotIn("Traceback", html)
			self.assertIn("Customized by G2Virtu", html)
			out[name.partition(" - ")[2]] = BeautifulSoup(html, "html.parser")
		return out

	def test_print_formats(self):
		self.discount_to_account()
		self.taxes_to_accounts(bypass_purchase_receipt=0)
		po = self.order(rows=self.MIXED, discount_amount=50)["doc"]
		pr = self.next(PR, po)["doc"]
		pi = self.next(PI, pr)["doc"]
		number = lambda t: flt(t.replace(",", ""))  # noqa: E731
		for doc in (po, pr, pi):
			pages = self.printed(doc)
			self.assertEqual(len(pages), 6)
			for page in pages.values():
				self.assertEqual(len(page.select(".pp-items td[data-c=barcode]")), 3 + bool(page.select(".pp-items .total")))
				lines = {r.td.text: number(r.select("td")[1].text) for r in page.select(".pp-sum tr")}
				if not lines:
					continue
				payable = list(lines.values())[-1]
				self.assertAlmostEqual(payable, doc["rounded_total"] or doc["grand_total"], 2)
				self.assertEqual(lines["Order Disc"], -50)
				if "GST Inclusive Value" in lines:
					sign = {"GST": 0, "Discount + Spe Disc": -1}
				else:
					sign = {"Total Qty": 0, "Disc + Spec.Disc": -1}
				self.assertAlmostEqual(sum(v * sign.get(k, 1) for k, v in list(lines.items())[:-1]), payable, 1)
		self.assertIn("PURCHASE INVOICE", self.printed(pi)["Default"].h1.text)
		self.assertIn("GOODS RECEIVED NOTE", self.printed(pr)["Default"].h1.text)

	def test_print_of_plain_document_and_hidden_profit(self):
		frappe.set_user("Administrator")
		plain = frappe.get_doc({"doctype": PO, "company": CO, "supplier": "PA Vendor", "schedule_date": nowdate(),
			"items": [{"item_code": "PA Item 1", "qty": 2, "rate": 55, "warehouse": self.wh, "schedule_date": nowdate()}]}).insert()  # fmt: skip
		page = self.printed(plain.as_dict())["Super Store"]
		self.assertEqual(page.select("td[data-c=unit_price]")[0].text, "55.00")
		self.as_admin(hide_profit=1)
		po = self.order()["doc"]
		self.assertFalse(self.printed(po)["Default"].select("[data-c=selling_rate], [data-c=gross_profit_amount]"))
		self.assertFalse(self.printed(plain.as_dict())["Default"].select("[data-c=gross_profit_amount]"))

	def test_share_as_png_follows_the_profile(self):
		po = self.order()["doc"]
		self.assertTrue(all(page.select("[data-share]") for page in self.printed(po).values()))
		self.as_admin(allow_share_png=0)
		page = self.printed(po)["Default"]
		self.assertFalse(page.select("[data-share], .pp-share"))
		self.assertEqual(len(page.select(".cols input")), len(page.select(".pp-items th")))

	def test_custom_field_fixture(self):
		import json as js

		path = frappe.get_app_path("procureawesome", "fixtures", "custom_field", "custom_field.json")
		with open(path) as f:
			fields = js.load(f)
		self.assertEqual(len({d["name"] for d in fields}), len(fields))
		for d in fields:
			self.assertTrue(frappe.get_meta(d["dt"]).has_field(d["fieldname"]), d["name"])

	# ------------------------------------------------------------------ item prices
	def price(self, item="PA Item 1", price_list="PA Sale", uom="Nos"):
		return [(r.price_list_rate, r.valid_from) for r in frappe.get_all("Item Price", {"item_code": item, "price_list": price_list,
			"uom": uom}, ["price_list_rate", "valid_from"], order_by="valid_from desc, creation desc")]  # fmt: skip

	def old_price(self, item="PA Item 1", price_list="PA Sale"):
		"""The list price dates from a week ago."""
		frappe.db.set_value("Item Price", {"item_code": item, "price_list": price_list}, {"valid_from": add_days(nowdate(), -7),
			"modified": add_days(frappe.utils.now(), -7)}, update_modified=False)  # fmt: skip

	def test_prices_are_updated_on_submit(self):
		today = frappe.utils.getdate()
		self.old_price()
		self.next(PR, self.order(rows=((1, 1, {"selling_rate": 130}),))["doc"])
		self.assertEqual(len(self.price()), 1)  # switched off

		self.as_admin(update_item_prices=1)
		po = self.order(rows=((1, 10, {"selling_rate": 130, "maximum_retail_price": 0}),))["doc"]
		self.assertEqual(self.price()[0][0], 110)  # an order changes nothing
		pr = self.next(PR, po, edit=lambda d: d["items"][0].update(qty=4))["doc"]
		self.assertEqual(self.price()[0], (130, today))
		self.assertEqual(self.price()[1][0], 110)  # the old price stays as history
		self.assertEqual(self.price(price_list="PA MRP")[0][0], 120)  # M.R.P 0 is not a price
		self.next(PR, po, edit=lambda d: d["items"][0].update(qty=1, selling_rate=135))
		self.assertEqual([p[0] for p in self.price()], [135, 110])  # today's price is updated, not doubled
		frappe.clear_messages()
		self.next(PI, pr)
		self.assertEqual(self.price()[0][0], 135)  # a later invoice of the 130 receipt does not undo it
		self.assertIn("Price List Not Changed", [m.get("title") for m in frappe.get_message_log()])
		self.assertEqual(items.get_item(self.profile, CO, "PATEST1")["selling_rate"], 135)

	def test_prices_from_update_stock_invoice_and_carton(self):
		self.old_price()
		self.as_admin(update_item_prices=1, bypass_purchase_receipt=1)
		carton = {"uom": "Carton", "conversion_factor": 12, "selling_rate": 1500, "maximum_retail_price": 1680, "unit_price": 1000}
		self.next(PI, self.order(rows=((1, 1, carton), (2, 1, carton)))["doc"])
		self.assertEqual((self.price()[0][0], self.price(price_list="PA MRP")[0][0]), (125, 140))
		self.assertEqual(self.price("PA Item 2", uom="Carton")[0][0], 1500)  # no price existed: the UOM of the row

	def test_sale_rate_follows_the_uom(self):
		"""The old client script stored the piece price on carton rows."""
		frappe.db.delete("Item Price", {"item_code": "PA Item 1", "price_list": ["in", ["PA Sale", "PA MRP"]]})
		frappe.set_user("Administrator")
		for pl, rate in (("PA Sale", 110), ("PA MRP", 120)):
			frappe.get_doc({"doctype": "Item Price", "item_code": "PA Item 1", "price_list": pl, "price_list_rate": rate, "uom": "Nos"}).insert()
		self.old_price()
		carton = {"uom": "Carton", "conversion_factor": 12, "unit_price": 1060}
		self.as_admin(use_last_purchase=1, use_last_purchase_prices=1)
		po = self.order(rows=((1, 5, carton),))["doc"]
		old = {"selling_rate": 110, "maximum_retail_price": 120}
		frappe.db.set_value(f"{PO} Item", po["items"][0]["name"], old)
		frappe.db.set_value(PO, po["name"], "procurement_profile", None)

		got = items.get_item(self.profile, CO, item_code="PA Item 1", uom="Carton")
		self.assertEqual((got["unit_price"], got["selling_rate"], got["maximum_retail_price"]), (1060, 1320, 1440))
		self.assertEqual(items.get_item(self.profile, CO, item_code="PA Item 1", uom="Nos")["selling_rate"], 110)

		draft = self.next(PR, po, submit=0)["doc"]  # made from the old order
		self.assertEqual(draft["items"][0]["selling_rate"], 1320)
		frappe.db.set_value(f"{PR} Item", draft["items"][0]["name"], old)
		row = api.get_doc(self.profile, PR, draft["name"])["doc"]["items"][0]  # an old draft
		self.assertEqual((row["selling_rate"], row["gross_profit_amount"]), (1320, flt(1320 - row["rate"], 2)))

		# the old M.R.P must not reach the price list as 120 / 12
		self.as_admin(update_item_prices=1)
		opened = api.get_doc(self.profile, PR, draft["name"])["doc"]
		self.assertEqual(opened["items"][0]["selling_rate"], 1320)
		api.save_doc(self.profile, frappe.as_json(opened), 1)
		self.assertEqual((self.price()[0][0], self.price(price_list="PA MRP")[0][0]), (110, 120))

	def test_locked_user_cannot_set_sale_prices(self):
		self.old_price()
		self.as_admin(update_item_prices=1, allow_price_change=0)
		po = self.order(rows=((1, 1, {"selling_rate": 1, "maximum_retail_price": 1}),))["doc"]
		self.next(PR, po, edit=lambda d: d["items"][0].update(selling_rate=1, maximum_retail_price=1))
		self.assertEqual((self.price()[0][0], self.price(price_list="PA MRP")[0][0]), (110, 120))

	# ------------------------------------------------------------------ schedule and item mapping
	def plan(self, supplier="PA Vendor", **values):
		frappe.set_user("Administrator")
		day = schedule.DAYS[frappe.utils.getdate(nowdate()).weekday()]
		doc = frappe.get_doc({"doctype": "Supplier Schedule", "supplier": supplier, "company": CO, day: 1, **values}).insert()
		frappe.set_user("pa.buyer@example.com")
		return doc

	def due(self):
		return {(r.supplier, r.warehouse): r.status for r in schedule.today(self.profile)["rows"]}

	def test_schedule_of_today(self):
		frappe.db.delete("Supplier Schedule")
		# orders of the other tests are dated today as well
		frappe.db.set_value(PO, {"company": CO}, "transaction_date", add_days(nowdate(), -30))
		self.plan()
		self.plan("PA Vendor 2")
		self.assertEqual(self.due(), {("PA Vendor", None): "pending", ("PA Vendor 2", None): "pending"})
		draft = self.order(submit=0)["doc"]
		self.assertEqual(self.due()[("PA Vendor", None)], "draft")
		self.assertEqual(schedule.today(self.profile)["rows"][0].supplier, "PA Vendor 2")  # what is left to do comes first
		done = api.save_doc(self.profile, frappe.as_json(draft), 1)["doc"]
		row = next(r for r in schedule.today(self.profile)["rows"] if r.supplier == "PA Vendor")
		self.assertEqual((row.status, row.orders, row.total), ("created", [done["name"]], done["grand_total"]))
		self.order(submit=0)  # one more draft: still ordered
		self.assertEqual(self.due()[("PA Vendor", None)], "created")
		frappe.db.set_value(PO, {"supplier": "PA Vendor", "docstatus": 0}, "transaction_date", add_days(nowdate(), -1))
		api.cancel_doc(self.profile, PO, done["name"])
		self.assertEqual(self.due()[("PA Vendor", None)], "pending")

		self.as_admin(show_supplier_schedule=0)
		self.assertEqual(self.due(), {})

	def test_schedule_per_warehouse_and_day(self):
		frappe.db.delete("Supplier Schedule")
		frappe.db.set_value(PO, {"company": CO}, "transaction_date", add_days(nowdate(), -30))
		self.plan(warehouse=self.wh)
		self.plan(warehouse=self.wh2)
		self.assertRaises(frappe.ValidationError, self.plan, warehouse=self.wh)  # there already
		self.assertEqual(self.due(), {("PA Vendor", self.wh): "pending"})  # the other one is not in the profile
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Procurement Profile", self.profile)
		doc.append("warehouses", {"warehouse": self.wh2})
		doc.save()
		frappe.set_user("pa.buyer@example.com")
		self.order(set_warehouse=self.wh2)
		self.assertEqual(self.due(), {("PA Vendor", self.wh): "pending", ("PA Vendor", self.wh2): "created"})

		frappe.db.delete("Supplier Schedule")
		tomorrow = schedule.DAYS[(frappe.utils.getdate(nowdate()).weekday() + 1) % 7]
		today = schedule.DAYS[frappe.utils.getdate(nowdate()).weekday()]
		other = self.plan(**{today: 0, tomorrow: 1})
		self.assertEqual((self.due(), other.days), ({}, tomorrow[:3].title()))
		self.assertRaises(frappe.ValidationError, self.plan, "PA Vendor 2", **{today: 0})
		self.assertRaises(frappe.PermissionError, schedule.today, "No such profile")

	def test_item_mapping(self):
		frappe.db.delete("Supplier Item Mapping")
		frappe.set_user("Administrator")
		root = frappe.db.get_value("Cost Center", {"company": CO, "is_group": 1})
		cc = [make("Cost Center", f"PA CC {n} - PATS", cost_center_name=f"PA CC {n}", company=CO, parent_cost_center=root) for n in (1, 2)]

		def add(rows, **values):
			return frappe.get_doc({"doctype": "Supplier Item Mapping", "supplier": "PA Vendor", "company": CO,
				"items": [{"item_code": code, "qty": qty} for code, qty in rows], **values}).insert()  # fmt: skip

		add([("PA Item 1", 5), ("PA Item 2", 0), ("PA Blocked Item", 1)], cost_center=cc[0])
		add([("PA Item 1", 7)], warehouse=self.wh, cost_center=cc[1])
		self.assertRaises(frappe.ValidationError, add, [("PA Item 3", 1)], cost_center=cc[0])  # the same place twice
		self.assertRaises(frappe.ValidationError, add, [("PA Item 3", 1), ("PA Item 3", 2)], warehouse=self.wh2)
		frappe.set_user("pa.buyer@example.com")

		got = lambda **args: {d["item_code"]: d["qty"] for d in schedule.vendor_items(self.profile, "PA Vendor", CO, **args)}  # noqa: E731
		self.assertEqual(got(warehouse=self.wh), {"PA Item 1": 7, "PA Item 2": 0})  # the warehouse first; no blocked group
		self.assertEqual(got(), {"PA Item 1": 5, "PA Item 2": 0})
		self.assertEqual(schedule.vendor_items(self.profile, "PA Vendor 2", CO), [])
		found = items.search_items(self.profile, "PA Item", supplier="PA Vendor", company=CO, warehouse=self.wh)
		self.assertEqual([r.name for r in found], ["PA Item 1", "PA Item 2"])

		po = self.order(rows=((1, 2), (2, 2), (3, 2), (2, 1, {"cost_center": cc[1], "unit_price": 90})))["doc"]
		main = frappe.get_cached_value("Company", CO, "cost_center")
		self.assertEqual([r["cost_center"] for r in po["items"]], [cc[1], cc[0], main, cc[1]])
		self.assertEqual([r["cost_center"] for r in self.next(PR, po)["doc"]["items"]], [cc[1], cc[0], main, cc[1]])

		self.assertIn("PA Item 3", [d["item_code"] for d in schedule.past_items("PA Vendor", CO)])
		self.assertEqual(schedule.past_items("PA Vendor", CO, self.wh2), [])

	# ------------------------------------------------------------------ scan box, item group, newest barcode
	def test_newest_barcode(self):
		frappe.set_user("Administrator")
		item = frappe.get_doc("Item", "PA Item 1")
		item.append("barcodes", {"barcode": "PANEW1"})
		item.append("barcodes", {"barcode": "PANEWC", "uom": "Carton"})
		item.save()
		frappe.set_user("pa.buyer@example.com")
		got = lambda **args: (lambda r: (r["item_code"], r["uom"], r["barcode"]))(items.get_item(self.profile, CO, **args))  # noqa: E731
		self.assertEqual(got(item_code="PA Item 1"), ("PA Item 1", "Nos", "PANEW1"))
		self.assertEqual(got(search="PATEST1"), ("PA Item 1", "Nos", "PANEW1"))  # the old one still finds it
		self.assertEqual(got(search="PANEWC"), ("PA Item 1", "Carton", "PANEWC"))
		self.assertEqual(items.get_items(self.profile, CO, ["PA Item 1"])["rows"][0]["barcode"], "PANEW1")
		self.assertEqual(items.search_items(self.profile, "PA Item 1")[0].barcode, "PANEWC")  # the last row of the table
		po = self.order()["doc"]
		self.assertEqual(po["items"][0]["barcode"], "PANEW1")
		self.assertEqual(api.get_doc(self.profile, PO, po["name"])["doc"]["items"][0]["barcode"], "PANEW1")

	def test_items_of_a_group(self):
		self.assertEqual(items.group_items(self.profile, "PA Allowed"), ["PA Item 1", "PA Item 2", "PA Item 3"])
		self.assertEqual(items.group_items(self.profile, "PA Blocked"), [])
		self.assertEqual(items.group_items(self.profile, "All Item Groups"), ["PA Item 1", "PA Item 2", "PA Item 3"])
		got = items.get_items(self.profile, CO, json.dumps(["PA Item 2", "PA Blocked Item", "PA Item 1"]), warehouse=self.wh)
		self.assertEqual([r["item_code"] for r in got["rows"]], ["PA Item 2", "PA Item 1"])
		self.assertEqual(len(got["skipped"]), 1)
		self.assertRaises(frappe.ValidationError, items.get_items, self.profile, "No Company", ["PA Item 1"])

	# ------------------------------------------------------------------ finding a supplier
	def test_supplier_search(self):
		from procureawesome import lookup

		frappe.set_user("Administrator")
		group = frappe.db.get_value("Supplier Group", {"is_group": 0})
		for name, values in {"PA 786 TRADER AP": {"tax_id": "1234567-8", "supplier_details": "Opposite Shalmi gate"}, "PA 786 Whole Seller": {}}.items():
			frappe.get_doc({"doctype": "Supplier", "supplier_name": name, "supplier_group": group, **values}).insert()
		frappe.get_doc({"doctype": "Contact", "first_name": "Rasheed", "phone_nos": [{"phone": "+92 300-7654321", "is_primary_mobile_no": 1}],
			"links": [{"link_doctype": "Supplier", "link_name": "PA 786 TRADER AP"}]}).insert()  # fmt: skip
		frappe.set_user("pa.buyer@example.com")

		def names(txt):
			return [r["value"] for r in lookup.suppliers(self.profile, txt) if r["value"].startswith("PA ") or not txt]

		for txt in ("trad 7 P", "AP trader", "1234567-8", "12345678", "shalmi", "03007654321", "0300 7654321", "0300-7654321", "765 rash", "+923007654321"):
			self.assertEqual(names(txt), ["PA 786 TRADER AP"], txt)
		self.assertEqual(names("786 pa"), ["PA 786 TRADER AP", "PA 786 Whole Seller"])
		self.assertEqual(names("trad seller"), [])
		self.assertIn("300-7654321", lookup.suppliers(self.profile, "7654321")[0]["description"])
		self.assertIn("PA Vendor", names("vendor"))
		self.assertTrue(names(""))
		frappe.db.set_value("Supplier", "PA 786 TRADER AP", "disabled", 1)
		self.assertEqual(names("trad 7 P"), [])

		self.order()
		find = lambda **f: {r["supplier"] for r in api.list_docs(self.profile, PO, json.dumps(f))["rows"]}  # noqa: E731
		self.assertEqual(find(search="vendor pa"), {"PA Vendor"} | find(search="vendor pa 2"))
		self.assertIn("PA Vendor", find(columns={"supplier_name": "dor pa"}))

	def test_row_colors(self):
		colors = lambda: api.get_boot(self.profile)["profile"]["row_colors"]  # noqa: E731
		self.as_admin(color_rows=1, tp_up_name_color="#A34700", tp_up_row_color=None, low_gp_name_color="#B3142B", low_gp_row_color="#FAD4D9", low_gp_percent=5)
		self.assertEqual(colors(), {"tp": {"name": "#a34700", "row": None}, "gp": {"name": "#b3142b", "row": "#fad4d9", "below": 5}})
		self.assertRaises(frappe.ValidationError, self.as_admin, tp_up_row_color="red;}")
		frappe.set_user("pa.buyer@example.com")
		self.as_admin(color_rows=0, tp_up_row_color=None)
		self.assertIsNone(colors())

	# ------------------------------------------------------------------ look and account
	def test_look_and_theme_log(self):
		log = lambda: frappe.get_all("Procurement Theme Log", {"user": "pa.buyer@example.com"},  # noqa: E731
			["setting", "old_theme", "new_theme", "procurement_profile"], order_by="creation, setting")  # fmt: skip
		self.as_admin(default_theme="Emerald Green", default_sidebar="Light")
		look = api.get_boot(self.profile)["look"]
		self.assertEqual((look["theme"], look["sidebar"], look["template"]), ("Emerald Green", "Light", "Modern"))
		start = len(log())
		look = account.save_look(self.profile, json.dumps({"theme": "Ruby Red", "template": "Compact", "hidden": ["desk", "nonsense"]}))
		self.assertEqual((look["theme"], look["template"], look["sidebar"], look["hidden"]), ("Ruby Red", "Compact", "Light", ["desk"]))
		account.save_look(self.profile, json.dumps({"theme": "Ruby Red"}))  # no change, no log
		new = log()[start:]
		self.assertEqual({(r.setting, r.old_theme, r.new_theme) for r in new}, {("Theme", "Emerald Green", "Ruby Red"), ("Template", "Modern", "Compact")})
		self.assertEqual(new[0].procurement_profile, self.profile)
		self.assertRaises(frappe.ValidationError, account.save_look, self.profile, json.dumps({"theme": "Not a theme"}))
		self.assertEqual(account.save_look(self.profile, "{}", 1)["theme"], "Emerald Green")
		self.as_admin(allow_look_change=0)
		self.assertRaises(frappe.PermissionError, account.save_look, self.profile, json.dumps({"theme": "Saffron"}))
		self.assertEqual(account.save_look(self.profile, json.dumps({"hidden": ["flow"]}))["hidden"], ["flow"])

	def test_themes_match_the_profile_options(self):
		themes = Path(frappe.get_app_path("procureawesome", "public", "js", "procure", "themes.js"))
		script = f"import {{ THEMES }} from 'file://{themes}'; console.log(JSON.stringify(Object.keys(THEMES)))"
		out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout
		self.assertEqual(json.loads(out), account.options()["theme"])
		self.assertEqual(frappe.get_meta("Procurement User Preference").get_field("theme").options.split("\n")[1:], account.options()["theme"])

	def test_column_layout(self):
		config = Path(frappe.get_app_path("procureawesome", "public", "js", "procure", "config.js"))
		script = f"""import {{ GRID_COLUMNS as G, LIST_COLUMNS as L }} from 'file://{config}';
			console.log(JSON.stringify(Object.fromEntries(Object.entries({{ items: G, ...L }}).map(([k, v]) => [k, v.map((c) => [c.f, c.label, c.w, !c.hidden])]))))"""
		out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout
		self.assertEqual({t: tuple(tuple(c) for c in cols) for t, cols in json.loads(out).items()}, grid.COLUMNS)

		for table, first in (("items", "qty"), (PO, "status"), (PI, "bill_no")):
			with self.subTest(table):
				self.as_admin(allow_column_change=1)
				standard = [c[0] for c in grid.COLUMNS[table]]
				boot = lambda table=table: api.get_boot(self.profile)["grid"]["tables"][table]  # noqa: E731
				self.assertEqual((boot()["layout"]["order"], boot()["layout"]["sticky"], boot()["own"]), (standard, [], False))
				mine = [first, *[f for f in standard if f != first]]
				shown, hide = grid.always(table)[0], standard[2]
				saved = grid.save_layout(
					self.profile, json.dumps({"order": [*mine, "evil"], "hidden": [hide, shown], "widths": {hide: 5, shown: 320}, "sticky": [shown, "evil"]}), table
				)["tables"][table]["layout"]
				self.assertEqual(saved, {"order": mine, "hidden": [hide], "widths": {hide: 44, shown: 320}, "sticky": [shown]})
				self.assertEqual(boot(), {"layout": saved, "own": True})
				self.assertRaises(frappe.PermissionError, grid.save_profile_layout, self.profile, json.dumps(saved), table)

				frappe.set_user("Administrator")
				theirs = {"order": standard[::-1], "hidden": [], "widths": {}, "sticky": [standard[-1]]}
				grid.save_profile_layout(self.profile, json.dumps(theirs), table)
				row = frappe.get_doc("Procurement Profile", self.profile).get(grid.PROFILE_FIELD[table])[0]
				self.assertEqual((row.column, row.label, row.sticky), (standard[-1], grid.COLUMNS[table][-1][1], 1))
				frappe.set_user("pa.buyer@example.com")
				self.assertEqual(boot()["layout"]["order"], mine)  # the own one stays
				back = grid.save_layout(self.profile, table=table)["tables"][table]
				self.assertEqual((back["layout"]["order"], back["layout"]["sticky"], back["own"]), (standard[::-1], [standard[-1]], False))
				grid.save_layout(self.profile, json.dumps({"order": mine}), table)
				self.as_admin(allow_column_change=0)
				self.assertEqual(boot()["layout"]["order"], standard[::-1])  # the profile decides
				self.assertRaises(frappe.PermissionError, grid.save_layout, self.profile, "{}", table)
				# a column added by an update goes next to its neighbour
				self.assertEqual(grid.clean(table, {"order": [f for f in standard if f != standard[3]], "hidden": []})["order"], standard)
		self.as_admin(allow_column_change=1)
		self.assertEqual(len(json.loads(frappe.db.get_value("Procurement User Preference", "pa.buyer@example.com", "list_layouts"))), 2)
		self.assertRaises(frappe.ValidationError, grid.save_layout, self.profile, "{}", "User")

	def test_own_account_only(self):
		frappe.set_user("pa.buyer@example.com")
		self.assertEqual(account.my_account()["first_name"], "Buyer")
		self.assertEqual(account.save_account("Buyer", last_name="One", mobile_no="03001234567")["full_name"], "Buyer One")
		self.assertRaises(frappe.ValidationError, account.save_account, "")
		for url in ("https://example.com/a.png", "/private/files/a.png", "/files/not-uploaded.png"):
			self.assertRaises(frappe.ValidationError, account.save_account, "Buyer", user_image=url)
		self.assertRaises(frappe.ValidationError, account.set_language, "xx")
		from frappe.utils.password import check_password, update_password

		update_password("pa.buyer@example.com", "Old-pass-4711-x")
		with self.assertRaises(frappe.ValidationError) as wrong:
			account.change_password("guess", "New-pass-4712-y")
		self.assertNotIsInstance(wrong.exception, frappe.AuthenticationError)
		account.change_password("Old-pass-4711-x", "New-pass-4712-y")
		self.assertEqual(check_password("pa.buyer@example.com", "New-pass-4712-y"), "pa.buyer@example.com")

	def test_white_label_and_guide(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc("ProcureAwesome Settings")
		doc.update({"brand_prefix": "RMS", "brand_name": "Test Brand", "brand_logo": "", "logo_width": 999})
		doc.save()
		self.assertEqual(account.brand(), {"name": "Test Brand", "prefix": "RMS", "logo": "", "width": 160})
		boot = frappe._dict(app_data=[{"app_name": "procureawesome", "app_title": "ProcureAwesome"}, {"app_name": "erpnext", "app_title": "ERPNext"}])
		account.extend_bootinfo(boot)
		self.assertEqual([a["app_title"] for a in boot.app_data], ["Test Brand", "ERPNext"])
		for part in ("user", "profile", "settings"):
			self.assertIn("pa-guide", account.guide(part, self.profile))
		frappe.set_user("pa.buyer@example.com")
		self.assertIn("pa-guide", account.guide("user", self.profile))
		self.assertRaises(frappe.PermissionError, account.guide, "settings")

	# ------------------------------------------------------------------ limits
	def test_profile_limits(self):
		self.assertRaises(frappe.ValidationError, self.order, set_warehouse=self.wh2)
		self.assertRaises(frappe.ValidationError, self.order, rows=((1, 1, {"item_code": "PA Blocked Item"}),))
		self.assertRaises(frappe.ValidationError, items.get_item, self.profile, CO, "PA Blocked Item")
		self.assertNotIn("PA Blocked Item", [r.name for r in items.search_items(self.profile, "PA")])
		self.as_admin(allow_submit=0)
		self.assertRaises(frappe.PermissionError, self.order)
		draft = self.order(submit=0)["doc"]
		self.as_admin(allow_delete=0, allow_cancel=0)
		self.assertRaises(frappe.PermissionError, api.delete_doc, self.profile, PO, draft["name"])
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, api.list_docs, self.profile, PO)

	def test_other_warehouse_is_hidden(self):
		frappe.set_user("Administrator")
		other = frappe.get_doc({"doctype": PO, "company": CO, "supplier": "PA Vendor", "schedule_date": nowdate(),
			"items": [{"item_code": "PA Item 1", "qty": 1, "rate": 5, "warehouse": self.wh2, "schedule_date": nowdate()}]}).insert()  # fmt: skip
		frappe.set_user("pa.buyer@example.com")
		mine = self.order(submit=0)["doc"]["name"]
		listed = api.list_docs(self.profile, PO)
		names = [r.name for r in listed["rows"]]
		self.assertIn(mine, names)
		self.assertNotIn(other.name, names)
		self.assertRaises(frappe.PermissionError, api.get_doc, self.profile, PO, other.name)
		nav = api.neighbours(self.profile, PO, mine)
		self.assertEqual(nav["last"], mine)
		self.assertIsNone(nav["next"])
		self.assertNotEqual(nav["prev"], mine)

	def test_locked_prices(self):
		self.as_admin(allow_price_change=0, use_last_purchase=0)
		po = self.order(rows=((1, 10, {"unit_price": 1}),))["doc"]
		self.assertAlmostEqual(po["items"][0]["unit_price"], 88.33)
		self.assertEqual(po["items"][0]["gst_"], 0)
		pr = self.next(PR, po, edit=lambda d: d["items"][0].update(unit_price=5, qty=3), submit=0)["doc"]
		self.assertAlmostEqual(pr["items"][0]["unit_price"], 88.33)
		self.assertRaises(frappe.PermissionError, self.order, discount_amount=5)
		self.assertRaises(frappe.PermissionError, self.next, PR, po, edit=lambda d: d.update(discount_amount=5))
		self.as_admin(allow_price_change=1)
		discounted = self.order(discount_amount=50)["doc"]
		self.as_admin(allow_price_change=0)
		self.assertAlmostEqual(self.next(PR, discounted)["doc"]["discount_amount"], 50)

	def test_profile_decimals(self):
		from procureawesome.setup.install import decimals_to_raise, raise_decimals

		self.as_admin(rate_decimals="1", value_decimals="3", tax_amount_decimals="3", qty_decimals="0", tax_percent_decimals="1")
		frappe.set_user("Administrator")
		raise_decimals(self.profile)
		self.assertEqual(decimals_to_raise(self.profile), [])
		frappe.set_user("pa.buyer@example.com")
		boot = api.get_boot(self.profile)
		self.assertEqual((boot["decimals"].rate, boot["decimals"].value, boot["decimals"].discount_percent), (1, 3, None))
		self.assertRaises(frappe.ValidationError, self.order, rows=((1, 1.5),))
		po = self.order(rows=((1, 7, {"unit_price": 13.3333, "gst_": 17.12}),))["doc"]
		row = po["items"][0]
		self.assertEqual((row["unit_price"], row["rate"], row["amount_up"]), (13.3, 14, 93.1))
		self.assertAlmostEqual(row["gst_amount"], 14.345, 3)
		self.assertEqual(items.get_item(self.profile, CO, "PATEST1")["gst_"], 17.1)

		# a receipt keeps the rate of its order even after the profile changed
		self.as_admin(rate_decimals="4")
		frappe.set_user("Administrator")
		raise_decimals(self.profile)
		frappe.set_user("pa.buyer@example.com")
		packed = self.next(PR, po, edit=lambda d: d["items"][0].update(qty=3))
		self.assertEqual(packed["doc"]["items"][0]["rate"], 14)
		self.assertEqual(packed["precision"].rate, 1)
		self.assertEqual(self.order(rows=((1, 7, {"unit_price": 13.33331}),))["doc"]["items"][0]["unit_price"], 13.3333)

	def test_locked_discount_row(self):
		self.discount_to_account()
		po = self.order(discount_amount=50)["doc"]
		draft = self.order(discount_amount=50, submit=0)["doc"]
		self.as_admin(allow_price_change=0)
		self.assertRaises(frappe.PermissionError, self.next, PR, po, edit=lambda d: d.update(discount_amount=60))
		self.assertRaises(frappe.PermissionError, api.save_doc, self.profile, frappe.as_json({**draft, "discount_amount": 60}))
		api.save_doc(self.profile, frappe.as_json(draft), 1)
		self.assertEqual(self.discount_row(self.next(PR, po)["doc"])[0][3], 50)

	def test_six_decimal_rates(self):
		from procureawesome.setup.install import raise_decimals

		self.as_admin(rate_decimals="6", discount_percent_decimals="6")
		self.assertRaises(frappe.PermissionError, raise_decimals, self.profile)
		frappe.set_user("Administrator")
		raise_decimals(self.profile)
		frappe.set_user("pa.buyer@example.com")
		doc = self.order(rows=((1, 1440, {"unit_price": 13.333333, "discount_percentage_up": 4.7468}),))["doc"]
		self.assertAlmostEqual(doc["total"], 13.333333 * 1440 * (1 - 0.047468) * 1.18, places=1)

	def test_hidden_sale_rate_is_kept(self):
		self.as_admin(hide_profit=1)
		self.assertEqual(items.get_item(self.profile, CO, "PATEST1")["selling_rate"], 0)
		po = self.order(submit=0)["doc"]
		self.assertEqual(po["items"][0]["selling_rate"], 0)
		again = api.save_doc(self.profile, frappe.as_json(po), 1)["doc"]
		pr = self.next(PR, again)["doc"]
		for doctype, name in ((PO, po["name"]), (PR, pr["name"])):
			self.assertEqual(frappe.db.get_value(f"{doctype} Item", {"parent": name}, "selling_rate"), 110)

	def test_buyer_cannot_change_the_profile(self):
		self.assertRaises(frappe.PermissionError, frappe.get_doc("Procurement Profile", self.profile).save)

	# ------------------------------------------------------------------ documents
	def test_edit_filter_cancel_amend_close(self):
		doc = json.loads(frappe.as_json(self.order(rows=((1, 10), (2, 1)), submit=0)["doc"]))
		doc["items"].pop(1)
		doc["items"].insert(0, {"item_code": "PA Item 3", "qty": 3, "uom": "Carton", "conversion_factor": 12, "unit_price": 500})
		doc["schedule_date"] = add_days(nowdate(), 3)
		saved = api.save_doc(self.profile, json.dumps(doc), 1)["doc"]
		self.assertEqual([r["item_code"] for r in saved["items"]], ["PA Item 3", "PA Item 1"])
		self.assertEqual(saved["items"][0]["stock_qty"], 36)
		found = api.list_docs(self.profile, PO, json.dumps({"from_date": nowdate(), "search": "PA Vendor",
			"columns": {"name": saved["name"], "grand_total": ">10", "status": saved["status"], "creation": nowdate()}}))  # fmt: skip
		self.assertEqual(found["count"], 1)
		self.assertAlmostEqual(found["total"], saved["base_grand_total"])
		self.assertEqual(api.close_order(self.profile, saved["name"], 1)["doc"]["status"], "Closed")
		self.assertIsNone(api.get_doc(self.profile, PO, saved["name"])["next"])
		self.assertEqual(api.close_order(self.profile, saved["name"], 0)["next"], PR)
		self.assertEqual(api.cancel_doc(self.profile, PO, saved["name"])["doc"]["docstatus"], 2)
		copy = json.loads(frappe.as_json(api.amend_doc(self.profile, PO, saved["name"])["doc"]))
		amended = api.save_doc(self.profile, json.dumps(copy), 1)["doc"]
		self.assertEqual(amended["amended_from"], saved["name"])
		self.assertAlmostEqual(amended["grand_total"], saved["grand_total"])
		api.dashboard(self.profile)
		api.get_boot()
		api.pending_sources(self.profile, PR, "PA Vendor", "PA")

	def test_pending_sources_of_one_kind(self):
		self.as_admin(ask_source_on_new=1)
		self.assertEqual(api.get_boot(self.profile)["profile"]["ask_source_on_new"], 1)
		self.next(PR, self.order()["doc"])
		self.order()
		kinds = lambda **args: {r.doctype for r in api.pending_sources(self.profile, PI, **args)}  # noqa: E731
		self.assertEqual((kinds(), kinds(source=PO)), ({PR}, set()))  # an order cannot be invoiced without the bypass
		self.as_admin(bypass_purchase_receipt=1)
		self.assertEqual((kinds(), kinds(source=PO), kinds(source=PR)), ({PO, PR}, {PO}, {PR}))

	def test_item_lookup(self):
		self.order(rows=((2, 10, {"unit_price": 60, "maximum_retail_price": 90, "special_discount": 2}),))
		got = items.get_item(self.profile, CO, "PATEST2", supplier="PA Vendor", warehouse=self.wh)
		self.assertEqual((got["unit_price"], got["gst_"], got["special_discount"], got["maximum_retail_price"]), (60, 18, 2, 90))
		self.assertGreater(got["last_purchase_rate"], 0)
		self.assertEqual(got["last_purchase_rate"], got["supplier_last_buying_rate"])
		carton = items.get_item(self.profile, CO, item_code="PA Item 2", uom="Carton")
		self.assertAlmostEqual(carton["unit_price"], 720)
		def names(**args):
			return [r.name for r in items.search_items(self.profile, "PA Item", **args)]

		self.next(PR, self.order(rows=((3, 500),))["doc"])  # the most stock
		self.assertEqual(names(), ["PA Item 1", "PA Item 2", "PA Item 3"])
		self.assertEqual(names(sort_by="name", sort_order="desc")[0], "PA Item 3")
		self.assertEqual(names(sort_by="actual_qty", sort_order="desc")[0], "PA Item 3")
		self.assertEqual(names(sort_by="barcode", sort_order="desc")[0], "PA Item 3")
		self.assertEqual(len(names(sort_by="name; drop table")), 3)  # unknown: item code
		self.assertEqual(names(columns=json.dumps({"actual_qty": ">=500"})), ["PA Item 3"])
		self.assertEqual(names(columns=json.dumps({"barcode": "test2", "uom": "nos", "item_group": "allowed", "name": "2 item"})), ["PA Item 2"])
		self.assertEqual(len(names(item_group="PA Allowed")), 3)
		self.assertEqual(names(item_group="PA Blocked"), [])  # not in the profile
		self.assertEqual(items.item_groups(self.profile), [{"name": "PA Allowed", "level": 0}])
		found = items.search_items(self.profile, "item 2")[0]
		self.assertEqual((found.name, found.uom), ("PA Item 2", items.get_item(self.profile, CO, item_code="PA Item 2")["uom"]))
		self.assertTrue(items.price_history(self.profile, "PA Item 2"))

	# ------------------------------------------------------------------ calculation
	def test_gst_per_piece_matches_a_supplier_bill(self):
		# boxes, pieces per box, price and M.R.P of a piece, GST and advance tax as printed on the bill
		bill = (
			(1, 30, 68.75, 100, 457.5, 12.6), (5, 32, 28.3, 40, 976, 27.52), (5, 32, 28.3, 40, 976, 27.52),
			(15, 54, 7.56, 10, 1239.3, 36.8145), (5, 36, 34.37, 50, 1373.4, 37.8), (10, 42, 13.76, 20, 1281, 35.301),
			(10, 42, 28.3, 40, 2562, 72.24), (1, 30, 34.37, 50, 228.9, 6.3), (10, 42, 21.22, 30, 1923.6, 54.18),
			(10, 42, 21.22, 30, 1923.6, 54.18), (2, 24, 41.25, 60, 439.2, 12.096), (2, 24, 41.25, 60, 439.2, 12.096),
			(5, 36, 34.37, 50, 1373.4, 37.8),
		)  # fmt: skip
		prec = frappe._dict(unit_price=2, rate=2, amount=2, value=2, tax_amount=2)
		total = {0: 0, 1: 0}
		for qty, factor, price, mrp, gst, adv in bill:
			for per_piece in (0, 1):
				row = {"qty": qty, "conversion_factor": factor, "unit_price": price * factor, "maximum_retail_price": mrp * factor,
					"tax_on": "MRP", "gst_": 18, "advance_tax": 0.5, "discount_on": "GA", "gst_per_piece": per_piece}  # fmt: skip
				got = pricing.compute(row, {}, prec)
				total[per_piece] += got["amount"]
			self.assertAlmostEqual(got["gst_amount"], gst)
			self.assertAlmostEqual(got["advance_tax_amount"], adv, delta=0.0051)
		self.assertEqual((round(total[0]), round(total[1])), (85710, 85716))

	def test_gst_per_piece_on_documents(self):
		row = {"uom": "Carton", "conversion_factor": 12, "unit_price": 90, "discount_percentage_up": 0, "maximum_retail_price": 120,
			"tax_on": "MRP", "advance_tax": 0.5, "gst_per_piece": 1}  # fmt: skip
		self.assertEqual(self.order(rows=((1, 5, row),))["doc"]["items"][0]["gst_amount"], 91.53)  # the profile does not allow it
		self.as_admin(allow_gst_per_piece=1, bypass_purchase_receipt=1)
		po = self.order(rows=((1, 5, row),))["doc"]
		self.assertEqual(po["items"][0]["gst_amount"], 91.8)  # 1.53 x 60
		self.assertEqual(api.supplier_defaults(self.profile, "PA Vendor")["gst_per_piece"], 1)
		self.assertEqual(api.supplier_defaults(self.profile, "PA Vendor 2")["gst_per_piece"], 0)
		self.as_admin(allow_gst_per_piece=0, allow_price_change=0)  # a document made from it is still billed that way
		pi = self.next(PI, po, submit=0)["doc"]
		self.assertEqual((pi["items"][0]["gst_per_piece"], pi["items"][0]["gst_amount"]), (1, 91.8))

	def test_gst_per_piece_stays_on(self):
		row = {"uom": "Carton", "conversion_factor": 12, "unit_price": 90, "maximum_retail_price": 120, "tax_on": "MRP", "gst_per_piece": 1}
		self.as_admin(allow_gst_per_piece=1)
		po = self.order(rows=((1, 5, row), (2, 3, row)), submit=0)["doc"]
		for _i in range(2):
			po = api.save_doc(self.profile, frappe.as_json(po))["doc"]
			self.assertEqual([r["gst_per_piece"] for r in po["items"]], [1, 1])
		for r in po["items"]:
			r["gst_per_piece"] = 0
		po = api.save_doc(self.profile, frappe.as_json(po))["doc"]
		self.assertEqual([r["gst_per_piece"] for r in po["items"]], [0, 0])  # switched off by the user: stays off

		# saved while the field was missing: the amounts are per piece, the switch is not
		on = self.order(rows=((1, 5, row),), submit=0)["doc"]
		frappe.db.set_value(f"{PO} Item", on["items"][0]["name"], "gst_per_piece", 0)
		opened = api.get_doc(self.profile, PO, on["name"])["doc"]["items"][0]
		self.assertEqual((opened["gst_per_piece"], opened["gst_"], opened["gst_amount"]), (1, 18, on["items"][0]["gst_amount"]))

		# the field is missing (mocked: adding a field commits the test data)
		with patch.object(install, "missing_gst_per_piece", return_value=[f"{PO} Item"]):
			self.assertRaises(frappe.ValidationError, self.order, rows=((1, 5, row),))  # never lost silently
		with patch.object(install, "missing_gst_per_piece", side_effect=[[f"{PO} Item"], []]), patch.object(install, "make_custom_fields") as add:
			self.as_admin(allow_gst_per_piece=1)  # saving the profile adds it
			add.assert_called_once()

	def test_tax_percent_overwritten_by_another_app(self):
		row = {"discount_percentage_up": 0, "advance_tax": 0.5}
		self.as_admin(use_last_purchase=1)
		draft = self.order(rows=((3, 7, row),), submit=0)["doc"]
		self.assertEqual(draft["items"][0]["advance_tax_amount"], 4.13)
		frappe.db.set_value(f"{PO} Item", draft["items"][0]["name"], "advance_tax", 14.95)
		opened = api.get_doc(self.profile, PO, draft["name"])["doc"]
		self.assertEqual((opened["items"][0]["advance_tax"], opened["items"][0]["_modes"]), (0.5, {}))
		saved = api.save_doc(self.profile, frappe.as_json(opened), 1)["doc"]
		frappe.db.set_value(f"{PO} Item", saved["items"][0]["name"], "advance_tax", 14.95)
		self.assertEqual(items.get_item(self.profile, CO, item_code="PA Item 3")["advance_tax"], 0.5)

	def test_list_has_net_and_rounded_total(self):
		po = self.order(rows=((1, 1, {"unit_price": 100.3}),))["doc"]
		found = api.list_docs(self.profile, PO, json.dumps({"columns": {"name": po["name"], "rounded_total": str(po["rounded_total"])}}))
		self.assertEqual((found["total"], found["rounded"]), (po["grand_total"], po["rounded_total"]))
		self.assertNotEqual(found["total"], found["rounded"])

	def test_typed_amounts_survive_save_and_mapping(self):
		po = self.order(rows=((1, 7, {"gst_amount": 33.33, "discount_amount_up": 11.11, "_modes": {"gst": "amt", "disc": "amt"}}),))["doc"]
		self.assertAlmostEqual(po["items"][0]["gst_amount"], 33.33)
		self.assertAlmostEqual(po["items"][0]["discount_amount_up"], 11.11)
		again = api.save_doc(self.profile, json.dumps({**json.loads(frappe.as_json(self.next(PR, po, submit=0)["doc"]))}))["doc"]
		self.assertAlmostEqual(again["items"][0]["gst_amount"], 33.33)

	def test_supplier_order_from_the_old_system(self):
		"""Row 1 of the sample order PUR-ORD-2026-00500."""
		row = pricing.compute({"qty": 12, "unit_price": 235.38, "discount_percentage_up": 5, "selling_rate": 224}, {},
			frappe._dict(unit_price=2, rate=2, amount=2, value=2, tax_amount=2))  # fmt: skip
		self.assertEqual((row["amount_up"], row["discount_amount_up"], row["after_discount_amount"]), (2824.56, 141.23, 2683.33))
		self.assertEqual((row["rate"], row["amount"], row["gross_profit_amount"], row["gross_profit_percentage"]), (223.61, 2683.32, 0.39, 0.17))

	def test_screen_and_server_calculate_the_same(self):
		random.seed(1)
		cases = []
		for _i in range(400):
			row = {"qty": random.choice([0, 1, 3, 7, 144, 1440]), "tax_on": random.choice(["DA", "MRP"]),
				"discount_on": random.choice(["GA", "TA", "IA"]), "gst_per_piece": random.choice([0, 1]), "conversion_factor": random.choice([1, 12, 54]), "last_purchase_rate": random.choice([0, 50]), "selling_rate": random.choice([0, 90])}  # fmt: skip
			for f in ("unit_price", "maximum_retail_price"):
				row[f] = random.uniform(0, 300)
			for pct, amt in pricing.PAIRS.values():
				row[pct], row[amt] = round(random.uniform(0, 20), 3), round(random.uniform(0, 40), 2)
			modes = {k: random.choice(["amt", "pct"]) for k in pricing.PAIRS}
			prec = {"unit_price": random.choice([2, 6]), "rate": random.choice([0, 2, 6]), "amount": 2, "value": random.choice([2, 3]), "tax_amount": random.choice([2, 4])}
			cases.append({"row": row, "modes": modes, "prec": prec, "want": pricing.compute(row, modes, frappe._dict(prec))})
		js = Path(frappe.get_app_path("procureawesome", "public", "js", "procure", "pricing.js")).as_uri()
		script = """
		const {compute} = await import(process.argv[1]);
		let raw=''; for await (const c of process.stdin) raw+=c;
		console.log(JSON.stringify(JSON.parse(raw).map(c => compute(c.row, c.modes, c.prec, (v,d)=>{const m=10**d,n=(+v||0)*m;return Math.sign(n)*Math.round(Math.abs(n)+1e-7*(Math.abs(n)>0))/m}))))
		"""
		done = subprocess.run(["node", "--input-type=module", "-e", script, js], input=json.dumps(cases), capture_output=True, text=True)
		self.assertEqual(done.returncode, 0, done.stderr)
		for case, got in zip(cases, json.loads(done.stdout), strict=True):
			for field, want in case["want"].items():
				self.assertAlmostEqual(got[field], want, delta=0.011 + abs(want) * 1e-5, msg=f"{field} {case}")

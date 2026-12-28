"""GST and FED (advance tax) of the rows as inclusive rows of Purchase Taxes and Charges.

The rate of a row already contains both taxes, so the document total must not change. ERPNext does
not allow that for charge type "Actual" ("cannot be included in Item Rate"), so the tax row is
"On Net Total" with "included in print rate", and every item gets the exact rate that gives its own
GST / FED amount. `RowTaxes` puts these rates in place, because ERPNext resets them on each calculation.
"""

import json

import erpnext
import frappe
from frappe import _
from frappe.utils import flt

PR, PI = "Purchase Receipt", "Purchase Invoice"
# marker on the tax row (custom field procure_tax): field with the amount on the item row
KINDS = {"GST": "gst_amount", "FED": "advance_tax_amount"}


def item_rates(item):
	"""{kind: % of the net amount} of one item row."""
	amounts = {kind: flt(item.get(field)) for kind, field in KINDS.items()}
	line = flt(item.get("after_discount_amount")) + sum(amounts.values()) - flt(item.get("special_discount_amount"))
	amount = abs(flt(item.amount))
	# normally the posted amount; on a return or a changed quantity the stored columns only give the proportion
	if abs(line - amount) <= 0.01 * abs(flt(item.qty)) + 0.02:
		line = amount
	return amounts, line


class RowTaxes:
	"""Mixed into Purchase Order, Purchase Receipt and Purchase Invoice (hooks.extend_doctype_class)."""

	def calculate_taxes_and_totals(self):
		kinds = {t.account_head: t.procure_tax for t in self.get("taxes") or [] if t.get("procure_tax") in KINDS}
		if not kinds:
			return super().calculate_taxes_and_totals()

		from erpnext.controllers.taxes_and_totals import calculate_taxes_and_totals

		class WithRowTaxes(calculate_taxes_and_totals):
			def update_item_tax_map(self):
				super().update_item_tax_map()
				for item in self.doc.items:
					amounts, line = item_rates(item)
					net = line - sum(amounts[k] for k in kinds.values())
					rates = json.loads(item.item_tax_rate or "{}")
					for account, kind in kinds.items():
						rates[account] = flt(amounts[kind] / net * 100, 9) if net > 0 else 0
					item.item_tax_rate = json.dumps(rates)

			def _get_tax_rate(self, tax, item_tax_map):
				if tax.get("procure_tax") in KINDS and tax.account_head in item_tax_map:
					return flt(item_tax_map[tax.account_head])  # not rounded: the amount has to come out exactly
				return super()._get_tax_rate(tax, item_tax_map)

		WithRowTaxes(self)


def rows(doc):
	return [t for t in doc.get("taxes") or [] if t.get("procure_tax") in KINDS]


def load_template(doc):
	"""ERPNext loads the tax template only while the table is empty, so let it do that first."""
	if doc.is_new() and not doc.get("taxes"):
		doc.set_missing_values(for_validate=True)
		if not doc.get("taxes"):
			doc.set_taxes_and_charges()


def store(access, doc):
	old = rows(doc)
	if old:
		doc.set("taxes", [t for t in doc.taxes if t not in old])
	accounts = {kind: access.tax_account(kind, doc.company) for kind in KINDS}
	if doc.doctype == PI:
		_follow_receipts(doc, accounts)

	total = {kind: sum(flt(r.get(field)) for r in doc.items) for kind, field in KINDS.items()}
	accounts = {kind: account for kind, account in accounts.items() if account and total[kind]}
	if not accounts:
		return
	load_template(doc)
	net = sum(flt(r.amount) for r in doc.items) - sum(total[kind] for kind in accounts)
	for kind, account in accounts.items():
		if any(t.account_head == account for t in doc.get("taxes") or []):
			frappe.throw(
				_("Account {0} is already used in the taxes of this document (tax template). {1} would be posted twice.").format(
					account, kind
				)
			)
		doc.append(
			"taxes",
			{
				"procure_tax": kind,
				"category": "Total",
				"add_deduct_tax": "Add",
				"charge_type": "On Net Total",
				"included_in_print_rate": 1,
				"account_head": account,
				"description": frappe.get_cached_value("Account", account, "account_name"),
				"cost_center": access.cost_center(doc.company),
				# the average, for information; items carry their own rate
				"rate": flt(total[kind] / net * 100, 3) if net > 0 else 0,
			},
		)


def _follow_receipts(doc, accounts):
	"""With perpetual inventory an invoice has to split the taxes the way its receipt did.

	Otherwise Stock Received But Not Billed keeps the tax as a balance.
	"""
	names = {r.purchase_receipt for r in doc.items if r.get("purchase_receipt")}
	if not names or not erpnext.is_perpetual_inventory_enabled(doc.company):
		return
	receipts = [frappe.get_doc(PR, n) for n in names]
	for kind, field in KINDS.items():
		used = {}
		for receipt in receipts:
			if any(flt(r.get(field)) for r in receipt.items):
				used[receipt.name] = next((t.account_head for t in rows(receipt) if t.procure_tax == kind), None)
		if not used:
			continue
		if len(set(used.values())) > 1:
			frappe.throw(
				_("{0} was posted differently on these Purchase Receipts: {1}. Make a separate invoice for each.").format(
					kind, ", ".join(used)
				)
			)
		account = next(iter(used.values()))
		if accounts[kind] and not account and doc.docstatus == 0:
			frappe.msgprint(
				_("{0} stays inside the item cost on this invoice, because it was received that way on {1}.").format(
					kind, ", ".join(used)
				),
				alert=True,
				indicator="orange",
			)
		accounts[kind] = account

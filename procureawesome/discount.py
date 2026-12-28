"""Order discount as a row of the taxes table (Purchase Taxes and Charges).

The screen always works with `discount_amount` / `additional_discount_percentage`. When the profile
posts the discount to an account, it is stored as one Deduct / Actual row on that account instead,
and both header fields stay 0.
"""

import frappe
from frappe import _
from frappe.utils import flt

from procureawesome import row_taxes

PO, PR, PI = "Purchase Order", "Purchase Receipt", "Purchase Invoice"
HEADER = ("discount_amount", "additional_discount_percentage")


def rows(access, doc):
	accounts = access.discount_accounts(doc.company)
	return [
		t
		for t in doc.get("taxes") or []
		if t.account_head in accounts and t.charge_type == "Actual" and t.add_deduct_tax == "Deduct"
	]


def total(access, doc):
	"""The order discount of a document, whichever way it is stored."""
	return flt(doc.get("discount_amount")) + sum(flt(t.tax_amount) for t in rows(access, doc))


def _clear_header(doc):
	for field in HEADER:
		doc.set(field, 0)
	for row in doc.items:
		for field in ("mapped_additional_discount_amount", "distributed_discount_amount"):
			if row.meta.has_field(field):
				row.set(field, 0)


def store(access, doc):
	"""Screen -> document, just before saving."""
	old = rows(access, doc)
	if old:
		doc.set("taxes", [t for t in doc.taxes if t not in old])
	account = access.discount_account(doc.company)
	if not account:
		return

	base = sum(flt(r.amount) for r in doc.items)
	percent = flt(doc.additional_discount_percentage)
	amount = flt(base * percent / 100 if percent else doc.discount_amount, doc.precision("discount_amount"))
	_clear_header(doc)
	if not amount:
		return
	if amount < 0 or amount > base:
		frappe.throw(_("Order discount {0} must be between 0 and the total {1}.").format(amount, flt(base, 2)))

	row_taxes.load_template(doc)
	doc.append(
		"taxes",
		{
			"category": "Total",
			"add_deduct_tax": "Deduct",
			"charge_type": "Actual",
			"account_head": account,
			"description": frappe.get_cached_value("Account", account, "account_name"),
			"cost_center": access.cost_center(doc.company),
			"rate": 0,
			"tax_amount": amount,
		},
	)


def for_screen(access, doc, data):
	"""Document -> screen."""
	mine = rows(access, doc)
	in_table = sum(flt(t.tax_amount) for t in mine)
	if mine:
		data["discount_amount"] = total(access, doc)
		data["additional_discount_percentage"] = 0
	included = row_taxes.rows(doc)
	inside_rate = sum(flt(t.tax_amount_after_discount_amount) for t in included)
	return {
		"other_taxes": flt(flt(doc.get("total_taxes_and_charges")) + in_table - inside_rate, 2),
		"has_taxes": len(doc.get("taxes") or []) > len(mine) + len(included),
	}


def map_from(access, sources, new):
	"""Give a mapped document what is left of the discount of its sources.

	ERPNext does that for `discount_amount`, but copies an Actual tax row in full to every partial
	receipt or invoice.
	"""
	if not access.discount_account(new.company) and not any(rows(access, d) for d in sources):
		return
	old = rows(access, new)
	new.set("taxes", [t for t in new.get("taxes") or [] if t not in old])
	_clear_header(new)
	left = sum(total(access, d) for d in sources) - _used(access, sources)
	new.discount_amount = flt(min(max(left, 0), sum(flt(r.amount) for r in new.items)), new.precision("discount_amount"))
	if new.discount_amount:
		new.apply_discount_on = "Grand Total"


def _used(access, sources):
	names = [d.name for d in sources]
	if sources[0].doctype == PO:
		made = [(PR, "purchase_order", {}), (PI, "purchase_order", {"purchase_receipt": ["in", ["", None]]})]
	else:
		made = [(PI, "purchase_receipt", {})]

	used = 0
	for doctype, link, extra in made:
		found = frappe.get_all(
			f"{doctype} Item", {link: ["in", names], "docstatus": 1, **extra}, pluck="parent", distinct=True
		)
		for name in found:
			doc = frappe.get_doc(doctype, name)
			if doc.get("is_return"):
				continue
			amount = sum(flt(r.amount) for r in doc.items)
			ours = sum(flt(r.amount) for r in doc.items if r.get(link) in names)
			# a document may also hold rows of other orders
			used += total(access, doc) * (ours / amount if amount else 1)
	return used

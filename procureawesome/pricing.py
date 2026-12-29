"""Row and header calculation.

public/js/procure/pricing.js is the same calculation for the screen. The server always
recalculates before saving, so change both files together (tests/test_flow.py compares them).
"""

import frappe
from frappe.utils import cint, flt

# percentage field, amount field
PAIRS = {
	"disc": ("discount_percentage_up", "discount_amount_up"),
	"gst": ("gst_", "gst_amount"),
	"adv": ("advance_tax", "advance_tax_amount"),
	"sd": ("special_discount", "special_discount_amount"),
}

HEADER_TOTALS = {
	"amount": "amount_up",
	"disc_amount": "discount_amount_up",
	"after_disc_amount": "after_discount_amount",
	"gst_amount": "gst_amount",
	"fed_amount": "advance_tax_amount",
	"spec_disc_amount": "special_discount_amount",
}


KINDS = ("qty", "rate", "value", "tax_amount", "tax_percent", "discount_percent")

# fields of one row / header that follow each decimal setting of the profile
DECIMAL_FIELDS = {
	"qty": ("qty", "stock_qty", "received_qty"),
	"rate": (
		"unit_price", "rate", "net_rate", "price_list_rate", "base_rate", "base_net_rate", "base_price_list_rate",
		"stock_uom_rate", "selling_rate", "maximum_retail_price", "last_purchase_rate", "supplier_last_buying_rate",
	),
	"value": ("amount_up", "discount_amount_up", "after_discount_amount", "special_discount_amount"),
	"tax_amount": ("gst_amount", "advance_tax_amount"),
	"tax_percent": ("gst_", "advance_tax"),
	"discount_percent": ("discount_percentage_up", "special_discount"),
}  # fmt: skip
HEADER_DECIMAL_FIELDS = {
	"value": ("amount", "disc_amount", "after_disc_amount", "spec_disc_amount"),
	"tax_amount": ("gst_amount", "fed_amount"),
}
# the fields that decide what a setting can really do
DECIDING = {
	"qty": ("qty",),
	"rate": ("unit_price", "rate"),
	"value": ("amount_up",),
	"tax_amount": ("gst_amount",),
	"tax_percent": ("gst_",),
	"discount_percent": ("discount_percentage_up",),
}
DOCTYPES = ("Purchase Order", "Purchase Receipt", "Purchase Invoice")


def field_precision(doctype, field):
	if not frappe.get_meta(doctype).has_field(field):
		return 9
	precision = frappe.get_precision(doctype, field)
	return 2 if precision is None else cint(precision)


def site_decimals():
	"""Decimals ERPNext keeps on all three documents."""
	return {
		kind: min(field_precision(f"{dt} Item", f) for dt in DOCTYPES for f in fields) for kind, fields in DECIDING.items()
	}


def get_precision(doctype, rate=None, value=None, tax_amount=None):
	"""Decimals for the calculation: the given ones, but never more than ERPNext stores."""
	child = f"{doctype} Item"

	def at_most(field, wanted, least=0):
		site = field_precision(child, field)
		return site if wanted is None else max(least, min(site, wanted))

	return frappe._dict(
		unit_price=at_most("unit_price", rate),
		rate=at_most("rate", rate),
		amount=field_precision(child, "amount"),
		# fewer than 2 only changes the display: paisa must not get lost between the columns
		value=at_most("amount_up", value, least=2) if value is not None else 2,
		tax_amount=at_most("gst_amount", tax_amount, least=2) if tax_amount is not None else 2,
	)


def compute(row, modes, prec):
	"""Pure calculation. `modes[key]` is 'amt' when the user typed the amount instead of the %."""
	g = lambda f: flt(row.get(f))  # noqa: E731
	qty = g("qty")
	amount_up = flt(g("unit_price"), prec.unit_price) * qty

	def pair(key, base, from_pct=None, to_pct=None):
		pct_field, amt_field = PAIRS[key]
		if modes.get(key) == "amt":
			amt = g(amt_field)
			pct = to_pct(amt) if to_pct else (amt / base * 100 if base else 0)
		else:
			pct = g(pct_field)
			amt = from_pct(pct) if from_pct else base * pct / 100
		return pct, amt

	disc_pct, disc_amt = pair("disc", amount_up)
	after_disc = amount_up - disc_amt
	# some suppliers round the GST of one piece and multiply: 10 x 18 / 118 = 1.53, x 810 = 1239.30
	pieces = qty * (g("conversion_factor") or 1) if row.get("gst_per_piece") else 0

	def gst(amount):
		return flt(amount / pieces, 2) * pieces if pieces else amount

	if row.get("tax_on") == "MRP":
		# GST is already inside the M.R.P
		mrp = g("maximum_retail_price") * qty
		gst_pct, gst_amt = pair(
			"gst",
			mrp,
			lambda pct: gst(mrp * pct / (100 + pct)) if pct > -100 else 0,
			lambda amt: amt / (mrp - amt) * 100 if mrp - amt > 0 else 0,
		)
	else:
		gst_pct, gst_amt = pair("gst", after_disc, lambda pct: gst(after_disc * pct / 100))

	adv_pct, adv_amt = pair("adv", after_disc + gst_amt)

	gross = after_disc + gst_amt + adv_amt
	sd_base = {"TA": gross, "IA": amount_up}.get(row.get("discount_on"), after_disc)
	sd_pct, sd_amt = pair("sd", sd_base)

	rate = flt((gross - sd_amt) / qty, prec.rate) if qty else 0
	last, selling = g("last_purchase_rate"), g("selling_rate")
	gp = selling - rate if selling else 0

	return {
		"unit_price": flt(g("unit_price"), prec.unit_price),
		"amount_up": flt(amount_up, prec.value),
		"discount_percentage_up": flt(disc_pct, 6),
		"discount_amount_up": flt(disc_amt, prec.value),
		"after_discount_amount": flt(after_disc, prec.value),
		"gst_": flt(gst_pct, 6),
		"gst_amount": flt(gst_amt, prec.tax_amount),
		"advance_tax": flt(adv_pct, 6),
		"advance_tax_amount": flt(adv_amt, prec.tax_amount),
		"special_discount": flt(sd_pct, 6),
		"special_discount_amount": flt(sd_amt, prec.value),
		"buying_difference": flt(last - rate, 2) if last else 0,
		"gross_profit_amount": flt(gp, 2),
		"gross_profit_percentage": flt(gp / rate * 100, 2) if rate else 0,
		"rate": rate,
		"amount": flt(rate * qty, prec.amount),
	}


# stored values are already rounded, whatever decimals they were made with
AS_STORED = frappe._dict(unit_price=9, rate=9, amount=9, value=9, tax_amount=9)


def infer_modes(row):
	"""A stored % that no longer gives the stored amount means the amount was typed."""
	modes, prec = {}, AS_STORED
	for key, (_pct, amt_field) in PAIRS.items():
		value = compute(row, modes, prec)
		if abs(flt(value[amt_field]) - flt(row.get(amt_field))) > 0.0051:
			modes[key] = "amt"
	return modes


def find_gst_per_piece(row):
	"""Saved with the switch on before its field existed: the GST only fits when it is worked out per piece."""
	if row.get("gst_per_piece") or "gst" not in infer_modes(row):
		return
	row.gst_per_piece = 1
	if "gst" in infer_modes(row):
		row.gst_per_piece = 0


def repair_percent(row):
	"""Puts back a % that no longer gives its amount.

	Another app or script may use the same field for something else, e.g. write the advance tax of the
	row (14.95) into Adv Tax %. The amount is what was billed, so the % is worked out from it.
	"""
	modes = infer_modes(row)
	for key in PAIRS:
		if key not in modes:
			continue
		pct_field, amt_field = PAIRS[key]
		exact = compute(row, {key: "amt"}, AS_STORED)[pct_field]
		for digits in (2, 4, 6):
			row.update({pct_field: flt(exact, digits)})
			if abs(flt(compute(row, {}, AS_STORED)[amt_field]) - flt(row.get(amt_field))) <= 0.0051:
				break


def adopt_plain_row(row):
	"""A row made outside this screen has a rate but no Unit Price; one changed elsewhere may have a wrong %."""
	if flt(row.get("unit_price")):
		repair_percent(row)
	if not flt(row.get("unit_price")) and flt(row.get("rate")):
		row.unit_price = row.rate
		for pct, amt in PAIRS.values():
			row.update({pct: 0, amt: 0})


def apply(row, modes, prec):
	row.update(compute(row, modes, prec))
	# ERPNext must not see a margin or discount of its own, or it recalculates the rate
	row.update(
		{
			"margin_type": "",
			"margin_rate_or_amount": 0,
			"rate_with_margin": 0,
			"discount_percentage": 0,
			"discount_amount": 0,
			"price_list_rate": row.rate,
		}
	)


def rescale(row, old_qty, prec):
	"""After a partial quantity is mapped, typed amounts shrink with the quantity."""
	new_qty, row.qty = flt(row.qty), flt(old_qty)
	modes = infer_modes(row)
	row.qty = new_qty
	for key in modes:
		field = PAIRS[key][1]
		row.set(field, flt(flt(row.get(field)) * new_qty / flt(old_qty), 6) if flt(old_qty) else 0)
	apply(row, modes, prec)


def set_header_totals(doc, prec):
	for header, field in HEADER_TOTALS.items():
		digits = prec.tax_amount if header in HEADER_DECIMAL_FIELDS["tax_amount"] else prec.value
		doc.set(header, flt(sum(flt(row.get(field)) for row in doc.items), digits))

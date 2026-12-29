"""Sale Rate and M.R.P of a submitted receipt or invoice -> Item Price, dated today.

Runs for documents of a Procurement Profile that has "Update Item Prices on Submit", from this
screen and from the standard form alike.
"""

import frappe
from frappe import _
from frappe.utils import escape_html, flt, get_datetime, getdate, nowdate

PRICES = (("sale_price_list", "selling_rate"), ("mrp_price_list", "maximum_retail_price"))
SOURCES = (("pr_detail", "Purchase Receipt Item"), ("po_detail", "Purchase Order Item"), ("purchase_order_item", "Purchase Order Item"))


def on_submit(doc, method=None):
	name = doc.get("procurement_profile")
	if not name or doc.get("is_return"):
		return
	if not frappe.db.get_value("Procurement Profile", name, "update_item_prices"):
		return

	changed, kept = [], []
	for list_field, rate_field in PRICES:
		price_list = doc.get(list_field)
		currency = price_list and frappe.db.get_value("Price List", {"name": price_list, "enabled": 1}, "currency")
		if not currency:
			continue
		if currency == doc.currency:
			exchange = 1
		elif currency == frappe.get_cached_value("Company", doc.company, "default_currency"):
			exchange = flt(doc.conversion_rate) or 1
		else:
			continue
		# the last row of a product decides
		rows = {(r.item_code, r.uom or r.stock_uom): r for r in doc.items if r.item_code and flt(r.get(rate_field)) > 0}
		for (item_code, uom), row in rows.items():
			line = _update(doc, row, item_code, uom, price_list, rate_field, flt(row.get(rate_field)) * exchange)
			if line:
				(changed if line[0] else kept).append(line[1])

	if changed:
		frappe.msgprint(
			_("Item Prices updated:") + "<br>" + "<br>".join(changed), title=_("Price Lists Updated"), indicator="green"
		)
	if kept:
		frappe.msgprint(
			_("The price list was left as it is, because it has a newer price or the rate here looks wrong:")
			+ "<br>" + "<br>".join(kept),
			title=_("Price List Not Changed"),
			indicator="orange",
		)  # fmt: skip


def _update(doc, row, item_code, uom, price_list, rate_field, rate):
	"""(True, text) when a price was written, (False, text) when a newer one was kept, None when equal."""
	today = getdate(nowdate())
	stock_uom = frappe.get_cached_value("Item", item_code, "stock_uom")
	general = [
		p
		for p in frappe.get_all(
			"Item Price",
			{"price_list": price_list, "item_code": item_code},
			["name", "uom", "price_list_rate", "valid_from", "valid_upto", "modified", "customer", "supplier", "batch_no",
				"packing_unit"],
			order_by="creation desc",
		)  # fmt: skip
		if not (p.customer or p.supplier or p.batch_no or p.packing_unit)
	]
	for p in general:
		p.uom = p.uom or stock_uom

	if uom != stock_uom and not any(p.uom == uom for p in general) and any(p.uom == stock_uom for p in general):
		# bought by the carton, priced by the piece: the piece price is the one the shop sells with
		rate, uom = rate / (flt(row.conversion_factor) or 1), stock_uom

	if flt(row.conversion_factor) > 1 and flt(row.get(rate_field)) < flt(row.rate) / 2:
		# a carton for less than half its cost: this is the price of one piece, entered on a carton row
		piece = next((p for p in general if p.uom == stock_uom), None)
		if piece and abs(flt(piece.price_list_rate) - rate * flt(row.conversion_factor if uom == stock_uom else 1)) < 0.01:
			return None
		return False, _("{0} &rarr; {1}: {2} per {3} is far below the cost {4}. Check the rate; the price list was not changed.").format(
			escape_html(item_code), escape_html(price_list), frappe.format(row.get(rate_field), "Float"),
			escape_html(row.uom), frappe.format(row.rate, "Float"),
		)  # fmt: skip

	digits = frappe.get_precision("Item Price", "price_list_rate") or 2
	rate = flt(rate, digits)
	same_uom = [p for p in general if p.uom == uom]
	valid = [
		p
		for p in same_uom
		if (not p.valid_from or getdate(p.valid_from) <= today) and (not p.valid_upto or getdate(p.valid_upto) >= today)
	]
	valid.sort(key=lambda p: getdate(p.valid_from or "1900-01-01"), reverse=True)
	current = valid[0] if valid else None
	if current and flt(current.price_list_rate, digits) == rate:
		return None

	text = f"{escape_html(item_code)} &rarr; {escape_html(price_list)} ({escape_html(uom)}): "
	if current and get_datetime(current.modified) > _entered_at(doc, row, rate_field):
		return False, text + frappe.format(current.price_list_rate, "Float")

	dated_today = next((p for p in same_uom if p.valid_from and getdate(p.valid_from) == today), None)
	if dated_today:
		price = frappe.get_doc("Item Price", dated_today.name)
		price.note = _("Updated from {0} {1}").format(_(doc.doctype), doc.name)
	else:
		price = frappe.new_doc("Item Price")
		price.update({"item_code": item_code, "price_list": price_list, "uom": uom, "valid_from": today})
		price.note = _("Created from {0} {1}").format(_(doc.doctype), doc.name)
	price.price_list_rate = rate
	# the profile gives this right; buyers usually have no permission on Item Price itself.
	# save() and not db.set_value, so that POS price sync and shelf labels notice the change
	price.save(ignore_permissions=True)
	old = f"{frappe.format(current.price_list_rate, 'Float')} &rarr; " if current else ""
	return True, text + old + frappe.format(rate, "Float")


def _entered_at(doc, row, rate_field):
	"""When this rate was entered: on this document, or already on the order or receipt it came from."""
	for link, child in SOURCES:
		if row.get(link) and frappe.get_meta(child).has_field(rate_field):
			source = frappe.db.get_value(child, row.get(link), "*", as_dict=True)
			if source and flt(source.get(rate_field), 6) == flt(row.get(rate_field), 6):
				return get_datetime(source.creation)
			break
	return get_datetime(doc.creation)

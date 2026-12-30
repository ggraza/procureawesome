"""Data for the purchase print formats (fixtures/print_format.json).

A print format only lists its columns, totals and signatures and includes
templates/print/purchase.html, so a copy of it can be changed in the Print Format form.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, format_date, get_number_format_info, getdate, now_datetime

from procureawesome import pricing
from procureawesome.items import latest_barcodes
from procureawesome.profile import Access, user_profiles

PO, PR, PI = "Purchase Order", "Purchase Receipt", "Purchase Invoice"

# key: (label, alignment, relative width, kind)
COLUMNS = {
	"sr": ("Sr No", "c", 4, None),
	"po": ("PO #", "c", 11, None),
	"barcode": ("Barcode", "c", 13, None),
	"item_name": ("Product Name", "l", 30, None),
	"uom": ("UOM", "c", 5, None),
	"packing": ("Packing", "r", 5, "qty"),
	"qty": ("Qty", "c", 6, "qty"),
	"unit_price": ("Unit Price", "r", 8, "rate"),
	"selling_rate": ("Sale Rate", "r", 8, "rate"),
	"old_selling_rate": ("Old Sale Price", "r", 7, "rate"),
	"sys_qty": ("Sys Qty", "c", 5, "qty"),
	"current_stock": ("Cur. Stock", "c", 6, "qty"),
	"maximum_retail_price": ("M.R.P", "r", 7, "rate"),
	"amount_up": ("Amount", "r", 9, "value"),
	"discount_percentage_up": ("Disc %", "r", 5, "discount_percent"),
	"discount_amount_up": ("Disc Amt", "r", 7, "value"),
	"after_discount_amount": ("After Disc Amt", "r", 8, "value"),
	"tax_on": ("Tax On", "c", 4, None),
	"gst_": ("GST %", "r", 5, "tax_percent"),
	"gst_amount": ("GST Amt", "r", 7, "tax_amount"),
	"advance_tax": ("FED %", "r", 5, "tax_percent"),
	"advance_tax_amount": ("FED Amt", "r", 6, "tax_amount"),
	"discount_on": ("Disc On", "c", 4, None),
	"special_discount": ("Spec Disc %", "r", 5, "discount_percent"),
	"special_discount_amount": ("Spec Disc Amt", "r", 6, "value"),
	"gross": ("Gross Amt", "r", 8, "value"),
	"amount": ("Net Amount", "r", 9, "value"),
	"rate": ("Net TP", "r", 8, "rate"),
	"last_purchase_rate": ("Last TP", "r", 7, "rate"),
	"supplier_last_buying_rate": ("Vend Last TP", "r", 6, "rate"),
	"buying_difference": ("TP Diff", "r", 6, "rate"),
	"gross_profit_percentage": ("GP %", "r", 5, "discount_percent"),
	"gross_profit_amount": ("GP Amt", "r", 6, "rate"),
	"notes": ("Notes", "l", 5, None),
	"fc_rate": ("FC Rate", "r", 5, "rate"),
	"last_purchase_date": ("Last Purc Date", "r", 9, None),
	"last_purchase_qty": ("Last Purc Qty", "r", 7, "qty"),
	"last_sale_date": ("Last Sale Date", "r", 9, None),
	"last_sale_qty": ("Last Sale Qty", "r", 7, "qty"),
	# amount and percentage in one column
	"disc_both": ("Disc.(%)", "r", 9, ("discount_amount_up", "discount_percentage_up")),
	"gst_both": ("GST(%)", "r", 9, ("gst_amount", "gst_")),
	"fed_both": ("FED(%)", "r", 8, ("advance_tax_amount", "advance_tax")),
	"spec_both": ("Spe.Disc(%)", "r", 9, ("special_discount_amount", "special_discount")),
	"gp_both": ("GP Amount & (%)", "r", 9, ("gross_profit_amount", "gross_profit_percentage")),
}
PROFIT = {"selling_rate", "old_selling_rate", "gross_profit_percentage", "gross_profit_amount", "gp_both"}
OPEN = {"qty": (0, 6), "rate": (2, 6), "value": (2, 2), "tax_amount": (2, 2), "tax_percent": (2, 4), "discount_percent": (2, 4)}


def procure_print(doc, layout):
	"""Everything templates/print/purchase.html shows. `layout` is set in the print format."""
	layout = frappe._dict(layout)
	access = Access.of_document(doc.get("procurement_profile"))
	show = _formatter(access)
	hide_profit = _hides_profit(access)

	columns = []
	for entry in layout.columns:
		key, _sep, label = entry.partition(":")
		if key not in COLUMNS:
			frappe.throw(_("Unknown column {0} in the print format.").format(key))
		if hide_profit and key in PROFIT:
			continue
		default, align, width, kind = COLUMNS[key]
		columns.append(frappe._dict(key=key, label=_(label or default), align=align, width=width, kind=kind))
	total_width = sum(c.width for c in columns)
	for c in columns:
		c.width = round(c.width * 100 / total_width, 2)

	rows = _rows(doc, {c.key for c in columns})
	if layout.group:
		# number the rows in the order they are printed
		order = list(dict.fromkeys(r.item_group for r in rows))
		rows.sort(key=lambda r: order.index(r.item_group))
		for i, row in enumerate(rows, 1):
			row.sr = i
	for row in rows:
		row.cells = [_cell(row, c, show) for c in columns]

	totals = layout.totals or []
	footer = [
		show(c.kind if isinstance(c.kind, str) else "value", sum(flt(r.get(_total_field(c))) for r in rows))
		if c.key in totals
		else ""
		for c in columns
	]
	return frappe._dict(
		title=layout.title or _title(doc),
		status=_("Draft") if doc.docstatus == 0 else _("Cancelled") if doc.docstatus == 2 else "",
		company=_company(doc),
		left=_left(doc),
		right=_right(doc),
		qr=_qr(doc.name),
		columns=columns,
		groups=_groups(rows, layout.group),
		footer=footer if totals else None,
		summary=_summary(doc, access, rows, layout, show),
		boxes=_boxes(doc, access, rows, show, hide_profit) if layout.boxes else None,
		signatures=layout.signatures or [_("Prepared By"), _("Checked By"), _("Approved By")],
		prepared_by=frappe.utils.get_fullname(doc.owner),
		printed_on=f"{format_date(getdate(), 'dd-MM-yyyy')} {now_datetime().strftime('%H:%M:%S')}",
		formats=_formats(doc.doctype),
		landscape=cint(layout.landscape),
		share=_may_share(access),
		small=len(columns) > 18,
	)


# ---------------------------------------------------------------- settings
def _formatter(access):
	decimals = access.decimals if access else {}
	point, comma, _precision = get_number_format_info(frappe.db.get_default("number_format") or "#,###.##")

	def show(kind, value):
		value, digits = flt(value), decimals.get(kind)
		least, most = OPEN[kind]
		if digits is not None:
			least, most = digits, 6 if kind == "qty" else digits
		used = len(f"{value:.{most}f}".partition(".")[2].rstrip("0"))
		# not fmt_money: that drops the third decimal when it is a zero, so columns would not line up
		whole, _dot, rest = f"{value:,.{max(least, used)}f}".partition(".")
		text = whole.replace(",", comma) + (point + rest if rest else "")
		return text.replace("-", "", 1) if not flt(value, max(least, used)) else text

	return show


def _hides_profit(access):
	"""Hidden for this document, or for the person who prints it."""
	if access and access.hide_profit:
		return True
	if frappe.session.user == "Administrator":
		return False
	names = user_profiles()
	return bool(names and frappe.db.exists("Procurement Profile", {"name": ["in", names], "hide_profit": 1}))


def _may_share(access):
	"""The profile of the document decides; without one, the profile of the person who prints."""
	if not access:
		names = user_profiles()
		return bool(names and frappe.db.get_value("Procurement Profile", names[0], "allow_share_png"))
	return bool(access.doc.allow_share_png)


def _formats(doctype):
	names = frappe.get_all(
		"Print Format", {"doc_type": doctype, "module": "ProcureAwesome", "disabled": 0}, pluck="name", order_by="creation, name"
	)
	return [{"name": n, "label": n.partition(" - ")[2] or n} for n in names]


# ---------------------------------------------------------------- header
def _title(doc):
	if doc.get("is_return"):
		return _("PURCHASE RETURN")
	if doc.doctype == PO:
		return _("PURCHASE ORDER")
	if doc.doctype == PR or cint(doc.get("update_stock")):
		return _("GOODS RECEIVED NOTE")
	return _("PURCHASE INVOICE")


def _address(name):
	if not name:
		return frappe._dict()
	fields = ["address_line1", "address_line2", "city", "phone", "fax", "email_id"]
	found = frappe.db.get_value("Address", name, fields, as_dict=True) or frappe._dict()
	found.text = ", ".join(v for v in (found.address_line1, found.address_line2, found.city) if v)
	return found


def _company(doc):
	from frappe.contacts.doctype.address.address import get_default_address

	company = frappe.get_cached_doc("Company", doc.company)
	address = _address(doc.get("billing_address") or get_default_address("Company", doc.company))
	return [
		company.company_name,
		(_("Tax No"), company.tax_id),
		(_("Phone"), company.phone_no or address.phone),
		(_("Fax"), company.fax or address.fax),
		(_("Email"), company.email or address.email_id),
		(_("Address"), address.text),
	]


def _left(doc):
	supplier = frappe.get_cached_doc("Supplier", doc.supplier)
	address = _address(doc.get("supplier_address") or supplier.supplier_primary_address)
	out = [
		(_("Document No"), doc.name),
		(_("Document Date"), _date(doc.get("transaction_date") or doc.get("posting_date"))),
	]
	if doc.doctype == PO:
		out.append((_("Delivery Date"), _date(doc.schedule_date)))
	return [
		*out,
		(_("Vendor Name"), doc.supplier_name),
		(_("Vendor Phone No"), doc.get("contact_mobile") or supplier.mobile_no or address.phone),
		(_("Vendor Email"), doc.get("contact_email") or supplier.email_id or address.email_id),
		(_("Vendor Address"), address.text),
	]


def _right(doc):
	out = [(_("Currency"), doc.currency), (_("Exchange Rate"), f"{flt(doc.conversion_rate):g}")]
	if doc.doctype == PO:
		return [*out, (_("Payment Terms"), doc.get("payment_terms_template")), (_("Invoice To"), doc.company)]
	warehouse = doc.get("set_warehouse") or (doc.items and doc.items[0].warehouse)
	out.append((_("Store"), warehouse and frappe.get_cached_value("Warehouse", warehouse, "warehouse_name")))
	if doc.doctype == PI:
		return [*out, (_("Payment Terms"), doc.get("payment_terms_template")), (_("Bill No"), doc.get("bill_no"))]
	return [*out, (_("Vendor DC No"), doc.get("supplier_delivery_note"))]


def _date(value):
	return format_date(value, "dd-MM-yyyy") if value else ""


def _qr(text):
	import pyqrcode

	return "data:image/png;base64," + pyqrcode.create(text, error="M", encoding="utf-8").png_as_base64_str(scale=4, quiet_zone=1)


# ---------------------------------------------------------------- rows
def _rows(doc, wanted):
	prec = frappe._dict(unit_price=9, rate=9, amount=2, value=6, tax_amount=6)
	rows = []
	for i, item in enumerate(doc.items, 1):
		row = frappe._dict(item.as_dict())
		if not flt(row.unit_price) and flt(row.rate):
			# made on the standard form: only a rate
			amount, rate = row.amount, row.rate
			pricing.adopt_plain_row(row)
			row.update(pricing.compute(row, {}, prec))
			row.amount, row.rate = amount, rate
		row.sr = i
		row.po = row.purchase_order
		row.packing = flt(row.conversion_factor) or 1
		row.gross = flt(row.after_discount_amount) + flt(row.gst_amount) + flt(row.advance_tax_amount)
		row.fc_rate = row.rate if doc.currency != frappe.get_cached_value("Company", doc.company, "default_currency") else 0
		row.barcode = row.barcode or latest_barcodes([(row.item_code, row.uom)]).get((row.item_code, row.uom))
		if "sys_qty" in wanted:
			row.sys_qty = _stock_before(doc, row)
		if "current_stock" in wanted:
			row.current_stock = _bin(row)
		if {"last_purchase_date", "last_purchase_qty", "old_selling_rate"} & wanted:
			last = _last_received(doc, row)
			row.last_purchase_date, row.last_purchase_qty = _date(last.date), last.qty
			row.old_selling_rate = flt(last.selling_rate) or row.selling_rate
		if {"last_sale_date", "last_sale_qty"} & wanted:
			last = _last_of(row, (("Sales Invoice", "posting_date"), ("POS Invoice", "posting_date"), ("Delivery Note", "posting_date")), doc)
			row.last_sale_date, row.last_sale_qty = _date(last.date), last.qty
		rows.append(row)
	return rows


def _bin(row):
	return flt(frappe.db.get_value("Bin", {"item_code": row.item_code, "warehouse": row.warehouse}, "actual_qty"))


def _stock_before(doc, row):
	"""Stock just before these goods came in; for an order or a draft the stock now."""
	names = [n for n in (row.name, row.get("pr_detail")) if n]
	if doc.doctype != PO and doc.docstatus == 1:
		entry = frappe.get_all(
			"Stock Ledger Entry",
			{"voucher_detail_no": ["in", names], "is_cancelled": 0, "warehouse": row.warehouse},
			["qty_after_transaction", "actual_qty"],
			limit=1,
		)
		if entry:
			return flt(entry[0].qty_after_transaction) - flt(entry[0].actual_qty)
	return _bin(row)


def _last_received(doc, row):
	return _last_of(row, ((PR, "posting_date"), (PI, "posting_date")), doc)


def _last_of(row, sources, doc):
	"""Newest submitted row of the item before this document. Quantity in the UOM of that row."""
	until = getdate(doc.get("transaction_date") or doc.get("posting_date"))
	best = frappe._dict()
	for doctype, date_field in sources:
		parent, child = frappe.qb.DocType(doctype), frappe.qb.DocType(f"{doctype} Item")
		query = (
			frappe.qb.from_(child)
			.join(parent)
			.on(parent.name == child.parent)
			.select(child.qty, parent[date_field].as_("date"), parent.creation)
			.where((child.item_code == row.item_code) & (parent.docstatus == 1) & (parent.is_return == 0))
			.where((parent.company == doc.company) & (parent[date_field] <= until) & (parent.name != doc.name))
			.orderby(parent[date_field], order=frappe.qb.desc)
			.orderby(parent.creation, order=frappe.qb.desc)
			.limit(1)
		)
		if doctype == PI:
			query = query.where(parent.update_stock == 1)
		if doc.get("creation"):
			query = query.where(parent.creation < doc.creation)
		if row.get("purchase_receipt"):
			query = query.where(parent.name != row.purchase_receipt)
		if doctype in (PR, PI) and frappe.get_meta(f"{doctype} Item").has_field("selling_rate"):
			query = query.select(child.selling_rate)
		for found in query.run(as_dict=True):
			if not best or (found.date, found.creation) > (best.date, best.creation):
				best = found
	return best


def _cell(row, column, show):
	if isinstance(column.kind, tuple):
		amount, percent = column.kind
		return f"{show(COLUMNS[amount][3], row.get(amount))} ({show('discount_percent', row.get(percent))})"
	if column.key in ("last_purchase_qty", "last_sale_qty") and row.get(column.key) is None:
		return ""
	if column.kind:
		return show(column.kind, row.get(column.key))
	return row.get(column.key) or ""


def _total_field(column):
	return column.kind[0] if isinstance(column.kind, tuple) else column.key


def _groups(rows, group):
	if not group:
		return [frappe._dict(label=None, rows=rows)]
	out = {}
	for row in rows:
		out.setdefault(row.item_group, []).append(row)
	groups = []
	for name, members in out.items():
		parent = name and frappe.get_cached_value("Item Group", name, "parent_item_group")
		is_root = not parent or not frappe.get_cached_value("Item Group", parent, "parent_item_group")
		groups.append(frappe._dict(label=" - ".join(v for v in (None if is_root else parent, name) if v), rows=members))
	return groups


# ---------------------------------------------------------------- totals
def _figures(doc, access, rows):
	total = lambda f: sum(flt(r.get(f)) for r in rows)  # noqa: E731
	f = frappe._dict(
		qty=total("qty"),
		amount=total("amount_up"),
		discount=total("discount_amount_up") + total("special_discount_amount"),
		gst=total("gst_amount"),
		fed=total("advance_tax_amount"),
		payable=flt(doc.rounded_total) or flt(doc.grand_total),
	)
	accounts = access.discount_accounts(doc.company) if access else set()
	f.order_discount = flt(doc.discount_amount) + sum(
		flt(t.tax_amount)
		for t in doc.get("taxes") or []
		if t.account_head in accounts and t.charge_type == "Actual" and t.add_deduct_tax == "Deduct"
	)
	f.other_taxes = flt(flt(doc.grand_total) - flt(doc.total) + f.order_discount, 2)
	# whatever is left is rounding of rates and of the total, so the printed lines always add up
	f.rounding = flt(f.payable - (f.amount - f.discount + f.gst + f.fed - f.order_discount + f.other_taxes), 2)
	return f


def _extra(f):
	return [
		line
		for line in (
			(_("Order Disc"), "value", -f.order_discount),
			(_("Other Taxes"), "value", f.other_taxes),
			(_("Rounding"), "value", f.rounding),
		)
		if flt(line[2], 2)
	]


def _summary(doc, access, rows, layout, show):
	if not layout.summary:
		return []
	f = _figures(doc, access, rows)
	if layout.summary == "inclusive":
		lines = [
			(_("GST"), "tax_amount", f.gst),
			(_("GST Inclusive Value"), "value", f.amount + f.gst),
			(_("Discount + Spe Disc"), "value", f.discount),
			(_("Advance Tax"), "tax_amount", f.fed),
			*_extra(f),
			(_("Gross Amount Payable") if doc.doctype != PO else _("Net Amount"), "value", f.payable),
		]
	else:
		lines = [
			(_("Total Amount"), "value", f.amount),
			(_("Disc + Spec.Disc"), "value", f.discount),
			(_("GST"), "tax_amount", f.gst),
			*([(_("FED"), "tax_amount", f.fed)] if flt(f.fed, 2) else []),
			*_extra(f),
			(_("Net Amount"), "value", f.payable),
		]
		if layout.summary == "with_qty":
			lines.insert(0, (_("Total Qty"), "qty", f.qty))
	return [(label, show(kind, value)) for label, kind, value in lines]


def _boxes(doc, access, rows, show, hide_profit):
	f = _figures(doc, access, rows)
	value = lambda v: show("value", v)  # noqa: E731
	extra = [(label, value(v)) for label, _kind, v in _extra(f) if label != _("Order Disc")]
	boxes = [
		(
			_("Invoice Calculations"),
			[
				(_("Net Amount before Inv. Disc"), value(f.amount - f.discount + f.gst)),
				(_("(Less) Invoice Discount"), value(f.order_discount)),
				(_("Advance Tax"), value(f.fed)),
				*extra,
				(_("Net Amount"), value(f.payable)),
			],
		)
	]
	if not hide_profit:
		priced = [r for r in rows if flt(r.selling_rate)]
		retail = sum(flt(r.selling_rate) * flt(r.qty) for r in priced)
		purchase = sum(flt(r.amount) for r in priced)
		title = _("GP Calculations") if len(priced) == len(rows) else _("GP Calculations (items with a sale rate)")
		boxes.append(
			(
				title,
				[
					(_("Net Retail Amount"), value(retail)),
					(_("Net Purchase Amount"), value(purchase)),
					(_("GP Amount"), value(retail - purchase)),
					(_("GP %"), show("discount_percent", (retail - purchase) / purchase * 100 if purchase else 0)),
				],
			)
		)
	return boxes

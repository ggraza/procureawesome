"""Endpoints of the ProcureAwesome screen.

Every call names the Procurement Profile, and the server checks it (procureawesome.profile).
Role permissions, user permissions and all ERPNext validations stay in force: documents are
saved through the normal ORM, never with ignore_permissions.
"""

import re

import frappe
from frappe import _
from frappe.query_builder.functions import Count, Sum
from frappe.utils import cint, flt, getdate, nowdate, nowtime

from pypika.terms import Case

from procureawesome import account, discount, grid, pricing, row_taxes, schedule
from procureawesome.items import latest_barcodes, pricing_for, refresh_sale_rates, stock_map, supplier_gst_per_piece
from procureawesome.profile import Access, user_profiles
from procureawesome.setup import install

PO, PR, PI = "Purchase Order", "Purchase Receipt", "Purchase Invoice"
DATE_FIELD = {PO: "transaction_date", PR: "posting_date", PI: "posting_date"}
LIST_FIELDS = {
	PO: ["schedule_date", "per_received", "per_billed"],
	PR: ["supplier_delivery_note", "set_warehouse", "per_billed", "is_return"],
	PI: ["bill_no", "update_stock", "outstanding_amount", "is_return"],
}
SORTABLE = {"name", "supplier_name", "grand_total", "rounded_total", "status", "company", "owner", "creation"}
PRICE_INPUTS = (
	"unit_price", "maximum_retail_price", "discount_percentage_up", "discount_amount_up", "tax_on", "gst_", "gst_amount",
	"advance_tax", "advance_tax_amount", "discount_on", "special_discount", "special_discount_amount",
	"gst_per_piece",
)


def _check_doctype(doctype):
	if doctype not in DATE_FIELD:
		frappe.throw(_("Not supported: {0}").format(doctype))


# ---------------------------------------------------------------- start
@frappe.whitelist()
def get_boot(profile=None):
	profiles = user_profiles()
	common = {"brand": account.brand(), "me": account.me(), "look_options": account.options()}
	if not profiles:
		return {
			**common, "look": account.look(), "profiles": [],
			"can_create_profile": frappe.has_permission("Procurement Profile", "create"),
		}  # fmt: skip
	access = Access(profile if profile in profiles else profiles[0])
	doc = access.doc
	return {
		**common,
		"look": account.look(doc),
		"grid": grid.for_screen(access),
		"profiles": profiles,
		"profile": {
			"name": doc.name,
			**{
				f: doc.get(f)
				for f in (
					"company", "supplier", "bypass_purchase_receipt", "allow_direct_receipt", "allow_direct_invoice",
					"allow_submit", "allow_cancel", "allow_delete", "allow_price_change", "hide_profit", "letter_head", "update_item_prices",
					"allow_gst_per_piece", "ask_source_on_new", "show_supplier_schedule",
					"show_scan_barcode", "show_item_group_loader", "item_group_qty",
				)
			},
			"row_colors": _row_colors(doc),
			"print_formats": {PO: doc.po_print_format, PR: doc.pr_print_format, PI: doc.pi_print_format},
		},
		"companies": [
			{
				"name": c,
				"currency": frappe.get_cached_value("Company", c, "default_currency"),
				"warehouses": access.warehouses[c],
				"default_warehouse": access.default_warehouse(c),
				"posting": [
					[label, account]
					for label, account in (
						(_("Order discount"), access.discount_account(c)),
						(_("GST"), access.tax_account("GST", c)),
						(_("FED"), access.tax_account("FED", c)),
					)
					if account
				],
			}
			for c in access.companies
		],
		"precision": {dt: _precision(access, frappe._dict(doctype=dt)) for dt in DATE_FIELD},
		"decimals": access.decimals,
		"permissions": {
			dt: {p: bool(frappe.has_permission(dt, p)) for p in ("read", "write", "create", "submit", "cancel", "delete")}
			for dt in DATE_FIELD
		},
		"statuses": {
			dt: [s for s in (frappe.get_meta(dt).get_field("status").options or "").split("\n") if s] for dt in DATE_FIELD
		},
	}


def _row_colors(profile):
	"""Colours of rows with a higher TP or a low GP, or None."""
	if not profile.color_rows:
		return None

	def color(field):
		value = (profile.get(field) or "").strip()
		return value.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", value) else None

	return {
		"tp": {"name": color("tp_up_name_color"), "row": color("tp_up_row_color")},
		"gp": {"name": color("low_gp_name_color"), "row": color("low_gp_row_color"), "below": flt(profile.low_gp_percent)},
	}


# ---------------------------------------------------------------- list
def _base_query(access, doctype, fields, conditions=()):
	"""Documents the role permissions AND the profile allow."""
	query = frappe.qb.get_query(
		doctype,
		fields=fields,
		filters=[["company", "in", access.companies], *conditions],
		ignore_permissions=False,
	)
	if access.restricts_warehouse:
		child, parent = frappe.qb.DocType(f"{doctype} Item"), frappe.qb.DocType(doctype)
		touching = (
			frappe.qb.from_(child).select(child.parent).where(child.warehouse.isin(access.all_warehouses or [""]))
		)
		query = query.where(parent.name.isin(touching))
	return query


def _payable(table):
	"""Rounded total; the net total where rounding is switched off."""
	return Case().when(table.base_rounded_total != 0, table.base_rounded_total).else_(table.base_grand_total)


def _conditions(doctype, filters):
	date_field = DATE_FIELD[doctype]
	out = []
	if filters.get("from_date"):
		out.append([date_field, ">=", getdate(filters["from_date"])])
	if filters.get("to_date"):
		out.append([date_field, "<=", getdate(filters["to_date"])])
	for field, value in (filters.get("columns") or {}).items():
		value = str(value).strip()
		if not value:
			continue
		if field in ("name", "supplier_name", "company", "remarks", "owner", "bill_no", "supplier_delivery_note", "set_warehouse"):
			out += [[field, "like", f"%{word}%"] for word in value.split()]  # every word, in any order
		elif field in (date_field, "schedule_date"):
			out.append([field, "=", getdate(value)])
		elif field == "creation":
			out.append([field, "between", [f"{getdate(value)} 00:00:00", f"{getdate(value)} 23:59:59.999999"]])
		elif field == "status":
			out.append([field, "=", value])
		elif field == "update_stock":
			out.append([field, "=", cint(value)])
		elif field in ("grand_total", "rounded_total"):
			op = next((o for o in (">=", "<=", ">", "<") if value.startswith(o)), None)
			number = flt(value[len(op) if op else 0 :].replace(",", ""))
			if op:
				out.append([field, op, number])
			else:
				out.append([field, "between", [number - 1, number + 1]])
	return out


@frappe.whitelist()
def list_docs(profile, doctype, filters=None, start=0, page_length=50, sort_by="creation", sort_order="desc"):
	_check_doctype(doctype)
	access = Access(profile)
	filters = frappe.parse_json(filters) or {}
	conditions = _conditions(doctype, filters)

	txt = (filters.get("search") or "").strip()
	table = frappe.qb.DocType(doctype)

	def narrowed(fields):
		query = _base_query(access, doctype, fields, conditions)
		for word in txt.split():
			like = f"%{word}%"
			either = table.name.like(like) | table.supplier_name.like(like)
			for field in ("remarks", "bill_no", "supplier_delivery_note"):
				if frappe.get_meta(doctype).has_field(field):
					either |= table[field].like(like)
			query = query.where(either)
		return query

	sort_by = sort_by if sort_by in SORTABLE | {DATE_FIELD[doctype], "schedule_date"} else "creation"
	if sort_by == "schedule_date" and doctype != PO:
		sort_by = "creation"
	fields = ["name", DATE_FIELD[doctype], "supplier", "supplier_name", "grand_total", "rounded_total", "currency",
		"status", "docstatus", "company", "remarks", "owner", "creation", *LIST_FIELDS[doctype]]  # fmt: skip
	rows = (
		narrowed(fields)
		.orderby(table[sort_by], order=frappe.qb.asc if sort_order == "asc" else frappe.qb.desc)
		.limit(min(cint(page_length) or 50, 500))
		.offset(cint(start))
		.run(as_dict=True)
	)
	names = {u: frappe.utils.get_fullname(u) for u in {r.owner for r in rows}}
	for r in rows:
		r.owner_name = names[r.owner]

	ids = narrowed(["name"])
	count, total, rounded = (
		frappe.qb.from_(table)
		.select(
			Count("*"),
			Sum(Case().when(table.docstatus == 2, 0).else_(table.base_grand_total)),
			Sum(Case().when(table.docstatus == 2, 0).else_(_payable(table))),
		)
		.where(table.name.isin(ids))
		.run()[0]
	)
	return {"rows": rows, "count": cint(count), "total": flt(total), "rounded": flt(rounded)}


@frappe.whitelist()
def neighbours(profile, doctype, name=None):
	"""First, previous, next and last document, oldest to newest."""
	_check_doctype(doctype)
	access = Access(profile)
	table = frappe.qb.DocType(doctype)
	asc, desc = frappe.qb.asc, frappe.qb.desc

	def one(order, where=None):
		query = _base_query(access, doctype, ["name"])
		if where is not None:
			query = query.where(where)
		found = query.orderby(table.creation, order=order).orderby(table.name, order=order).limit(1).run()
		return found[0][0] if found else None

	out = {"first": one(asc), "last": one(desc)}
	at = name and frappe.db.get_value(doctype, name, "creation")
	if at:
		out["prev"] = one(desc, (table.creation < at) | ((table.creation == at) & (table.name < name)))
		out["next"] = one(asc, (table.creation > at) | ((table.creation == at) & (table.name > name)))
	else:
		out["prev"] = out["last"]
	return out


@frappe.whitelist()
def dashboard(profile):
	access = Access(profile)
	month_start = frappe.utils.get_first_day(nowdate())

	def tile(doctype, conditions):
		if not frappe.has_permission(doctype, "read"):
			return None
		table = frappe.qb.DocType(doctype)
		ids = _base_query(access, doctype, ["name"], conditions)
		count, total, rounded = (
			frappe.qb.from_(table)
			.select(Count("*"), Sum(table.base_grand_total), Sum(_payable(table)))
			.where(table.name.isin(ids))
			.run()[0]
		)
		return {"count": cint(count), "total": flt(total), "rounded": flt(rounded)}

	out = {}
	for doctype, date_field in DATE_FIELD.items():
		out[doctype] = {
			"draft": tile(doctype, [["docstatus", "=", 0]]),
			"month": tile(doctype, [["docstatus", "=", 1], [date_field, ">=", month_start]]),
		}
	out["to_receive"] = tile(PO, [["docstatus", "=", 1], ["status", "in", ["To Receive and Bill", "To Receive"]]])
	out["to_bill"] = tile(PR, [["docstatus", "=", 1], ["status", "in", ["To Bill", "Partly Billed"]]])
	return out


# ---------------------------------------------------------------- one document
def _keeps_decimals(doc):
	"""Made from another document: the rate must round the way it did there, or the two would differ."""
	return bool(doc.get("amended_from")) or any(row.get(link) for row in doc.get("items") or [] for link in SOURCE_ROW)


def _precision(access, doc):
	rate = access.decimals.rate
	if doc.get("docstatus") or _keeps_decimals(doc):
		own = doc.get("procure_rate_decimals")
		rate = min(cint(own), 9) if own not in (None, "") else None
	return pricing.get_precision(doc.doctype, rate, access.decimals.value, access.decimals.tax_amount)


def _next_step(access, doc):
	"""Which document this one can be turned into, following the profile."""
	if doc.docstatus != 1 or doc.get("is_return") or doc.status in ("Closed", "On Hold"):
		return None
	if doc.doctype == PO:
		if not any(flt(r.received_qty) < flt(r.qty) and not r.delivered_by_supplier for r in doc.items):
			return None
		target = PI if access.bypass_purchase_receipt else PR
	elif doc.doctype == PR:
		if flt(doc.per_billed) >= 100:
			return None
		target = PI
	else:
		return None
	return target if frappe.has_permission(target, "create") else None


def _links(doc):
	"""Documents before and after this one."""
	if doc.is_new():
		return []
	out = {}

	def add(doctype, names):
		for n in names:
			if n and n != doc.name:
				out[(doctype, n)] = 1

	if doc.doctype != PO:
		add(PO, {r.purchase_order for r in doc.items})
	if doc.doctype == PI:
		add(PR, {r.purchase_receipt for r in doc.items})
	field = {PO: "purchase_order", PR: "purchase_receipt"}.get(doc.doctype)
	for target in {PO: (PR, PI), PR: (PI,)}.get(doc.doctype, ()):
		add(target, frappe.get_all(f"{target} Item", {field: doc.name, "docstatus": ["<", 2]}, pluck="parent", distinct=True))
	return [{"doctype": dt, "name": n} for dt, n in out]


def _pack(access, doc):
	if not doc.docstatus and not doc.get("is_return"):
		refresh_sale_rates(access, doc)
		for row in doc.items:
			gp = flt(row.selling_rate) - flt(row.rate) if flt(row.selling_rate) else 0
			row.gross_profit_amount = flt(gp, 2)
			row.gross_profit_percentage = flt(gp / flt(row.rate) * 100, 2) if flt(row.rate) else 0
	modes = []
	for row in doc.items:
		if access.allow_gst_per_piece:
			pricing.find_gst_per_piece(row)
		pricing.adopt_plain_row(row)
		modes.append(pricing.infer_modes(row))
	data = doc.as_dict(convert_dates_to_str=True)
	barcodes = latest_barcodes([(r.item_code, r.uom) for r in doc.items])
	for row, mode in zip(data["items"], modes, strict=True):
		row["barcode"] = row.get("barcode") or barcodes.get((row["item_code"], row["uom"]))  # orders and invoices have no such field
		row["_modes"] = mode
		if access.hide_profit:
			for field in ("selling_rate", "gross_profit_amount", "gross_profit_percentage"):
				row[field] = 0
	return {
		"doc": data,
		"precision": _precision(access, doc),
		"stock": stock_map([(r.item_code, r.warehouse or doc.get("set_warehouse")) for r in doc.items]),
		"next": _next_step(access, doc),
		"links": _links(doc),
		**discount.for_screen(access, doc, data),
	}


@frappe.whitelist()
def get_doc(profile, doctype, name):
	_check_doctype(doctype)
	access = Access(profile)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	access.check_view(doc)
	return _pack(access, doc)


@frappe.whitelist()
def exchange_rate(from_currency, to_currency, date=None):
	from erpnext.setup.utils import get_exchange_rate

	return get_exchange_rate(from_currency, to_currency, date or nowdate(), "for_buying")


@frappe.whitelist()
def supplier_defaults(profile, supplier):
	access = Access(profile)
	doc = frappe.get_cached_doc("Supplier", supplier)
	doc.check_permission("read")
	return {
		"supplier_name": doc.supplier_name,
		"currency": doc.default_currency,
		"payment_terms_template": doc.payment_terms,
		"gst_per_piece": supplier_gst_per_piece(access, supplier),
	}


# ---------------------------------------------------------------- save
def _apply_flow(access, doc):
	"""Which documents may be made without a source, and when an invoice updates stock."""
	if doc.get("is_return"):
		frappe.throw(_("Returns are handled on the standard form."))
	if doc.doctype == PR:
		if any(not r.purchase_order and not r.purchase_invoice for r in doc.items):
			access.require("allow_direct_receipt", _("A Purchase Receipt must be made from a Purchase Order."))
	elif doc.doctype == PI:
		from_receipt = [r for r in doc.items if r.purchase_receipt]
		from_order = [r for r in doc.items if r.purchase_order and not r.purchase_receipt]
		direct = [r for r in doc.items if not r.purchase_order and not r.purchase_receipt]
		if direct:
			access.require(
				"allow_direct_invoice", _("A Purchase Invoice must be made from a Purchase Order or Purchase Receipt.")
			)
		if from_receipt:
			if from_order or (direct and access.bypass_purchase_receipt):
				frappe.throw(
					_("Rows from a Purchase Receipt are already in stock. Put the other items on a separate invoice.")
				)
			doc.update_stock = 0
		elif access.bypass_purchase_receipt:
			doc.update_stock = 1 if from_order else cint(doc.update_stock)
		else:
			if from_order:
				access.require(
					"bypass_purchase_receipt", _("Make a Purchase Receipt first, then the invoice from that receipt.")
				)
			doc.update_stock = 0


SOURCE_ROW = {
	"pr_detail": f"{PR} Item",
	"po_detail": f"{PO} Item",
	"purchase_order_item": f"{PO} Item",
}


def _source_row(row, stored):
	"""The row as saved before, or the order / receipt row it was made from."""
	source = stored.get(row.name)
	if source and source.item_code == row.item_code:
		return frappe._dict(source.as_dict())
	for link, child in SOURCE_ROW.items():
		if row.get(link):
			return frappe.db.get_value(child, row.get(link), "*", as_dict=True)
	return None


def _list_prices(access, doc, row):
	return pricing_for(
		access, frappe.get_cached_doc("Item", row.item_code), row.uom, flt(row.conversion_factor) or 1, doc.supplier,
		doc.company, doc.get(DATE_FIELD[doc.doctype]), doc.conversion_rate,
	)  # fmt: skip


def _restore_sale_rate(access, doc, before):
	"""Hidden (the screen has only a zero) or locked: use the sale rate the row should have."""
	stored = {r.name: r for r in before.items} if before else {}
	for row in doc.items:
		source = _source_row(row, stored)
		row.selling_rate = flt(source.selling_rate) if source else _list_prices(access, doc, row)["selling_rate"]


def _lock_gst_per_piece(access, doc, before):
	"""Not offered by this profile: only rows that already have it, or come from a row that has it, keep it."""
	stored = {r.name: r for r in before.items} if before else {}
	for row in doc.items:
		if cint(row.get("gst_per_piece")):
			source = _source_row(row, stored)
			row.gst_per_piece = cint(source.get("gst_per_piece")) if source else 0


def _lock_prices(access, doc, before):
	"""Profile does not allow price changes: put back the prices the row should have."""
	stored = {r.name: r for r in before.items} if before else {}
	for row in doc.items:
		source = _source_row(row, stored)
		if source:
			pricing.adopt_plain_row(source)
			typed = pricing.infer_modes(source)
			row.update({f: source.get(f) for f in PRICE_INPUTS})
			# a typed amount belongs to the source quantity
			for key in typed:
				field = pricing.PAIRS[key][1]
				row.set(field, flt(flt(source.get(field)) * flt(row.qty) / flt(source.qty), 6) if flt(source.qty) else 0)
			row._modes = typed
		else:
			row.update(_list_prices(access, doc, row))
			row.gst_per_piece = supplier_gst_per_piece(access, doc.supplier)
			row._modes = {}

	_lock_order_discount(access, doc, before)


def _lock_order_discount(access, doc, before):
	"""Only the discount already saved, or up to the one on the source documents."""
	amount, percent = flt(doc.discount_amount), flt(doc.additional_discount_percentage)
	if not amount and not percent:
		return
	if before:
		saved, saved_percent = discount.total(access, before), flt(before.additional_discount_percentage)
		ok = percent == saved_percent and (bool(percent) or abs(amount - saved) < 0.01)
	else:
		source_type, field = (PR, "purchase_receipt") if any(r.get("purchase_receipt") for r in doc.items) else (PO, "purchase_order")
		sources = [frappe.get_doc(source_type, n) for n in {r.get(field) for r in doc.items if r.get(field)}]
		ok = amount <= sum(discount.total(access, s) for s in sources) + 0.01 and percent <= max(
			[flt(s.additional_discount_percentage) for s in sources] or [0]
		)
	if not ok:
		access.require("allow_price_change", _("You cannot change the order discount."))


def _check_qty(access, doc):
	digits = access.decimals.qty
	if digits is None or _keeps_decimals(doc):
		return
	for row in doc.items:
		if flt(row.qty, digits) != flt(row.qty, 6):
			frappe.throw(_("Row {0}: Qty can have {1} decimals, not {2}.").format(row.idx, digits, row.qty))


def _prepare(access, data):
	"""Client document -> validated, recalculated document, ready to save."""
	doctype = data.get("doctype")
	_check_doctype(doctype)
	name = data.get("name")
	is_new = data.get("__islocal") or not name or str(name).startswith("new-")

	for row in data.get("items") or []:
		row["doctype"] = f"{doctype} Item"
	rows_modes = [row.pop("_modes", None) or {} for row in data.get("items") or []]

	before = None
	if is_new:
		for key in ("name", "docstatus", "creation", "modified", "owner", "modified_by"):
			data.pop(key, None)
		data["__islocal"] = 1
	else:
		before = frappe.get_doc(doctype, name)
		before.check_permission("write")
		access.check_view(before)
		if before.docstatus != 0:
			frappe.throw(_("{0} is already submitted or cancelled.").format(name))
		data["docstatus"] = 0
	known = {r.name for r in before.items} if before else set()
	for row in data.get("items") or []:
		row["docstatus"] = 0
		if row.get("name") not in known:
			row.pop("name", None)
			row["__islocal"] = 1

	doc = frappe.get_doc(data)
	if not doc.supplier:
		frappe.throw(_("Select a vendor."))
	if not doc.get("items"):
		frappe.throw(_("Add at least one item."))
	for i, (row, modes) in enumerate(zip(doc.items, rows_modes, strict=True), 1):
		row.idx = i
		row._modes = {k: "amt" for k, v in modes.items() if k in pricing.PAIRS and v == "amt"}
		row.warehouse = row.warehouse or doc.get("set_warehouse")
		if flt(row.qty) <= 0:
			frappe.throw(_("Row {0}: enter a quantity for {1}.").format(i, row.item_code))

	access.check_contents(doc)
	_apply_flow(access, doc)
	_set_defaults(access, doc, before)
	if access.hide_profit or (access.update_item_prices and not access.allow_price_change):
		_restore_sale_rate(access, doc, before)
	if any(cint(r.get("gst_per_piece")) for r in doc.items) and f"{doctype} Item" in install.missing_gst_per_piece():
		frappe.throw(
			_("GST per Piece cannot be saved yet, because its field is missing in {0}. Ask your administrator to save the Procurement Profile once, or to run bench migrate.").format(
				_(f"{doctype} Item")
			),
			title=_("Not saved"),
		)
	if not access.allow_gst_per_piece:
		_lock_gst_per_piece(access, doc, before)
	if not access.allow_price_change:
		_lock_prices(access, doc, before)
	refresh_sale_rates(access, doc)

	if not _keeps_decimals(doc):
		rate = access.decimals.rate
		doc.procure_rate_decimals = "" if rate is None else str(rate)
	_check_qty(access, doc)
	prec = _precision(access, doc)
	for row in doc.items:
		pricing.apply(row, row._modes, prec)
		if doctype != PO:
			row.received_qty = flt(row.qty) + flt(row.rejected_qty)
		del row._modes
	pricing.set_header_totals(doc, prec)
	row_taxes.store(access, doc)
	discount.store(access, doc)
	return doc


def _set_defaults(access, doc, before):
	doc.procurement_profile = access.doc.name
	doc.ignore_pricing_rule = 1  # the rate is worked out here
	for field, value in (
		("buying_price_list", access.buying_price_list),
		("sale_price_list", access.sale_price_list),
		("mrp_price_list", access.mrp_price_list),
	):
		if value and not doc.get(field):
			doc.set(field, value)
	if access.letter_head and not doc.letter_head:
		doc.letter_head = access.letter_head
	if flt(doc.discount_amount) or flt(doc.additional_discount_percentage):
		doc.apply_discount_on = doc.apply_discount_on or "Grand Total"

	schedule.set_dimensions(access, doc)

	date_field = DATE_FIELD[doc.doctype]
	doc.set(date_field, doc.get(date_field) or nowdate())
	if doc.doctype == PO:
		if not doc.schedule_date or getdate(doc.schedule_date) < getdate(doc.transaction_date):
			doc.schedule_date = doc.transaction_date
		for row in doc.items:
			row.schedule_date = doc.schedule_date
	else:
		if getdate(doc.posting_date) != getdate(nowdate()):
			doc.set_posting_time = 1
		doc.posting_time = doc.posting_time or nowtime()
	if doc.doctype == PI and doc.due_date and getdate(doc.due_date) < getdate(doc.bill_date or doc.posting_date):
		doc.due_date = doc.bill_date or doc.posting_date

	# the old schedule carries old due dates
	if before and any(
		str(before.get(f) or "") != str(doc.get(f) or "")
		for f in (date_field, "bill_date", "due_date", "payment_terms_template")
		if doc.meta.has_field(f)
	):
		doc.set("payment_schedule", [])


@frappe.whitelist(methods=["POST"])
def save_doc(profile, doc, submit=0):
	access = Access(profile)
	doc = _prepare(access, frappe._dict(frappe.parse_json(doc)))
	if cint(submit):
		access.require("allow_submit", _("You cannot submit documents."))
	doc.save()
	if cint(submit):
		doc.submit()
	# ERPNext reports, per row, that a stock invoice books to the inventory account. That is expected here.
	title = _("Expense Head Changed")
	frappe.local.message_log = [m for m in frappe.local.message_log if m.get("title") != title]
	doc.reload()
	return _pack(access, doc)


@frappe.whitelist(methods=["POST"])
def cancel_doc(profile, doctype, name):
	_check_doctype(doctype)
	access = Access(profile)
	access.require("allow_cancel", _("You cannot cancel documents."))
	doc = frappe.get_doc(doctype, name)
	access.check_view(doc)
	doc.cancel()
	doc.reload()
	return _pack(access, doc)


@frappe.whitelist(methods=["POST"])
def delete_doc(profile, doctype, name):
	_check_doctype(doctype)
	access = Access(profile)
	access.require("allow_delete", _("You cannot delete documents."))
	doc = frappe.get_doc(doctype, name)
	access.check_view(doc)
	if doc.docstatus != 0:
		frappe.throw(_("Only drafts can be deleted here."))
	frappe.delete_doc(doctype, name)


@frappe.whitelist()
def amend_doc(profile, doctype, name):
	"""An unsaved copy of a cancelled document."""
	_check_doctype(doctype)
	access = Access(profile)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	access.check_view(doc)
	if doc.docstatus != 2:
		frappe.throw(_("Only a cancelled document can be amended."))
	new = frappe.copy_doc(doc)
	new.amended_from = doc.name
	new.set("payment_schedule", [])
	return _pack(access, new)


@frappe.whitelist(methods=["POST"])
def close_order(profile, name, close):
	access = Access(profile)
	doc = frappe.get_doc(PO, name)
	doc.check_permission("submit")
	access.check_view(doc)
	if doc.docstatus != 1:
		frappe.throw(_("Submit the Purchase Order first."))
	doc.update_status("Closed" if cint(close) else "Submitted")
	doc.reload()
	return _pack(access, doc)


# ---------------------------------------------------------------- PO -> receipt / invoice
@frappe.whitelist()
def pending_sources(profile, target, supplier=None, txt="", source=None):
	"""Documents that can still be turned into `target`."""
	access = Access(profile)
	if target == PR or access.bypass_purchase_receipt:
		groups = [PO]
	else:
		groups = [PR]
	if target == PI and access.bypass_purchase_receipt:
		groups.append(PR)  # receipts made before the bypass was switched on

	if source:
		groups = [g for g in groups if g == source]

	out = []
	for source in groups:
		conditions = [["docstatus", "=", 1]]
		if source == PO:
			conditions += [["status", "in", ["To Receive and Bill", "To Receive"]]]
		else:
			conditions += [["status", "in", ["To Bill", "Partly Billed"]], ["is_return", "=", 0]]
		if supplier:
			conditions.append(["supplier", "=", supplier])
		table = frappe.qb.DocType(source)
		query = _base_query(
			access, source,
			["name", DATE_FIELD[source], "supplier", "supplier_name", "company", "currency", "grand_total", "status"],
			conditions,
		)  # fmt: skip
		for word in (txt or "").split():
			query = query.where(table.name.like(f"%{word}%") | table.supplier_name.like(f"%{word}%"))
		for r in query.orderby(table.creation, order=frappe.qb.desc).limit(100).run(as_dict=True):
			r.doctype, r.date = source, r.pop(DATE_FIELD[source])
			out.append(r)
	return out


@frappe.whitelist()
def make_next(profile, target, sources):
	"""Map one or more submitted documents into an unsaved receipt or invoice."""
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice as po_to_pi
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt as po_to_pr
	from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice as pr_to_pi

	access = Access(profile)
	mappers = {(PO, PR): po_to_pr, (PR, PI): pr_to_pi}
	if access.bypass_purchase_receipt:
		mappers = {(PO, PI): po_to_pi, (PR, PI): pr_to_pi}

	sources = frappe.parse_json(sources)
	docs = [frappe.get_doc(s["doctype"], s["name"]) for s in sources if s["doctype"] in DATE_FIELD]
	if not docs:
		frappe.throw(_("Select a document."))
	for doc in docs:
		doc.check_permission("read")
		access.check_view(doc)
	if len({(d.doctype, d.supplier, d.company, d.currency) for d in docs}) > 1:
		frappe.throw(_("Selected documents must have the same type, vendor, company and currency."))
	mapper = mappers.get((docs[0].doctype, target))
	if not mapper:
		frappe.throw(_("Your Procurement Profile does not allow a {0} from a {1}.").format(_(target), _(docs[0].doctype)))

	new = None
	for doc in docs:
		new = mapper(doc.name, new)

	source_qty, received = {}, {}
	for doc in docs:
		for r in doc.items:
			source_qty[r.name] = r.qty
			received[r.name] = flt(r.get("received_qty")) if doc.doctype == PO else 0

	link = {PR: "purchase_order_item", PI: "pr_detail" if docs[0].doctype == PR else "po_detail"}[target]
	prec = _precision(access, new)
	keep = []
	for row in new.items:
		old_qty = source_qty.get(row.get(link))
		if docs[0].doctype == PO and target == PI:
			# goods already received on a Purchase Receipt must not enter stock a second time
			row.qty = min(flt(row.qty), flt(old_qty) - received.get(row.get(link), 0))
		if flt(row.qty) <= 0:
			continue
		if access.restricts_warehouse and row.warehouse and row.warehouse not in access.all_warehouses:
			continue
		pricing.adopt_plain_row(row)
		pricing.rescale(row, old_qty, prec)
		keep.append(row)
	if not keep:
		frappe.throw(_("Nothing is pending on the selected documents for your warehouses."))
	new.set("items", keep)
	for i, row in enumerate(new.items, 1):
		row.idx = i

	new.procurement_profile = access.doc.name
	if target == PI:
		new.update_stock = 1 if docs[0].doctype == PO else 0
	warehouses = {r.warehouse for r in new.items}
	if new.meta.has_field("set_warehouse"):
		new.set_warehouse = warehouses.pop() if len(warehouses) == 1 else None
	pricing.set_header_totals(new, prec)
	row_taxes.store(access, new)
	discount.map_from(access, docs, new)
	new.run_method("calculate_taxes_and_totals")
	return _pack(access, new)

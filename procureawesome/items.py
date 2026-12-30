"""Item lookup: prices, last purchase and stock."""

import frappe
from frappe import _
from frappe.query_builder.functions import Coalesce, Max, Sum
from frappe.utils import flt, getdate, nowdate
from pypika.functions import NullIf
from pypika.terms import Case

from procureawesome import pricing
from procureawesome.profile import Access

SOURCES = {
	"Purchase Order": "transaction_date",
	"Purchase Receipt": "posting_date",
	"Purchase Invoice": "posting_date",
}
GROUP_LIMIT = 500  # items loaded by one item group
COPIED = ("discount_percentage_up", "tax_on", "gst_", "advance_tax", "discount_on", "special_discount")


def stock_map(pairs):
	"""{item::warehouse: qty}"""
	pairs = {(i, w) for i, w in pairs if i and w}
	if not pairs:
		return {}
	rows = frappe.get_all(
		"Bin",
		{"item_code": ["in", list({p[0] for p in pairs})], "warehouse": ["in", list({p[1] for p in pairs})]},
		["item_code", "warehouse", "actual_qty"],
	)
	return {f"{r.item_code}::{r.warehouse}": flt(r.actual_qty) for r in rows}


def last_purchases(item_code, companies, supplier=None, limit=1):
	"""Latest submitted purchase rows of an item over PO, receipt and invoice, newest first."""
	found = []
	for doctype, date_field in SOURCES.items():
		parent, child = frappe.qb.DocType(doctype), frappe.qb.DocType(f"{doctype} Item")
		query = (
			frappe.qb.from_(child)
			.join(parent)
			.on(parent.name == child.parent)
			.select(
				child.star,
				parent[date_field].as_("date"),
				parent.supplier,
				parent.supplier_name,
				parent.conversion_rate,
				parent.creation.as_("parent_creation"),
				parent.procurement_profile,
			)
			.where((child.item_code == item_code) & (child.docstatus == 1) & (child.qty > 0))
			.where(parent.company.isin(companies))
			.orderby(parent[date_field], order=frappe.qb.desc)
			.orderby(parent.creation, order=frappe.qb.desc)
			.limit(limit)
		)
		if supplier:
			query = query.where(parent.supplier == supplier)
		for row in query.run(as_dict=True):
			row.source = doctype
			found.append(row)
	found.sort(key=lambda r: (r.date, r.parent_creation), reverse=True)
	return found[:limit]


def supplier_gst_per_piece(access, supplier):
	"""Did the last document of this supplier have GST per piece?"""
	if not access.allow_gst_per_piece or not supplier:
		return 0
	latest = None
	for doctype in SOURCES:
		found = frappe.get_all(
			doctype,
			{"supplier": supplier, "company": ["in", access.companies], "docstatus": ["<", 2], "procurement_profile": ["is", "set"]},
			["name", "creation"], order_by="creation desc", limit=1,
		)  # fmt: skip
		if found and (not latest or found[0].creation > latest[1].creation):
			latest = (doctype, found[0])
	if not latest:
		return 0
	return int(bool(frappe.db.exists(f"{latest[0]} Item", {"parent": latest[1].name, "gst_per_piece": 1})))


def price_list_rate(price_list, item, uom, factor, date, supplier=None):
	if not price_list:
		return 0
	rows = frappe.get_all(
		"Item Price",
		{"price_list": price_list, "item_code": item.name},
		["price_list_rate", "uom", "valid_from", "valid_upto", "supplier", "customer", "batch_no", "packing_unit"],
	)
	best = None
	for r in rows:
		if (r.valid_from and getdate(r.valid_from) > date) or (r.valid_upto and getdate(r.valid_upto) < date):
			continue
		if r.customer or r.batch_no or r.packing_unit or (r.supplier and r.supplier != supplier):
			continue
		price_uom = r.uom or item.stock_uom
		if price_uom not in (uom, item.stock_uom):
			continue
		rate = flt(r.price_list_rate) * (1 if price_uom == uom else factor)
		key = (bool(r.supplier), price_uom == uom, getdate(r.valid_from) if r.valid_from else getdate("1900-01-01"))
		if not best or key > best[0]:
			best = (key, rate)
	return best[1] if best else 0


def refresh_sale_rates(access, doc):
	"""Sale Rate of the rows of a draft, for the UOM of the row.

	The old client script stored the list price of one piece on carton rows. Unless purchases set the
	sale prices, Sale Rate is just the list price, so it is read again. If they do, a typed rate stays
	and only a rate that is exactly the unconverted piece price is corrected.
	"""
	for row in doc.items:
		if not row.item_code:
			continue
		factor = flt(row.conversion_factor) or 1
		listed = price_list_rate(
			access.sale_price_list, frappe.get_cached_doc("Item", row.item_code), row.uom, factor,
			getdate(doc.get(SOURCES[doc.doctype]) or nowdate()),
		) / (flt(doc.conversion_rate) or 1)  # fmt: skip
		if access.decimals.rate is not None:
			listed = flt(listed, access.decimals.rate)
		if not listed:
			continue
		unconverted = factor != 1 and abs(flt(row.selling_rate) * factor - listed) < 0.01 * factor
		if not access.update_item_prices or unconverted:
			row.selling_rate = listed


def pricing_for(access, item, uom, factor, supplier, company, date, conversion_rate=1):
	"""Prices of one row, in the document currency and the given UOM."""
	date, conversion_rate = getdate(date or nowdate()), flt(conversion_rate) or 1
	in_doc_currency = lambda v: flt(v) / conversion_rate  # noqa: E731

	out = {
		"unit_price": in_doc_currency(price_list_rate(access.buying_price_list, item, uom, factor, date, supplier)),
		"selling_rate": in_doc_currency(price_list_rate(access.sale_price_list, item, uom, factor, date)),
		"maximum_retail_price": in_doc_currency(price_list_rate(access.mrp_price_list, item, uom, factor, date)),
		"discount_percentage_up": 0,
		"tax_on": "DA",
		"gst_": 0,
		"advance_tax": 0,
		"discount_on": "GA",
		"special_discount": 0,
		"last_purchase_rate": 0,
		"supplier_last_buying_rate": 0,
	}

	def to_this_row(last, value):
		return flt(value) * factor / (flt(last.conversion_factor) or 1) * (flt(last.conversion_rate) or 1) / conversion_rate

	last = next(iter(last_purchases(item.name, [company])), None)
	if last:
		out["last_purchase_rate"] = to_this_row(last, last.rate)
		if access.use_last_purchase:
			pricing.repair_percent(last)
			for field in COPIED:
				if last.get(field):
					out[field] = last[field]
			prices = {f: to_this_row(last, last.get(f)) for f in ("unit_price", "selling_rate", "maximum_retail_price")}
			if not prices["unit_price"]:
				# bought outside this screen: the rate is all there is, taxes and discount included
				prices["unit_price"] = out["last_purchase_rate"]
				out.update({f: 0 for f in ("discount_percentage_up", "gst_", "advance_tax", "special_discount")})
			for field, value in prices.items():
				# when purchases write the price lists, the list is the newest price; an old purchase must not undo it
				last_wins = access.use_last_purchase_prices and not (access.update_item_prices and field != "unit_price")
				# Sale Rate is a list price. Documents made outside this screen may hold the price of one piece on a carton row
				if field == "selling_rate" or (field == "maximum_retail_price" and not last.procurement_profile):
					last_wins = False
				if value and (last_wins or not out[field]):
					out[field] = value
	if supplier:
		mine = next(iter(last_purchases(item.name, [company], supplier)), None)
		if mine:
			out["supplier_last_buying_rate"] = to_this_row(mine, mine.rate)

	# what is shown is what is calculated with
	digits = access.decimals
	for kind, fields in (
		("rate", ("unit_price", "selling_rate", "maximum_retail_price")),
		("tax_percent", ("gst_", "advance_tax")),
		("discount_percent", ("discount_percentage_up", "special_discount")),
	):
		if digits[kind] is not None:
			for field in fields:
				out[field] = flt(out[field], digits[kind])
	return out


def uom_factors(item):
	factors = {item.stock_uom: 1}
	for d in item.uoms:
		factors[d.uom] = flt(d.conversion_factor) or 1
	return factors


def latest_barcodes(pairs):
	"""{(item, uom): barcode}. The last row of the item's Barcodes table is the newest one.

	A barcode of the UOM of the row, or one without a UOM, goes before that of another UOM.
	"""
	pairs = {(i, u) for i, u in pairs if i}
	rows = {}
	for d in frappe.get_all(
		"Item Barcode", {"parent": ["in", list({p[0] for p in pairs}) or [""]], "parenttype": "Item"},
		["parent", "barcode", "uom"], order_by="idx",
	):  # fmt: skip
		rows.setdefault(d.parent, []).append(d)
	out = {}
	for item_code, uom in pairs:
		mine = rows.get(item_code, [])
		fitting = [d for d in mine if not d.uom or d.uom == uom] or mine
		out[item_code, uom] = fitting[-1].barcode if fitting else None
	return out


@frappe.whitelist()
def get_item(profile, company, search=None, item_code=None, uom=None, supplier=None, warehouse=None, date=None, conversion_rate=1):
	"""Everything a new row needs. `search` is a barcode or an item code."""
	access = Access(profile)
	if company not in access.companies:
		frappe.throw(_("Company {0} is not allowed in your Procurement Profile.").format(company))

	if not item_code:
		search = (search or "").strip()
		hit = frappe.db.get_value("Item Barcode", {"barcode": search}, ["parent", "uom"], as_dict=True)
		if hit:
			item_code, uom = hit.parent, uom or hit.uom  # an old barcode finds the item as well
		elif search and frappe.db.exists("Item", search):
			item_code = search
		else:
			frappe.throw(_("Barcode not found: {0}").format(frappe.utils.escape_html(search)))

	return _new_row(access, item_code, uom, company, supplier, warehouse, date, conversion_rate)


@frappe.whitelist()
def get_items(profile, company, item_codes, supplier=None, warehouse=None, date=None, conversion_rate=1):
	"""New rows for several items at once. One that cannot be bought does not stop the others."""
	access = Access(profile)
	if company not in access.companies:
		frappe.throw(_("Company {0} is not allowed in your Procurement Profile.").format(company))
	rows, skipped = [], []
	for item_code in frappe.parse_json(item_codes)[:100]:
		try:
			rows.append(_new_row(access, item_code, None, company, supplier, warehouse, date, conversion_rate))
		except (frappe.ValidationError, frappe.PermissionError) as e:
			frappe.clear_last_message()
			skipped.append(str(e) or item_code)
	return {"rows": rows, "skipped": skipped}


@frappe.whitelist()
def group_items(profile, item_group):
	"""Items of a group and the groups under it that this profile may buy."""
	access = Access(profile)
	groups = [g for g in Access._expand("Item Group", [item_group]) if not access.item_groups or g in access.item_groups]
	return frappe.get_list(
		"Item",
		{"item_group": ["in", groups or [""]], "disabled": 0, "is_purchase_item": 1, "has_variants": 0},
		pluck="name", order_by="item_name, name", limit=GROUP_LIMIT + 1,
	)  # fmt: skip


def _new_row(access, item_code, uom, company, supplier, warehouse, date, conversion_rate):
	item = frappe.get_cached_doc("Item", item_code)
	item.check_permission("read")
	if item.disabled or not item.is_purchase_item or item.has_variants:
		frappe.throw(_("{0} cannot be purchased (disabled, a template, or not a purchase item).").format(item.name))
	if access.item_groups and item.item_group not in access.item_groups:
		frappe.throw(_("Item group {0} of {1} is not allowed in your Procurement Profile.").format(item.item_group, item.name))

	factors = uom_factors(item)
	uom = uom or item.purchase_uom or item.stock_uom
	factor = factors.get(uom)
	if not factor:
		frappe.throw(_("UOM {0} is not set up on item {1}.").format(uom, item.name))

	prices = pricing_for(access, item, uom, factor, supplier, company, date, conversion_rate)
	if access.hide_profit:
		prices["selling_rate"] = 0
	return {
		"item_code": item.name,
		"item_name": item.item_name,
		"description": item.description or item.item_name,
		"item_group": item.item_group,
		"stock_uom": item.stock_uom,
		"uom": uom,
		"conversion_factor": factor,
		"barcode": latest_barcodes([(item.name, uom)])[item.name, uom],
		"uoms": list(factors),
		"stock": stock_map([(item.name, warehouse)]),
		**prices,
	}


@frappe.whitelist()
def item_groups(profile):
	"""Groups to filter by, as a tree: those of the profile, or all."""
	access = Access(profile)
	frappe.has_permission("Item", "read", throw=True)
	filters = {"name": ["in", access.item_groups]} if access.item_groups else {"parent_item_group": ["is", "set"]}
	out, open_until = [], []
	for g in frappe.get_all("Item Group", filters, ["name", "lft", "rgt"], order_by="lft"):
		while open_until and open_until[-1] < g.lft:
			open_until.pop()
		out.append({"name": g.name, "level": len(open_until)})
		open_until.append(g.rgt)
	return out


def _number_filter(column, value):
	"""5, >5, >=5, <5 or <=5"""
	value = value.replace(",", "").replace(" ", "")
	op = next((o for o in (">=", "<=", ">", "<") if value.startswith(o)), "")
	number = flt(value[len(op) :])
	return {">=": column >= number, "<=": column <= number, ">": column > number, "<": column < number, "": column == number}[op]


@frappe.whitelist()
def search_items(profile, txt="", warehouse=None, item_group=None, start=0, columns=None, sort_by="name", sort_order="asc",
	supplier=None, company=None):  # fmt: skip
	"""Products for the popup. `columns` is {column: text} of the boxes under the headings.

	With a supplier: only the items mapped to it.
	"""
	from procureawesome.schedule import mapping

	access = Access(profile)
	frappe.has_permission("Item", "read", throw=True)
	item, code, bin_ = frappe.qb.DocType("Item"), frappe.qb.DocType("Item Barcode"), frappe.qb.DocType("Bin")
	warehouses = [warehouse] if warehouse in access.all_warehouses else access.all_warehouses
	in_stock = (
		frappe.qb.from_(bin_).select(bin_.item_code, Sum(bin_.actual_qty).as_("qty"))
		.where(bin_.warehouse.isin(warehouses or [""])).groupby(bin_.item_code)
	).as_("in_stock")  # fmt: skip
	newest = frappe.qb.from_(code).select(code.parent, Max(code.idx).as_("idx")).groupby(code.parent).as_("newest")
	last_code = (
		frappe.qb.from_(code).join(newest).on((newest.parent == code.parent) & (newest.idx == code.idx))
		.select(code.parent, Max(code.barcode).as_("barcode")).groupby(code.parent)
	).as_("last_code")  # fmt: skip
	stock = Coalesce(in_stock.qty, 0)
	uom = Coalesce(NullIf(item.purchase_uom, ""), item.stock_uom)  # get_item adds the row in this UOM
	query = (
		frappe.qb.from_(item)
		.left_join(in_stock).on(in_stock.item_code == item.name)
		.left_join(last_code).on(last_code.parent == item.name)
		.where((item.disabled == 0) & (item.is_purchase_item == 1) & (item.has_variants == 0))
	)  # fmt: skip

	def has_barcode(like):
		return item.name.isin(frappe.qb.from_(code).select(code.parent).where(code.barcode.like(like)))

	# every word must match, in any order
	for word in (txt or "").split():
		like = f"%{word}%"
		query = query.where(item.name.like(like) | item.item_name.like(like) | has_barcode(like))
	fields = {"name": item.name, "item_name": item.item_name, "item_group": item.item_group, "uom": uom}
	for column, value in (frappe.parse_json(columns) or {}).items():
		value = str(value or "").strip()
		if not value:
			continue
		if column == "actual_qty":
			query = query.where(_number_filter(stock, value))
		elif column == "barcode":
			query = query.where(has_barcode(f"%{value}%"))
		elif column in fields:
			for word in value.split():
				query = query.where(fields[column].like(f"%{word}%"))

	if supplier:
		query = query.where(item.name.isin(list(mapping(access, supplier, company, warehouse)) or [""]))
	groups = access.item_groups
	if item_group:
		picked = Access._expand("Item Group", [item_group])
		groups = [g for g in picked if not groups or g in groups] or [""]
	if groups:
		query = query.where(item.item_group.isin(groups))

	order = frappe.qb.desc if sort_order == "desc" else frappe.qb.asc
	by = {**fields, "barcode": last_code.barcode, "actual_qty": stock}.get(sort_by, item.name)
	if sort_by == "barcode":
		query = query.orderby(Case().when(last_code.barcode.isnull(), 1).else_(0))  # without a barcode: always last
	rows = (
		query.select(
			item.name, item.item_name, item.item_group, item.stock_uom, uom.as_("uom"), stock.as_("actual_qty"), last_code.barcode
		)
		.orderby(by, order=order)
		.orderby(item.name)  # equal values keep their place from page to page
		.limit(50)
		.offset(frappe.utils.cint(start))
		.run(as_dict=True)
	)
	for r in rows:
		r.actual_qty = flt(r.actual_qty)
	return rows


@frappe.whitelist()
def price_history(profile, item_code, supplier=None):
	"""TP Analysis: the last purchases of an item."""
	access = Access(profile)
	frappe.has_permission("Purchase Order", "read", throw=True)
	fields = (
		"source", "parent", "date", "supplier_name", "qty", "uom", "unit_price", "discount_percentage_up",
		"gst_", "advance_tax", "rate", "maximum_retail_price",
	)
	return [
		{f: row.get(f) for f in fields} for row in last_purchases(item_code, access.companies, supplier, limit=20)
	]

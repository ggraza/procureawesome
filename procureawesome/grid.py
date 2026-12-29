"""Columns of the items table and of the three lists: order, width, hidden and sticky.

For a user, for a profile, or as shipped.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint

from procureawesome.profile import Access

PREFERENCE = "Procurement User Preference"
# {table: (field, label, width, shown)}. The same as GRID_COLUMNS and LIST_COLUMNS in config.js (tests/test_flow.py compares them)
COLUMNS = {
	"items": (
		("barcode", "Barcode", 140, True),
		("item_name", "Product Name", 270, True),
		("uom", "UOM", 80, True),
		("qty", "Qty", 70, True),
		("unit_price", "Unit Price", 90, True),
		("selling_rate", "Sale Rate", 80, True),
		("_stock", "Sys Qty", 95, True),
		("maximum_retail_price", "M.R.P", 80, True),
		("amount_up", "Amount", 95, True),
		("discount_percentage_up", "Disc %", 70, True),
		("discount_amount_up", "Disc Amt", 85, True),
		("after_discount_amount", "After Disc Amt", 95, True),
		("tax_on", "Tax on", 72, True),
		("gst_", "GST %", 70, True),
		("gst_amount", "GST Amt", 85, True),
		("advance_tax", "Adv Tax %", 70, True),
		("advance_tax_amount", "Adv Tax Amt", 80, True),
		("discount_on", "Disc on", 68, True),
		("special_discount", "Special Disc %", 75, True),
		("special_discount_amount", "Special Disc Amt", 85, True),
		("_gross", "Gross Amt", 95, True),
		("amount", "Net Amount", 100, True),
		("rate", "Net TP", 85, True),
		("last_purchase_rate", "Last TP", 80, True),
		("supplier_last_buying_rate", "V Last TP", 80, True),
		("buying_difference", "TP Diff", 75, True),
		("gross_profit_percentage", "GP %", 65, True),
		("gross_profit_amount", "GP Amt", 75, True),
		("warehouse", "Location", 160, False),
	),
	"Purchase Order": (
		("name", "PO NO", 170, True),
		("transaction_date", "PO Date", 125, True),
		("supplier_name", "Vendor Name", 230, True),
		("grand_total", "Net Total", 125, True),
		("rounded_total", "Rounded Total", 130, True),
		("status", "Status", 150, True),
		("schedule_date", "Delivery Date", 125, True),
		("company", "Branch", 160, True),
		("remarks", "Remarks", 160, True),
		("owner", "Entry User", 140, True),
		("creation", "Entry Date", 130, True),
	),
	"Purchase Receipt": (
		("name", "Receipt NO", 170, True),
		("posting_date", "Receipt Date", 125, True),
		("supplier_name", "Vendor Name", 230, True),
		("grand_total", "Net Total", 125, True),
		("rounded_total", "Rounded Total", 130, True),
		("status", "Status", 150, True),
		("supplier_delivery_note", "Vendor DC No", 130, True),
		("set_warehouse", "Location", 160, True),
		("company", "Branch", 160, True),
		("remarks", "Remarks", 160, True),
		("owner", "Entry User", 140, True),
		("creation", "Entry Date", 130, True),
	),
	"Purchase Invoice": (
		("name", "Invoice NO", 170, True),
		("posting_date", "Invoice Date", 125, True),
		("supplier_name", "Vendor Name", 230, True),
		("grand_total", "Net Total", 125, True),
		("rounded_total", "Rounded Total", 130, True),
		("status", "Status", 150, True),
		("bill_no", "Vendor Bill No", 130, True),
		("update_stock", "Update Stock", 110, True),
		("company", "Branch", 160, True),
		("remarks", "Remarks", 160, True),
		("owner", "Entry User", 140, True),
		("creation", "Entry Date", 130, True),
	),
}
DEFAULT = {table: {c[0]: c for c in columns} for table, columns in COLUMNS.items()}
ALWAYS = {"items": ("item_name", "qty")}  # in the lists: the number
PROFILE_FIELD = {
	"items": "grid_columns",
	"Purchase Order": "po_list_columns",
	"Purchase Receipt": "pr_list_columns",
	"Purchase Invoice": "pi_list_columns",
}


def always(table):
	return ALWAYS.get(table, ("name",))


def _check(table):
	if table not in COLUMNS:
		frappe.throw(_("Not supported: {0}").format(frappe.utils.escape_html(str(table))))


def clean(table, layout=None):
	"""A complete layout: unknown columns dropped, new ones put next to their usual neighbour."""
	layout, default = layout or {}, DEFAULT[table]
	order = list(dict.fromkeys(f for f in layout.get("order") or [] if f in default))
	hidden = layout.get("hidden")
	known = set(order)
	names = list(default)
	for i, field in enumerate(names):
		if field not in order:
			order.insert(order.index(names[i - 1]) + 1 if i else 0, field)
	if hidden is None:
		hidden = [f for f in order if not default[f][3]]
	else:
		# a column added by an update is hidden only if it is hidden as shipped
		hidden = [f for f in order if (f in hidden if f in known or not known else not default[f][3])]
	widths = {f: min(max(cint(w), 44), 800) for f, w in (layout.get("widths") or {}).items() if f in default and cint(w)}
	return {
		"order": order,
		"hidden": [f for f in hidden if f not in always(table)],
		"widths": widths,
		"sticky": [f for f in order if f in (layout.get("sticky") or [])],
	}


def of_profile(doc, table):
	rows = doc.get(PROFILE_FIELD[table])
	if not rows:
		return clean(table)
	return clean(
		table,
		{
			"order": [r.column for r in rows],
			"hidden": [r.column for r in rows if not r.show],
			"widths": {r.column: r.width for r in rows},
			"sticky": [r.column for r in rows if r.sticky],
		},
	)


def _own():
	"""{table: layout} the session user arranged."""
	row = frappe.db.get_value(PREFERENCE, {"user": frappe.session.user}, ["grid_layout", "list_layouts"], as_dict=True)
	if not row:
		return {}
	return {**json.loads(row.list_layouts or "{}"), **({"items": json.loads(row.grid_layout)} if row.grid_layout else {})}


def for_screen(access):
	own = _own() if access.doc.allow_column_change else {}
	return {
		"tables": {
			t: {"layout": clean(t, own[t]) if own.get(t) else of_profile(access.doc, t), "own": bool(own.get(t))} for t in COLUMNS
		},
		"may_change": bool(access.doc.allow_column_change),
		"can_set_profile": bool(frappe.has_permission("Procurement Profile", "write", access.doc)),
	}


@frappe.whitelist(methods=["POST"])
def save_layout(profile, layout=None, table="items"):
	"""For the session user. Without a layout: back to the one of the profile."""
	_check(table)
	access = Access(profile)
	if not access.doc.allow_column_change:
		frappe.throw(_("Your Procurement Profile sets the columns for everybody."), frappe.PermissionError)
	name = frappe.db.exists(PREFERENCE, {"user": frappe.session.user})
	doc = frappe.get_doc(PREFERENCE, name) if name else frappe.get_doc({"doctype": PREFERENCE, "user": frappe.session.user})
	layout = frappe.parse_json(layout)
	layout = clean(table, layout) if layout else None
	if table == "items":
		doc.grid_layout = json.dumps(layout) if layout else None
	else:
		lists = json.loads(doc.list_layouts or "{}")
		lists.pop(table, None)
		if layout:
			lists[table] = layout
		doc.list_layouts = json.dumps(lists) if lists else None
	# only the own record can be reached here
	doc.save(ignore_permissions=True)
	return for_screen(access)


@frappe.whitelist(methods=["POST"])
def save_profile_layout(profile, layout, table="items"):
	"""For everybody on the profile. Needs the right to edit it."""
	_check(table)
	access = Access(profile)
	doc = frappe.get_doc("Procurement Profile", profile)
	doc.check_permission("write")
	layout = clean(table, frappe.parse_json(layout))
	doc.set(
		PROFILE_FIELD[table],
		[
			{
				"column": f,
				"show": f not in layout["hidden"],
				"sticky": f in layout["sticky"],
				"width": layout["widths"].get(f) or DEFAULT[table][f][2],
			}
			for f in layout["order"]
		],
	)
	doc.save()
	access.doc = doc
	return for_screen(access)


def validate_profile(doc):
	for table, field in PROFILE_FIELD.items():
		default, seen = DEFAULT[table], set()
		for d in doc.get(field) or []:
			where = _("{0}, row {1}").format(_(doc.meta.get_label(field)), d.idx)
			if d.column not in default:
				frappe.throw(_("{0}: there is no column {1}. Use the button Load Standard Columns.").format(where, d.column or "?"))
			if d.column in seen:
				frappe.throw(_("{0}: {1} is there twice.").format(where, _(default[d.column][1])))
			seen.add(d.column)
			d.label = default[d.column][1]
			d.show = 1 if d.column in always(table) else d.show
			d.width = min(max(d.width, 44), 800) if d.width else default[d.column][2]


@frappe.whitelist()
def all_columns(table="items"):
	"""Rows for the tables on the profile."""
	_check(table)
	frappe.has_permission("Procurement Profile", "write", throw=True)
	return [{"column": f, "label": label, "show": cint(shown), "sticky": 0, "width": width} for f, label, width, shown in COLUMNS[table]]

"""Which suppliers are due for an order today, and which items belong to a supplier."""

import frappe
from frappe.utils import flt, getdate, nowdate

from procureawesome.procureawesome.doctype.supplier_schedule.supplier_schedule import DAYS
from procureawesome.profile import Access

PO = "Purchase Order"
ORDER = {"pending": 0, "draft": 1, "created": 2}


@frappe.whitelist()
def today(profile):
	"""The suppliers scheduled for today, each with the state of today's Purchase Order."""
	access = Access(profile)
	date = getdate(nowdate())
	day = DAYS[date.weekday()]
	out = {"date": str(date), "day": day.title(), "rows": []}
	if not access.show_supplier_schedule or not frappe.has_permission("Supplier Schedule", "read"):
		return out

	# get_list: user permissions on company, warehouse and supplier count as well
	rows = frappe.get_list(
		"Supplier Schedule",
		{"enabled": 1, day: 1, "company": ["in", access.companies]},
		["name", "supplier", "supplier_name", "company", "warehouse", "notes"],
		order_by="supplier_name, warehouse",
		limit=0,
	)
	disabled = set(frappe.get_all("Supplier", {"name": ["in", [r.supplier for r in rows] or [""]], "disabled": 1}, pluck="name"))
	rows = [r for r in rows if r.supplier not in disabled and (not r.warehouse or r.warehouse in access.all_warehouses)]
	if not rows:
		return out

	# Every order counts, also one this user may not open: otherwise it would be ordered twice
	orders = frappe.get_all(
		PO,
		{
			"transaction_date": date,
			"docstatus": ["<", 2],
			"company": ["in", access.companies],
			"supplier": ["in", list({r.supplier for r in rows})],
		},
		["name", "supplier", "company", "docstatus", "base_grand_total"],
		order_by="docstatus desc, creation desc",
	)
	warehouses = {}
	for d in frappe.get_all(f"{PO} Item", {"parent": ["in", [o.name for o in orders] or [""]]}, ["parent", "warehouse"]):
		warehouses.setdefault(d.parent, set()).add(d.warehouse)
	may_read = frappe.has_permission(PO, "read")
	for r in rows:
		mine = [
			o for o in orders
			if o.supplier == r.supplier and o.company == r.company and (not r.warehouse or r.warehouse in warehouses.get(o.name, ()))
		]  # fmt: skip
		submitted = [o for o in mine if o.docstatus == 1]
		r.status = "created" if submitted else "draft" if mine else "pending"
		r.orders = [o.name for o in mine] if may_read else []
		r.total = flt(sum(o.base_grand_total for o in submitted or mine)) if may_read else 0
	out["rows"] = sorted(rows, key=lambda r: ORDER[r.status])
	return out


# ---------------------------------------------------------------- item mapping
def mapping(access, supplier, company, warehouse=None):
	"""{item: {qty, cost_center, branch}}. A mapping of the warehouse goes before one of the whole company."""
	if not supplier or company not in access.companies:
		return {}
	parents = frappe.get_all(
		"Supplier Item Mapping",
		{"supplier": supplier, "company": company, "enabled": 1},
		["name", "warehouse", "cost_center", "branch"],
		order_by="creation",
	)
	parents = [p for p in parents if not p.warehouse or p.warehouse == warehouse]
	parents.sort(key=lambda p: not p.warehouse)
	rows = {}
	for d in frappe.get_all(
		"Supplier Item Mapping Item",
		{"parent": ["in", [p.name for p in parents] or [""]], "parenttype": "Supplier Item Mapping"},
		["parent", "item_code", "qty"],
		order_by="idx",
	):
		rows.setdefault(d.parent, []).append(d)
	out = {}
	for p in parents:
		for d in rows.get(p.name, []):
			out.setdefault(d.item_code, frappe._dict(qty=flt(d.qty), cost_center=p.cost_center, branch=p.branch))
	return out


@frappe.whitelist()
def vendor_items(profile, supplier, company, warehouse=None):
	"""Mapped items of a supplier that this profile may buy, with their usual quantity."""
	access = Access(profile)
	found = mapping(access, supplier, company, warehouse)
	filters = {"name": ["in", list(found) or [""]], "disabled": 0, "is_purchase_item": 1, "has_variants": 0}
	if access.item_groups:
		filters["item_group"] = ["in", access.item_groups]
	allowed = set(frappe.get_list("Item", filters, pluck="name", limit=0))
	return [{"item_code": code, "qty": d.qty} for code, d in found.items() if code in allowed]


def set_dimensions(access, doc):
	"""Cost center and branch of the mapping, on rows that have none yet."""
	has_branch = frappe.get_meta(f"{doc.doctype} Item").has_field("branch")
	found = {}
	for row in doc.items:
		if row.warehouse not in found:
			found[row.warehouse] = mapping(access, doc.supplier, doc.company, row.warehouse)
		d = found[row.warehouse].get(row.item_code)
		if not d:
			continue
		if d.cost_center and not row.cost_center:
			row.cost_center = d.cost_center
		if has_branch and d.branch and not row.get("branch"):
			row.branch = d.branch


@frappe.whitelist()
def past_items(supplier, company, warehouse=None):
	"""Everything bought from a supplier so far, last bought first, to fill a new mapping."""
	frappe.has_permission("Supplier Item Mapping", "write", throw=True)
	frappe.has_permission("Supplier", "read", supplier, throw=True)
	frappe.has_permission("Company", "read", company, throw=True)
	item = frappe.qb.DocType("Item")
	last = {}
	for doctype in ("Purchase Order", "Purchase Receipt", "Purchase Invoice"):
		if not frappe.has_permission(doctype, "read"):
			continue
		head, row = frappe.qb.DocType(doctype), frappe.qb.DocType(f"{doctype} Item")
		query = (
			frappe.qb.from_(row).join(head).on(head.name == row.parent).join(item).on(item.name == row.item_code)
			.select(row.item_code, item.item_name, item.item_group, frappe.query_builder.functions.Max(head.creation).as_("at"))
			.where((head.docstatus == 1) & (head.supplier == supplier) & (head.company == company))
			.where((item.disabled == 0) & (item.is_purchase_item == 1))
			.groupby(row.item_code, item.item_name, item.item_group)
		)  # fmt: skip
		if warehouse:
			query = query.where(row.warehouse == warehouse)
		for r in query.run(as_dict=True):
			if r.item_code not in last or last[r.item_code]["at"] < r["at"]:
				last[r.item_code] = r
	return [
		{"item_code": r.item_code, "item_name": r.item_name, "item_group": r.item_group}
		for r in sorted(last.values(), key=lambda r: r["at"], reverse=True)
	]

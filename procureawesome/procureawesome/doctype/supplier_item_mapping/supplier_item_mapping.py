import frappe
from frappe import _
from frappe.model.document import Document

SAME = ("warehouse", "cost_center", "branch")


class SupplierItemMapping(Document):
	def validate(self):
		if self.warehouse:
			company, is_group = frappe.get_cached_value("Warehouse", self.warehouse, ["company", "is_group"])
			if company != self.company or is_group:
				frappe.throw(_("{0} is not a warehouse of {1} that can hold stock.").format(self.warehouse, self.company))
		if self.cost_center:
			company, is_group = frappe.get_cached_value("Cost Center", self.cost_center, ["company", "is_group"])
			if company != self.company or is_group:
				frappe.throw(_("{0} is not a cost center of {1} that can be posted to.").format(self.cost_center, self.company))
		seen = {}
		for row in self.items:
			if row.item_code in seen:
				frappe.throw(_("Row {0}: {1} is already in row {2}.").format(row.idx, row.item_code, seen[row.item_code]))
			seen[row.item_code] = row.idx
		if not self.enabled:
			return
		for other in frappe.get_all(
			"Supplier Item Mapping",
			{"supplier": self.supplier, "company": self.company, "enabled": 1, "name": ["!=", self.name or ""]},
			["name", *SAME],
		):
			if all((other.get(f) or "") == (self.get(f) or "") for f in SAME):
				frappe.throw(
					_("{0} already has the mapping {1} for this company, warehouse, cost center and branch. Add the items there.").format(
						self.supplier, other.name
					)
				)

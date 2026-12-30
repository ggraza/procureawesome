import frappe
from frappe import _
from frappe.model.document import Document

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class SupplierSchedule(Document):
	def validate(self):
		picked = [d for d in DAYS if self.get(d)]
		if not picked:
			frappe.throw(_("Tick at least one day."))
		self.days = ", ".join(d[:3].title() for d in picked)
		if self.warehouse:
			company, is_group = frappe.get_cached_value("Warehouse", self.warehouse, ["company", "is_group"])
			if company != self.company or is_group:
				frappe.throw(_("{0} is not a warehouse of {1} that can hold stock.").format(self.warehouse, self.company))
		if not self.enabled:
			return
		for other in frappe.get_all(
			"Supplier Schedule",
			{"supplier": self.supplier, "company": self.company, "enabled": 1, "name": ["!=", self.name or ""]},
			["name", "warehouse"],
		):
			if (other.warehouse or "") == (self.warehouse or ""):
				frappe.throw(_("{0} already has the schedule {1} for this company and warehouse.").format(self.supplier, other.name))

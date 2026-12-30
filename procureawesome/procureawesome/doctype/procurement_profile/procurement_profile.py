import re

import frappe
from frappe import _
from frappe.model.document import Document


class ProcurementProfile(Document):
	def validate(self):
		self.validate_companies()
		self.validate_warehouses()
		self.validate_users()
		self.validate_accounts()
		self.validate_columns()
		self.validate_colors()

	def on_update(self):
		self.add_gst_per_piece_field()

	def add_gst_per_piece_field(self):
		"""Without the field the switch would be lost on every save, so do not wait for a migrate."""
		from procureawesome.setup.install import make_custom_fields, missing_gst_per_piece

		if not self.allow_gst_per_piece or not missing_gst_per_piece():
			return
		make_custom_fields()
		missing = missing_gst_per_piece()
		if missing:
			frappe.throw(
				_("The field GST per Piece could not be added to {0}. The reason is in the Error Log.").format(", ".join(missing))
			)

	def validate_companies(self):
		if not self.companies:
			self.append("companies", {"company": self.company})
		companies = [d.company for d in self.companies]
		if len(companies) != len(set(companies)):
			frappe.throw(_("A company is listed twice in Allowed Companies."))
		if self.company not in companies:
			frappe.throw(_("Default Company {0} must also be in Allowed Companies.").format(self.company))

	def validate_warehouses(self):
		companies = {d.company for d in self.companies}
		default_for = set()
		for d in self.warehouses:
			wh = frappe.db.get_value("Warehouse", d.warehouse, ["company", "is_group"], as_dict=True)
			d.company = wh.company
			if d.company not in companies:
				frappe.throw(
					_("Row {0}: warehouse {1} belongs to {2}, which is not an allowed company.").format(
						d.idx, d.warehouse, d.company
					)
				)
			if d.is_default:
				if wh.is_group:
					frappe.throw(_("Row {0}: a group warehouse cannot be the default.").format(d.idx))
				if d.company in default_for:
					frappe.throw(_("Only one default warehouse is allowed for {0}.").format(d.company))
				default_for.add(d.company)

	def validate_columns(self):
		from procureawesome.grid import validate_profile

		validate_profile(self)

	def validate_colors(self):
		for field in ("tp_up_name_color", "tp_up_row_color", "low_gp_name_color", "low_gp_row_color"):
			if self.get(field) and not re.fullmatch(r"#[0-9a-fA-F]{6}", self.get(field)):
				frappe.throw(_("{0} must be a colour like #FDE9C4.").format(_(self.meta.get_label(field))))

	def validate_users(self):
		users = [d.user for d in self.users]
		if len(users) != len(set(users)):
			frappe.throw(_("A user is listed twice."))
		for d in self.users:
			if not d.is_default:
				continue
			other = frappe.db.get_value(
				"Procurement Profile User",
				{"user": d.user, "is_default": 1, "parent": ["!=", self.name]},
				"parent",
			)
			if other:
				frappe.throw(_("{0} is already the default profile of {1}.").format(other, d.user))

	def validate_accounts(self):
		for d in self.companies:

			def of_company(field, d=d):
				return d.get(field) or (self.get(field) if d.company == self.company else None)

			accounts = []
			for switch, field in (
				("discount_in_taxes", "discount_account"),
				("gst_in_taxes", "gst_account_head"),
				("fed_in_taxes", "fed_account_head"),
			):
				account = of_company(field)
				if not account:
					if self.get(switch):
						frappe.throw(_("Set the {0} of {1}.").format(_(self.meta.get_label(field)), d.company))
					continue
				self.check_link("Account", account, d.company)
				if self.get(switch):
					accounts.append(account)
			if len(accounts) != len(set(accounts)):
				frappe.throw(_("Order Discount, GST and FED need different accounts in {0}.").format(d.company))
			if of_company("cost_center"):
				self.check_link("Cost Center", of_company("cost_center"), d.company)

	def check_link(self, doctype, name, company):
		found = frappe.db.get_value(doctype, name, ["company", "is_group", "disabled"], as_dict=True)
		if found.company != company:
			frappe.throw(_("{0} {1} does not belong to {2}.").format(_(doctype), name, company))
		if found.is_group or found.disabled:
			frappe.throw(_("{0} {1} is a group or disabled.").format(_(doctype), name))

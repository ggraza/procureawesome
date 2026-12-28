"""What the session user may do, according to the Procurement Profile."""

import frappe
from frappe import _
from frappe.utils import cint

from procureawesome import pricing


def user_profiles():
	filters = {"disabled": 0}
	if frappe.session.user != "Administrator":
		mine = frappe.get_all("Procurement Profile User", {"user": frappe.session.user}, pluck="parent")
		filters["name"] = ["in", mine or [""]]
	names = frappe.get_all("Procurement Profile", filters, pluck="name", order_by="name")
	default = frappe.db.get_value(
		"Procurement Profile User", {"user": frappe.session.user, "is_default": 1}, "parent"
	)
	return sorted(names, key=lambda n: n != default)


class Access:
	"""A profile the user is allowed to use, with its groups expanded."""

	def __init__(self, name):
		if name not in user_profiles():
			frappe.throw(_("You are not allowed to use Procurement Profile {0}.").format(name), frappe.PermissionError)
		self._load(name)

	@classmethod
	def of_document(cls, name):
		"""Settings of the profile a document was made with, for printing. Gives nobody any access."""
		if not name or not frappe.db.exists("Procurement Profile", name):
			return None
		self = cls.__new__(cls)
		self._load(name)
		return self

	def _load(self, name):
		self.doc = frappe.get_cached_doc("Procurement Profile", name)
		self.companies = [d.company for d in self.doc.companies] or [self.doc.company]
		self._warehouses = None
		self._decimals = None
		self.restricts_warehouse = bool(self.doc.warehouses)
		self.item_groups = self._expand("Item Group", [d.item_group for d in self.doc.item_groups])

	def __getattr__(self, key):
		# profile settings, e.g. access.bypass_purchase_receipt
		if key != "doc" and self.doc.meta.has_field(key):
			return self.doc.get(key)
		raise AttributeError(key)

	@property
	def warehouses(self):
		"""{company: [warehouse]} of non-group, enabled warehouses."""
		if self._warehouses is None:
			filters = {"company": ["in", self.companies], "is_group": 0, "disabled": 0}
			if self.restricts_warehouse:
				filters["name"] = ["in", self._expand("Warehouse", [d.warehouse for d in self.doc.warehouses]) or [""]]
			self._warehouses = {c: [] for c in self.companies}
			for wh in frappe.get_list("Warehouse", filters, ["name", "company"], order_by="name", limit=0):
				self._warehouses[wh.company].append(wh.name)
		return self._warehouses

	@property
	def all_warehouses(self):
		return [w for names in self.warehouses.values() for w in names]

	@property
	def decimals(self):
		"""{kind: decimals, or None when the profile leaves it to ERPNext}"""
		if self._decimals is None:
			site = pricing.site_decimals()
			self._decimals = frappe._dict()
			for kind in pricing.KINDS:
				wanted = self.doc.get(f"{kind}_decimals")
				self._decimals[kind] = None if wanted in (None, "") else min(cint(wanted), site[kind])
		return self._decimals

	def _of_company(self, field, company):
		"""A setting in Allowed Companies wins; the one on the profile is for the default company."""
		row = next((d for d in self.doc.companies if d.company == company), None)
		return (row and row.get(field)) or (self.doc.get(field) if company == self.doc.company else None)

	def discount_account(self, company):
		"""Account the order discount is posted to, or None for the ERPNext discount fields."""
		return self._of_company("discount_account", company) if self.doc.discount_in_taxes else None

	def discount_accounts(self, company):
		"""Accounts whose tax rows are an order discount, also after the setting was switched off."""
		return {a for a in (self._of_company("discount_account", company),) if a}

	def tax_account(self, kind, company):
		"""Account GST or FED is posted to, or None to leave it inside the item cost."""
		kind = kind.lower()
		return self._of_company(f"{kind}_account_head", company) if self.doc.get(f"{kind}_in_taxes") else None

	def cost_center(self, company):
		return self._of_company("cost_center", company) or frappe.get_cached_value("Company", company, "cost_center")

	def default_warehouse(self, company):
		for d in self.doc.warehouses:
			if d.is_default and d.company == company:
				return d.warehouse
		allowed = self.warehouses.get(company) or []
		site_default = frappe.db.get_single_value("Stock Settings", "default_warehouse")
		if site_default in allowed:
			return site_default
		return allowed[0] if len(allowed) == 1 else None

	@staticmethod
	def _expand(doctype, names):
		out = []
		for name in names:
			pos = frappe.db.get_value(doctype, name, ["lft", "rgt"])
			if pos:
				out += frappe.get_all(doctype, {"lft": [">=", pos[0]], "rgt": ["<=", pos[1]]}, pluck="name")
		return list(set(out))

	# ------------------------------------------------------------ checks
	def require(self, flag, message):
		if not self.doc.get(flag):
			frappe.throw(message, frappe.PermissionError, title=_("Not allowed by Procurement Profile"))

	def check_view(self, doc):
		"""The user may open documents of allowed companies that touch an allowed warehouse."""
		ok = doc.company in self.companies
		if ok and self.restricts_warehouse:
			ok = any(row.warehouse in self.all_warehouses for row in doc.items)
		if not ok:
			frappe.throw(
				_("{0} {1} is outside your Procurement Profile.").format(_(doc.doctype), doc.name),
				frappe.PermissionError,
			)

	def check_contents(self, doc):
		if doc.company not in self.companies:
			frappe.throw(_("Company {0} is not allowed in your Procurement Profile.").format(doc.company))
		allowed = set(self.warehouses[doc.company])
		groups = dict(
			frappe.get_all(
				"Item", {"name": ["in", [r.item_code for r in doc.items] or [""]]}, ["name", "item_group"], as_list=True
			)
		)
		for row in doc.items:
			if row.warehouse and row.warehouse not in allowed:
				frappe.throw(_("Row {0}: warehouse {1} is not allowed.").format(row.idx, row.warehouse))
			if self.item_groups and groups.get(row.item_code) not in self.item_groups:
				frappe.throw(
					_("Row {0}: item group {1} of {2} is not allowed.").format(
						row.idx, groups.get(row.item_code), row.item_code
					)
				)

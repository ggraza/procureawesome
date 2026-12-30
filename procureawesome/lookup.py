"""Finding a supplier by any words, in any order, in any of its details."""

import re

import frappe
from frappe.query_builder import CustomFunction
from pypika.terms import Case

from procureawesome.profile import Access

TEXT = ("Data", "Phone", "Read Only", "Text", "Small Text", "Barcode", "Autocomplete")
SHOWN = ("alias", "mobile_no", "tax_id", "supplier_group")
NUMBER = re.compile(r"[\d+()\-./]+")
Replace = CustomFunction("REPLACE", ["text", "old", "new"])


def _digits(word):
	"""0300-1234567, +92 300 1234567 and 923001234567 are one number: compared without signs and leading zeros."""
	digits = re.sub(r"\D", "", word)
	return digits.lstrip("0") if len(digits) >= 4 and NUMBER.fullmatch(word) else ""


def _plain(column):
	for sign in " -+()./":
		column = Replace(column, sign, "")
	return column


def _holds(columns, word):
	digits = _digits(word)
	either = None
	for column in columns:
		term = column.like(f"%{word}%")
		if digits:
			term |= _plain(column).like(f"%{digits}%")
		either = term if either is None else either | term
	return either


def _linked(kind, columns, word):
	"""Suppliers with a contact or address that holds the word."""
	link, table = frappe.qb.DocType("Dynamic Link"), frappe.qb.DocType(kind)
	query = (
		frappe.qb.from_(link).join(table).on(table.name == link.parent).select(link.link_name)
		.where((link.parenttype == kind) & (link.link_doctype == "Supplier"))
	)  # fmt: skip
	if kind == "Address":
		return query.where(_holds([table[c] for c in columns], word))
	number = frappe.qb.DocType("Contact Phone")
	query = query.left_join(number).on(number.parent == table.name)
	return query.where(_holds([*(table[c] for c in columns), number.phone], word))


@frappe.whitelist()
def suppliers(profile, txt=""):
	"""Every word must be somewhere: name, alias, phone, tax id, group, any text field, contacts or addresses."""
	Access(profile)
	meta = frappe.get_meta("Supplier")
	allowed = set(meta.get_permitted_fieldnames())
	fields = [
		f.fieldname for f in meta.fields
		if f.fieldname in allowed and not f.get("is_virtual") and (f.fieldtype in TEXT or f.fieldname == "supplier_group")
	]  # fmt: skip
	columns = list(dict.fromkeys(["name", "supplier_name", *fields]))
	table = frappe.qb.DocType("Supplier")
	query = frappe.qb.get_query("Supplier", fields=columns, filters={"disabled": 0}, ignore_permissions=False)

	words = (txt or "").split()[:8]
	contacts = [
		(kind, cols) for kind, cols in (("Contact", ("full_name", "email_id")), ("Address", ("phone", "city", "address_line1")))
		if frappe.has_permission(kind, "read")
	]  # fmt: skip
	for word in words:
		either = _holds([table[c] for c in columns], word)
		for kind, cols in contacts:
			either |= table.name.isin(_linked(kind, cols, word))
		query = query.where(either)
	if words:
		label = table.supplier_name
		in_name = label.like(f"%{words[0]}%")
		for word in words[1:]:
			in_name &= label.like(f"%{word}%")
		# names that start with the text, then names with all the words, then matches in the details
		query = query.orderby(Case().when(label.like(f"{' '.join(words)}%"), 0).when(in_name, 1).else_(2))
	rows = query.orderby(table.idx, order=frappe.qb.desc).orderby(table.supplier_name).limit(30).run(as_dict=True)

	numbers = _numbers([r.name for r in rows]) if contacts and contacts[0][0] == "Contact" else {}
	return [{"value": r.name, "label": r.supplier_name, "description": _details(r, columns, words, numbers.get(r.name, []))} for r in rows]


def _numbers(names):
	out = {}
	link, number = frappe.qb.DocType("Dynamic Link"), frappe.qb.DocType("Contact Phone")
	for name, phone in (
		frappe.qb.from_(link).join(number).on(number.parent == link.parent).select(link.link_name, number.phone)
		.where((link.parenttype == "Contact") & (link.link_doctype == "Supplier") & link.link_name.isin(names or [""]))
	).run():  # fmt: skip
		out.setdefault(name, []).append(phone)
	return out


def _details(row, columns, words, phones):
	"""What tells suppliers apart, and the detail that was searched for."""

	def hit(value):
		plain = re.sub(r"[ \-+()./]", "", value)
		return any(w.lower() in value.lower() or (_digits(w) and _digits(w) in plain) for w in words)

	out = [row.get(c) for c in SHOWN if row.get(c) and row.get(c) != row.supplier_name]
	if row.name != row.supplier_name:
		out.insert(0, row.name)
	out += [p for p in phones if hit(p)]
	if not row.get("mobile_no"):
		out += phones[:1]
	for c in columns:
		value = " ".join(str(row.get(c) or "").split())
		if c not in ("name", "supplier_name", *SHOWN) and value and hit(value):
			out.append(value[:60])
	return " · ".join(dict.fromkeys(out))

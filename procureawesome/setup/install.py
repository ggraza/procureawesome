"""Creates the custom fields in fixtures/custom_field/custom_field.json that the site does not have yet.

The file is in a sub-folder on purpose. Frappe imports every json directly in fixtures/ on each
migrate by deleting and re-creating the record. For a custom field that would also delete its
property setters (such as the decimals set from the Procurement Profile), replace fields the site
made itself, and stop the migrate when ERPNext has added a field of that name.
"""

import json

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint

HEADERS = ("Purchase Order", "Purchase Receipt", "Purchase Invoice")


def after_install():
	make_custom_fields()


def after_migrate():
	make_custom_fields()


def make_custom_fields():
	with open(frappe.get_app_path("procureawesome", "fixtures", "custom_field", "custom_field.json")) as f:
		fields = json.load(f)
	by_doctype = {}
	for df in fields:
		by_doctype.setdefault(df["dt"], []).append(df)
	for doctype, missing in by_doctype.items():
		_add_missing(doctype, missing)


def missing_gst_per_piece():
	"""Item tables without the field that keeps the GST per Piece switch."""
	return [f"{dt} Item" for dt in HEADERS if not frappe.get_meta(f"{dt} Item").has_field("gst_per_piece")]


def _end_of_items_tab(doctype):
	last, seen_items = None, False
	for df in frappe.get_meta(doctype).fields:
		if seen_items and df.fieldtype == "Tab Break":
			break
		if df.fieldname == "items":
			seen_items = True
		last = df.fieldname
	return last


def _add_missing(doctype, fields):
	meta = frappe.get_meta(doctype)
	missing = [
		{k: v for k, v in df.items() if k not in ("doctype", "name", "dt")} for df in fields if not meta.has_field(df["fieldname"])
	]
	if not missing or [df["fieldname"] for df in missing] == ["procure_section"]:
		return
	known = {df.fieldname for df in meta.fields}
	for df in missing:
		if df["insert_after"] not in known:
			# another ERPNext version: put it at the end of the items tab
			df["insert_after"] = _end_of_items_tab(doctype) if doctype in HEADERS else meta.fields[-1].fieldname
		known.add(df["fieldname"])

	try:
		create_custom_fields({doctype: missing})
	except Exception:
		# e.g. "Row size too large" on a heavily customised table: add what fits, report the rest
		frappe.clear_messages()
		for df in missing:
			try:
				create_custom_fields({doctype: [df]})
			except Exception:
				frappe.log_error(title=f"ProcureAwesome: could not add {doctype}.{df['fieldname']}")
				print(f"ProcureAwesome: could not add field {df['fieldname']} to {doctype}. See Error Log.")
	frappe.clear_cache(doctype=doctype)


def _too_low(profile):
	"""Fields ERPNext rounds to fewer decimals than the profile asks for."""
	from procureawesome import pricing

	for kind in pricing.KINDS:
		wanted = profile.get(f"{kind}_decimals")
		if wanted in (None, ""):
			continue
		for doctype in HEADERS:
			for name, fields in (
				(f"{doctype} Item", pricing.DECIMAL_FIELDS[kind]),
				(doctype, pricing.HEADER_DECIMAL_FIELDS.get(kind, ())),
			):
				for field in fields:
					if pricing.field_precision(name, field) < cint(wanted):
						yield kind, name, field, wanted


@frappe.whitelist()
def decimals_to_raise(profile):
	"""Labels of the settings that need more decimals in ERPNext."""
	doc = frappe.get_doc("Procurement Profile", profile)
	doc.check_permission("read")
	return sorted({_(doc.meta.get_label(f"{kind}_decimals")) for kind, *_rest in _too_low(doc)})


@frappe.whitelist(methods=["POST"])
def raise_decimals(profile):
	"""Lets ERPNext keep as many decimals as the profile asks for. Never lowers any."""
	frappe.only_for("System Manager")
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	changed = set()
	for _kind, doctype, field, wanted in list(_too_low(frappe.get_doc("Procurement Profile", profile))):
		make_property_setter(doctype, field, "precision", str(wanted), "Select")
		changed.add(doctype)
	for doctype in changed:
		frappe.clear_cache(doctype=doctype)
	return len(changed)

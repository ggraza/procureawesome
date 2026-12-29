__version__ = "1.11.1"


def check_app_permission():
	"""Show the app tile only to people who can use it."""
	import frappe

	if frappe.session.user == "Administrator":
		return True
	return bool(frappe.db.exists("Procurement Profile User", {"user": frappe.session.user}))

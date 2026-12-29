frappe.ui.form.on("Procurement Profile", {
	setup(frm) {
		const companies = () => (frm.doc.companies || []).map((d) => d.company).concat(frm.doc.company).filter(Boolean);
		frm.set_query("warehouse", "warehouses", () => ({ filters: { company: ["in", companies()] } }));
		const account = (company) => ({ filters: { company, is_group: 0, disabled: 0 } });
		for (const field of ["discount_account", "gst_account_head", "fed_account_head", "cost_center"]) {
			frm.set_query(field, () => account(frm.doc.company));
			frm.set_query(field, "companies", (doc, cdt, cdn) => account(locals[cdt][cdn].company));
		}
	},
	refresh(frm) {
		if (!frm.is_new()) frm.add_custom_button(__("Open ProcureAwesome"), () => frappe.set_route("procure-awesome"));
	},
	async after_save(frm) {
		// ERPNext rounds to its own field precision, so asking for more here needs more there
		const r = await frappe.call("procureawesome.setup.install.decimals_to_raise", { profile: frm.doc.name });
		const labels = r.message || [];
		if (!labels.length) return;
		const what = labels.join(", ").bold();
		if (!frappe.user.has_role("System Manager")) {
			frappe.msgprint(
				__("ERPNext keeps fewer decimals than you chose for {0}, so its own setting is used. A System Manager can raise it by saving this profile.", [what])
			);
			return;
		}
		frappe.confirm(
			__(
				"ERPNext keeps fewer decimals than you chose for {0}. Raise it on Purchase Order, Purchase Receipt and Purchase Invoice? This changes how these fields look on the standard forms and prints for everyone.",
				[what]
			),
			async () => {
				await frappe.call("procureawesome.setup.install.raise_decimals", { profile: frm.doc.name });
				frappe.show_alert({ message: __("Decimals raised in ERPNext"), indicator: "green" });
			}
		);
	},
});

// Help tab
frappe.ui.form.on("Procurement Profile", {
	onload_post_render(frm) {
		frappe
			.call("procureawesome.account.guide", { part: "profile" })
			.then((r) => frm.get_field("procurement_profile_help").$wrapper.html(r.message));
	},
});

frappe.ui.form.on("Supplier Schedule", {
	setup(frm) {
		frm.set_query("warehouse", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
	},
	company(frm) {
		frm.set_value("warehouse", null);
	},
});

frappe.ui.form.on("ProcureAwesome Settings", {
	refresh(frm) {
		frappe.call("procureawesome.account.guide", { part: "settings" }).then((r) => frm.get_field("procureawesome_settings_help").$wrapper.html(r.message));
	},
});

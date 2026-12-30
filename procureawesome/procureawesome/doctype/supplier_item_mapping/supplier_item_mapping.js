frappe.ui.form.on("Supplier Item Mapping", {
	setup(frm) {
		const own = () => ({ filters: { company: frm.doc.company, is_group: 0 } });
		frm.set_query("warehouse", own);
		frm.set_query("cost_center", own);
		frm.set_query("item_code", "items", () => ({ filters: { disabled: 0, has_variants: 0, is_purchase_item: 1 } }));
	},
	company(frm) {
		frm.set_value({ warehouse: null, cost_center: null });
	},
	async get_items(frm) {
		if (!frm.doc.supplier || !frm.doc.company) return frappe.msgprint(__("Choose the supplier and the company first."));
		const { supplier, company, warehouse } = frm.doc;
		const r = await frappe.call({ method: "procureawesome.schedule.past_items", args: { supplier, company, warehouse }, freeze: true });
		const have = new Set((frm.doc.items || []).map((d) => d.item_code));
		// the empty row of a new form
		frm.doc.items = (frm.doc.items || []).filter((d) => d.item_code);
		const fresh = r.message.filter((d) => !have.has(d.item_code));
		fresh.forEach((d) => frm.add_child("items", d));
		frm.refresh_field("items");
		if (fresh.length) frm.dirty();
		frappe.show_alert({ message: fresh.length ? __("{0} items added", [fresh.length]) : __("No other items were bought from this supplier."), indicator: fresh.length ? "green" : "orange" });
	},
});

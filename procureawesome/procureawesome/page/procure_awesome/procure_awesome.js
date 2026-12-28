frappe.pages["procure-awesome"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: "ProcureAwesome",
		single_column: true,
		hide_sidebar: true,
		hide_dock: true,
	});
	frappe.dom.freeze(__("Loading..."));
	frappe
		.require(["procureawesome.bundle.css", "procureawesome.bundle.js"])
		.then(() => {
			wrapper.procure = new frappe.ProcureAwesome(wrapper);
			wrapper.procure.show();
		})
		.catch((e) => {
			console.error(e);
			frappe.msgprint(__("Could not load ProcureAwesome. Run bench build --app procureawesome and reload."));
		})
		.finally(() => frappe.dom.unfreeze());
};

frappe.pages["procure-awesome"].on_page_show = function (wrapper) {
	wrapper.procure && wrapper.procure.show();
};

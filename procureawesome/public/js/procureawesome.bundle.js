import { createApp } from "vue";
import App from "./procure/App.vue";

const ACTIVE = "procure-awesome-open";

frappe.ProcureAwesome = class ProcureAwesome {
	constructor(wrapper) {
		const root = document.createElement("div");
		root.className = "pa-root";
		wrapper.appendChild(root);
		this.app = createApp(App);
		this.app.config.globalProperties.__ = window.__;
		this.vm = this.app.mount(root);
		// Frappe has no reliable "page left" event, so every route change decides
		frappe.router.on("change", () => this.show());
	}
	show() {
		const route = frappe.get_route();
		const here = route[0] === "procure-awesome";
		document.body.classList.toggle(ACTIVE, here);
		if (here) this.vm.on_route(route.slice(1));
	}
};

// The suppliers due today, shared by the strip above the documents and the dashboard.
import { computed, onBeforeUnmount, shallowRef, watch } from "vue";
import { call, changes } from "./utils.js";

export const due = shallowRef(null); // { date, day, rows }
export const count = computed(() => {
	const out = { all: 0, created: 0, draft: 0, pending: 0 };
	for (const r of due.value ? due.value.rows : []) {
		out.all++;
		out[r.status]++;
	}
	return out;
});
export const STATUS = {
	created: { icon: "check", label: "Order created" },
	draft: { icon: "check", label: "Order in draft" },
	pending: { icon: "close", label: "No order yet" },
};
// the location, only where the schedule is for one
export const place = (r) => (r.warehouse ? r.warehouse.replace(/ - [^-]+$/, "") : "");

// profile: a function giving the open Procurement Profile, or null
export function keep_due(profile) {
	let seq = 0;
	async function refresh() {
		const p = profile();
		const mine = ++seq;
		if (!p || !p.show_supplier_schedule) return (due.value = null);
		const r = await call("schedule.today", { profile: p.name });
		if (mine === seq) due.value = r;
	}
	watch([() => (profile() || {}).name, changes], refresh, { immediate: true });
	// orders made by others, and the next day
	const visible = () => !document.hidden && document.body.classList.contains("procure-awesome-open");
	const timer = setInterval(() => visible() && refresh(), 2 * 60 * 1000);
	const back = () => visible() && refresh();
	document.addEventListener("visibilitychange", back);
	onBeforeUnmount(() => {
		clearInterval(timer);
		document.removeEventListener("visibilitychange", back);
	});
}

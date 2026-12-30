import { ref, shallowReactive } from "vue";

// goes up when a document was saved, cancelled or deleted here; the schedule of today listens
export const changes = ref(0);

export function call(method, args, opts = {}) {
	return Promise.resolve(
		frappe.call({ method: `procureawesome.${method}`, args, type: opts.post ? "POST" : "GET", freeze: !!opts.freeze })
	).then((r) => {
		if (opts.post && method.startsWith("api.")) changes.value++;
		return r.message;
	});
}
export const num = (v) => Number(v) || 0;

// Decimals of the Procurement Profile; null = not set there. App.vue fills this in.
export const decimals = shallowReactive({ qty: null, rate: null, value: null, tax_amount: null, tax_percent: null, discount_percent: null });
// phone width: the style sheet uses the same limit
const narrow = window.matchMedia("(max-width: 700px)");
export const phone = ref(narrow.matches);
narrow.addEventListener("change", (e) => (phone.value = e.matches));
// column layouts: { tables: { items | doctype: { layout, own } }, may_change, can_set_profile }; App.vue fills this in
export const grid = shallowReactive({ tables: {} });
// buttons the user switched off under My Settings; App.vue fills this in
export const hidden = shallowReactive(new Set());
// [fewest, most] decimals shown while the profile leaves a kind open
const OPEN = { qty: [0, 6], rate: [2, 6], value: [2, 2], tax_amount: [2, 2], tax_percent: [2, 4], discount_percent: [2, 4] };

export function show(kind, v) {
	const d = decimals[kind];
	if (d === null || d === undefined) return fmt_short(v, ...OPEN[kind]);
	// never hide part of a quantity that is really there
	return kind === "qty" ? fmt_short(v, d, 6) : format_number(num(v), null, d);
}
// what the user typed, cut to the decimals of its kind
export function to_decimals(kind, v) {
	const d = decimals[kind];
	return d === null || d === undefined ? v : flt(v, d);
}
export const fmt = (v) => show("value", v);
// a percentage or price without trailing zeros, but at least `min` decimals
export function fmt_short(v, min = 2, max = 6) {
	const s = num(v).toFixed(max).replace(/0+$/, "");
	const decimals = Math.max(min, (s.split(".")[1] || "").length);
	return format_number(num(v), null, decimals);
}
export const date = (v) => (v ? frappe.datetime.str_to_user(String(v).slice(0, 10)) : "");
export const time = (v) => String(v || "").slice(11, 19);

export function alert(message, indicator = "green") {
	frappe.show_alert({ message, indicator }, 4);
}
export function confirm(message) {
	return new Promise((resolve) => frappe.confirm(message, () => resolve(true), () => resolve(false)));
}
export function remember(key, value) {
	try {
		const id = `procure:${frappe.session.user}:${key}`;
		if (value === undefined) return JSON.parse(localStorage.getItem(id));
		localStorage.setItem(id, JSON.stringify(value));
	} catch (e) {
		// private window: the choice lasts until reload
	}
	return null;
}
const DEFAULT_FORMAT = { "Purchase Order": "PO - Default", "Purchase Receipt": "GRN - Default", "Purchase Invoice": "PI - Default" };
export function print(doctype, name, profile) {
	// opens as a preview: the format can be switched there before printing
	const args = { doctype, name, no_letterhead: 0, format: profile.print_formats[doctype] || DEFAULT_FORMAT[doctype] };
	if (profile.letter_head) args.letterhead = profile.letter_head;
	window.open(`/printview?${new URLSearchParams(args)}`, "_blank");
}
export const open_desk = (doctype, name) =>
	window.open(name ? frappe.utils.get_form_link(doctype, name) : `/desk/${frappe.router.slug(doctype)}`, "_blank");

export const STATUS_COLOR = {
	Draft: "grey", Cancelled: "red", Closed: "grey", "On Hold": "orange", Completed: "green", Paid: "green",
	Overdue: "red", Unpaid: "orange", "Partly Paid": "orange", "To Bill": "orange", "Partly Billed": "orange",
	"To Receive": "blue", "To Receive and Bill": "blue", Return: "grey",
};

// "trad 7 P" finds "786 TRADER AP": every word somewhere in the value, in any order.
// First what starts with the text, then by how many words begin a word of the value.
export function by_words(list, text) {
	const words = text.toLowerCase().split(/\s+/).filter(Boolean);
	const score = (v) => (v.startsWith(words.join(" ")) ? 100 : 0) + words.filter((w) => v.split(/[^\p{L}\p{N}]+/u).some((p) => p.startsWith(w))).length;
	return list
		.map((o) => ({ o, v: o.value.toLowerCase() }))
		.filter(({ v }) => words.every((w) => v.includes(w)))
		.map((x) => ({ ...x, s: score(x.v) }))
		.sort((a, b) => b.s - a.s || a.v.localeCompare(b.v))
		.map((x) => x.o);
}

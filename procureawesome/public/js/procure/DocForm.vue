<template>
	<div v-if="!doc" class="pa-card pa-empty">{{ error || __("Loading...") }}</div>
	<div v-else class="pa-form" :class="{ busy }">
		<div class="pa-card pa-headbar pa-sticky">
			<h2>{{ __(doctype) }} <small>{{ is_new ? __("New") : editable ? __("Edit") : __("View") }}</small></h2>
			<button v-if="editable" class="pa-btn success" :title="__('Ctrl+S')" @click="save(0)">{{ is_new ? __("Save") : __("Update") }}</button>
			<button v-if="editable && profile.allow_submit && can.submit" class="pa-btn primary" @click="save(1)">{{ __("Submit") }}</button>
			<button v-if="next && !dirty" class="pa-btn primary" @click="make_next">
				<Icon :name="next === PR ? 'box' : 'bill'" />{{ next === PR ? __("Create Purchase Receipt") : doctype === PO ? __("Create Purchase Invoice (Update Stock)") : __("Create Purchase Invoice") }}
			</button>
			<button v-if="can.create" class="pa-btn" :title="__('New')" @click="$emit('create', doctype)"><Icon name="plus" /></button>
			<button v-if="!is_new" class="pa-btn warn" :title="__('Print')" @click="do_print"><Icon name="print" /></button>
			<button v-if="doc.docstatus === 1 && profile.allow_cancel && can.cancel" class="pa-btn danger" @click="cancel">{{ __("Cancel") }}</button>
			<button v-if="doc.docstatus === 2 && can.create" class="pa-btn" @click="amend">{{ __("Amend") }}</button>
			<span class="pa-grow" />
			<div v-if="!hidden.has('arrows')" class="pa-nav">
				<button :disabled="!nav.first || nav.first === name" :title="__('First')" @click="$emit('open', doctype, nav.first)"><Icon name="first" /></button>
				<button :disabled="!nav.prev" :title="__('Previous')" @click="$emit('open', doctype, nav.prev)"><Icon name="prev" /></button>
				<button :disabled="!nav.next" :title="__('Next')" @click="$emit('open', doctype, nav.next)"><Icon name="next" /></button>
				<button :disabled="!nav.last || nav.last === name" :title="__('Last')" @click="$emit('open', doctype, nav.last)"><Icon name="last" /></button>
				<button class="back" @click="$emit('open', doctype)">{{ __("Back") }}</button>
			</div>
		</div>

		<div class="pa-card">
			<div class="pa-docline">
				<h3>{{ is_new ? __("New {0}", [__(doctype)]) : doc.name }}</h3>
				<span v-if="!is_new" class="pa-chip" :class="STATUS_COLOR[doc.status] || 'grey'">{{ __(doc.status) }}</span>
				<span v-if="dirty" class="pa-chip orange">{{ __("Not saved") }}</span>
				<span v-if="doctype === PI" class="pa-chip" :class="doc.update_stock ? 'green' : 'grey'">{{ doc.update_stock ? __("Updates stock") : __("Does not update stock") }}</span>
				<a v-for="l in links" :key="l.name" href="#" class="pa-linkchip" @click.prevent="$emit('open', l.doctype, l.name)">{{ l.name }}</a>
				<span class="pa-grow" />
				<button v-if="!hidden.has('drafts')" class="pa-btn primary" @click="$emit('drafts')">{{ __("Draft List") }}</button>
			</div>

			<div class="pa-fields">
				<label><span>{{ __("Document Date") }}:</span><DateInput v-model="doc[date_field]" :disabled="!editable" @change="touch" /></label>
				<label><span>{{ __("Vendor Name") }}:<em>*</em></span><Lookup ref="vendor" doctype="Supplier" required :find="find_supplier" :placeholder="__('Name, phone, tax ID...')" :model-value="doc.supplier" :label="doc.supplier_name" :disabled="!editable || linked" @pick="set_supplier" /></label>
				<label v-if="doctype === PO"><span>{{ __("Delivery Date") }}:</span><DateInput v-model="doc.schedule_date" :min="doc[date_field]" :disabled="!editable" @change="touch" /></label>
				<label v-if="doctype === PR"><span>{{ __("Vendor DC No") }}:</span><input v-model="doc.supplier_delivery_note" class="pa-input" :disabled="!editable" @input="touch" /></label>
				<label v-if="doctype === PI"><span>{{ __("Vendor Bill No") }}:</span><input v-model="doc.bill_no" class="pa-input" :disabled="!editable" @input="touch" /></label>

				<label v-if="doctype === PI"><span>{{ __("Bill Date") }}:</span><DateInput v-model="doc.bill_date" :disabled="!editable" @change="touch" /></label>
				<label v-if="doctype !== PR"><span>{{ __("Payment Terms") }}:</span><Lookup doctype="Payment Terms Template" :model-value="doc.payment_terms_template" :disabled="!editable" @pick="(v) => set('payment_terms_template', v)" /></label>
				<label v-if="doctype === PI"><span>{{ __("Due Date") }}:</span><DateInput v-model="doc.due_date" :disabled="!editable || !!doc.payment_terms_template" @change="touch" /></label>
				<label><span>{{ __("Currency") }}:</span><Lookup doctype="Currency" required :model-value="doc.currency" :disabled="!editable || linked" @pick="set_currency" /></label>
				<label><span>{{ __("Exchange Rate") }}:<em>*</em></span><NumInput class="pa-input" :model-value="doc.conversion_rate" :short="0" :disabled="!editable || doc.currency === company.currency" @update:model-value="(v) => set('conversion_rate', v)" /></label>
				<label><span>{{ __("Branch") }}:</span><select class="pa-input" :value="doc.company" :disabled="!editable || linked || doc.items.length > 0 || !is_new" @change="set_company($event.target.value)"><option v-for="c in boot.companies" :key="c.name">{{ c.name }}</option></select></label>
				<label><span>{{ __("Stock Location") }}:<em>*</em></span><select class="pa-input" :value="doc.set_warehouse || ''" :disabled="!editable || from_receipt" @change="set_warehouse($event.target.value)"><option value="">{{ doc.items.length ? __("As per rows") : __("Select") }}</option><option v-for="w in company.warehouses" :key="w">{{ w }}</option></select></label>
				<label v-if="doctype === PO && doc.docstatus === 1 && can.submit" class="pa-toggle"><span>{{ __("Close PO") }}:</span><input type="checkbox" role="switch" :checked="doc.status === 'Closed'" @click.prevent="toggle_close" /></label>
				<label v-if="doctype === PI && !linked && profile.bypass_purchase_receipt" class="pa-toggle"><span>{{ __("Update Stock") }}:</span><input type="checkbox" role="switch" :checked="!!doc.update_stock" :disabled="!editable" @change="set('update_stock', $event.target.checked ? 1 : 0)" /></label>
				<label v-if="profile.allow_gst_per_piece" class="pa-toggle" :title="__('GST is calculated on one piece, rounded to 2 decimals, then multiplied by the pieces')"><span>{{ __("GST per Piece") }}:</span><input type="checkbox" role="switch" :checked="per_piece" :disabled="!editable || !profile.allow_price_change" @change="set_per_piece($event.target.checked)" /></label>
				<div class="pa-stock">
					<span>{{ __("Stock") }}</span><b :title="focus_row ? focus_row.item_name : ''">{{ show('qty', focus_stock) }}</b>
					<button :disabled="!focus_row || !focus_row.item_code" @click="history = focus_row">{{ __("TP Analysis") }}</button>
				</div>
			</div>

			<ItemGrid ref="grid" :profile="profile.name" :rows="doc.items" :entry="entry" :editable="editable" :allow_price="!!profile.allow_price_change" :allow_sale="!!profile.update_item_prices" :hide_profit="!!profile.hide_profit" :colors="profile.row_colors" :warehouses="company.warehouses" :stock="stock" :default_warehouse="doc.set_warehouse"
				@change="change" @add="add_entry" @remove="remove" @scan="scan" @help="picking = true" @focus-row="focus_row = $event" @move="move" @uoms="load_uoms" @bulk="bulk = true">
				<template #first><QuickAdd v-if="editable && (profile.show_scan_barcode || profile.show_item_group_loader)" ref="quick" :profile="profile" @scan="quick_scan" @group="load_group" /></template>
				<button v-if="editable && mine.length" class="pa-btn" :title="__('Products mapped to this vendor, with their usual quantity')" @click="picking = 'mine'">{{ __("Vendor Products ({0})", [mine.length]) }}</button>
				<button v-if="editable && is_new && doctype !== PO" class="pa-btn" @click="sourcing = true">{{ doctype === PR ? __("Get from Purchase Order") : __("Get from pending documents") }}</button>
			</ItemGrid>

			<div class="pa-summary">
				<div><span>{{ __("Total Item") }}</span><b>{{ doc.items.length }}</b></div>
				<div><span>{{ __("Qty/Wt") }}</span><b>{{ show('qty', sums.qty) }}</b></div>
				<div><span>{{ __("Amount") }}</span><b>{{ fmt(sums.amount_up) }}</b></div>
				<div><span>{{ __("Disc. Amount") }}</span><b>{{ fmt(sums.discount_amount_up) }}</b></div>
				<div><span>{{ __("After Disc. Amount") }}</span><b>{{ fmt(sums.after_discount_amount) }}</b></div>
				<div><span>{{ __("GST Amount") }}</span><b>{{ show('tax_amount', sums.gst_amount) }}</b></div>
				<div><span>{{ __("FED Amount") }}</span><b>{{ show('tax_amount', sums.advance_tax_amount) }}</b></div>
				<div><span>{{ __("Spec. Disc. Amount") }}</span><b>{{ fmt(sums.special_discount_amount) }}</b></div>
				<div><span>{{ __("Gross Net Amount") }}</span><b>{{ fmt(sums.amount) }}</b></div>
				<div class="in"><span>{{ __("Order Disc %") }}</span><NumInput :model-value="order_pct" kind="discount_percent" :disabled="!editable || !profile.allow_price_change" :aria-label="__('Order Disc %')" @update:model-value="set_order_disc('pct', $event)" /></div>
				<div class="in"><span>{{ __("Order Disc Amt") }}</span><NumInput :model-value="order_amt" kind="value" :disabled="!editable || !profile.allow_price_change" :aria-label="__('Order Disc Amt')" @update:model-value="set_order_disc('amt', $event)" /></div>
				<div v-if="!dirty && num(other_taxes)"><span>{{ __("Taxes") }}</span><b>{{ fmt(other_taxes) }}</b></div>
				<div class="total"><span>{{ __("Total Amount") }}</span><b>{{ fmt(grand_total) }}</b></div>
			</div>
			<p v-if="company.posting.length && editable" class="pa-note">{{ __("Posted to accounts") }}: {{ company.posting.map((p) => p.join(" → ")).join(", ") }}</p>
			<p v-if="profile.update_item_prices && doctype !== PO && editable" class="pa-note">{{ __("Submitting updates the Sale and M.R.P price lists from this document.") }}</p>
			<p v-if="dirty && has_taxes" class="pa-note">{{ __("Taxes from the tax template are added when you save.") }}</p>

			<label class="pa-remarks"><span>{{ __("Remarks") }}:</span><textarea v-model="doc.remarks" class="pa-input" rows="3" :disabled="!editable" @input="touch" /></label>
		</div>

		<ItemPicker v-if="picking" :profile="profile.name" :warehouse="doc.set_warehouse" :supplier="doc.supplier" :company="doc.company" :mine="mine" :fill="picking === 'mine' ? usual : []" @close="picking = false" @pick="pick_items" />
		<BulkTax v-if="bulk" :count="doc.items.length" @close="bulk = false" @apply="apply_bulk" />
		<History v-if="history" :profile="profile.name" :item="history.item_code" :title="history.item_name" @close="history = null" />
		<SourcePicker v-if="sourcing" :boot="boot" :target="doctype" :supplier="doc.supplier" @close="sourcing = false" @mapped="from_source" />
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import Lookup from "./Lookup.vue";
import DateInput from "./DateInput.vue";
import NumInput from "./NumInput.vue";
import ItemGrid from "./ItemGrid.vue";
import ItemPicker from "./ItemPicker.vue";
import QuickAdd from "./QuickAdd.vue";
import BulkTax from "./BulkTax.vue";
import History from "./History.vue";
import SourcePicker from "./SourcePicker.vue";
import { DATE_FIELD, PI, PO, PR } from "./config.js";
import { recalc, TYPED } from "./pricing.js";
import { alert, call, confirm, fmt, hidden, num, print, show, STATUS_COLOR } from "./utils.js";

const props = defineProps({ boot: Object, doctype: String, name: String, seed: Object, start: Object });
const emit = defineEmits(["open", "opened", "create", "mapped", "drafts"]);

const doc = ref(null);
const entry = ref({});
const stock = reactive({});
const next = ref(null);
const links = ref([]);
const nav = ref({});
const has_taxes = ref(false);
const other_taxes = ref(0); // without the order discount row
const dirty = ref(false);
const busy = ref(false);
const error = ref("");
const picking = ref(false);
const sourcing = ref(false);
const bulk = ref(false);
const per_piece = ref(false); // GST per piece: kept on each row, this is the switch for all
const history = ref(null);
const focus_row = ref(null);
const grid = ref(null);
const vendor = ref(null);
const quick = ref(null); // scan box and item group above the table

const profile = props.boot.profile;
const can = props.boot.permissions[props.doctype];
let prec = props.boot.precision[props.doctype]; // a document made from another keeps the decimals of that one
const date_field = DATE_FIELD[props.doctype];
let key = 0;

const is_new = computed(() => !doc.value.name || !!doc.value.__islocal);
const editable = computed(() => doc.value.docstatus === 0 && !doc.value.is_return && (is_new.value ? can.create : can.write));
const company = computed(() => props.boot.companies.find((c) => c.name === doc.value.company) || props.boot.companies[0]);
const linked = computed(() => doc.value.items.some((r) => r.purchase_order_item || r.po_detail || r.pr_detail));
const from_receipt = computed(() => doc.value.items.some((r) => r.pr_detail));
const focus_stock = computed(() => {
	const r = focus_row.value;
	return r ? num(stock[`${r.item_code}::${r.warehouse || doc.value.set_warehouse}`]) : 0;
});

// ------------------------------------------------------------- load
function blank() {
	const c = props.boot.companies.find((x) => x.name === profile.company) || props.boot.companies[0];
	const today = frappe.datetime.get_today();
	return {
		doctype: props.doctype, __islocal: 1, docstatus: 0, company: c.name, supplier: null, supplier_name: null, currency: c.currency, conversion_rate: 1,
		[date_field]: today, ...(props.doctype === PO ? { schedule_date: today } : {}), ...(props.doctype === PI ? { update_stock: profile.bypass_purchase_receipt ? 1 : 0 } : {}),
		set_warehouse: c.default_warehouse, items: [], discount_amount: 0, additional_discount_percentage: 0, remarks: "",
	};
}
function open_packed(p, is_dirty = false) {
	for (const r of p.doc.items) {
		r._key = r.name || `row${++key}`;
		r._modes = r._modes || {};
	}
	doc.value = p.doc;
	prec = p.precision || props.boot.precision[props.doctype];
	if (p.doc.docstatus === undefined || p.doc.docstatus === null) doc.value.docstatus = 0;
	Object.assign(stock, p.stock);
	next.value = p.next;
	links.value = p.links || [];
	has_taxes.value = p.has_taxes;
	other_taxes.value = p.other_taxes;
	dirty.value = is_dirty;
	focus_row.value = null;
	per_piece.value = p.doc.items.length > 0 && p.doc.items.every((r) => num(r.gst_per_piece));
	new_entry();
}
async function load() {
	error.value = "";
	if (props.name === "new") {
		if (props.seed) open_packed(JSON.parse(JSON.stringify(props.seed)), true);
		else {
			open_packed({ doc: blank(), stock: {}, next: null, links: [] });
			if (props.start) {
				doc.value.company = props.start.company;
				doc.value.currency = company.value.currency;
				doc.value.set_warehouse = props.start.warehouse || company.value.default_warehouse;
			}
			const supplier = props.start ? props.start.supplier : profile.supplier;
			if (supplier) await set_supplier(supplier, null, true);
		}
		load_nav();
		await nextTick();
		if (doc.value.supplier) grid.value && grid.value.focus_scan();
		else vendor.value && vendor.value.focus();
		return;
	}
	doc.value = null;
	try {
		const wanted = props.name;
		const p = await call("api.get_doc", { profile: profile.name, doctype: props.doctype, name: wanted });
		if (wanted !== props.name) return;
		open_packed(p);
		load_nav();
	} catch (e) {
		error.value = __("Could not open {0}.", [props.name]);
	}
}
async function load_nav() {
	nav.value = await call("api.neighbours", { profile: profile.name, doctype: props.doctype, name: props.name === "new" ? null : props.name });
}
watch(
	() => props.name,
	(name) => {
		if (doc.value && doc.value.name === name && !doc.value.__islocal) load_nav(); // just saved
		else load();
	}
);

// ------------------------------------------------------------- products of the vendor
const mine = shallowRef([]); // [{ item_code, qty }]
watch(
	() => doc.value && editable.value && doc.value.supplier && [doc.value.supplier, doc.value.company, doc.value.set_warehouse].join("|"),
	async (key) => {
		mine.value = [];
		if (!key) return;
		const { supplier, company, set_warehouse } = doc.value;
		const r = await call("schedule.vendor_items", { profile: profile.name, supplier, company, warehouse: set_warehouse });
		if (doc.value && [doc.value.supplier, doc.value.company, doc.value.set_warehouse].join("|") === key) mine.value = r;
	},
	{ immediate: true }
);
// usual quantities, without what is on the document already
const usual = computed(() => mine.value.filter((d) => num(d.qty) && !doc.value.items.some((r) => r.item_code === d.item_code)));

// ------------------------------------------------------------- header
const touch = () => (dirty.value = true);
function set(field, value) {
	doc.value[field] = value;
	touch();
}
const find_supplier = (txt) => call("lookup.suppliers", { profile: profile.name, txt });
async function set_supplier(value, label, quiet) {
	doc.value.supplier = value;
	doc.value.supplier_name = label;
	if (!quiet) touch();
	const d = await call("api.supplier_defaults", { profile: profile.name, supplier: value });
	if (doc.value.supplier !== value) return;
	doc.value.supplier_name = d.supplier_name;
	// the way this supplier was billed last time
	if (profile.allow_gst_per_piece && !doc.value.items.length) set_per_piece(!!d.gst_per_piece, true);
	if (d.payment_terms_template && props.doctype !== PR) doc.value.payment_terms_template = d.payment_terms_template;
	const currency = d.currency || company.value.currency;
	if (currency !== doc.value.currency) await set_currency(currency);
	if (!quiet) grid.value && grid.value.focus_scan();
}
async function set_currency(value) {
	set("currency", value);
	doc.value.conversion_rate = value === company.value.currency ? 1 : num(await call("api.exchange_rate", { from_currency: value, to_currency: company.value.currency, date: doc.value[date_field] }));
	if (!doc.value.conversion_rate) alert(__("Enter the exchange rate of {0}.", [value]), "orange");
}
function set_per_piece(on, quiet) {
	per_piece.value = on;
	for (const row of [entry.value, ...doc.value.items]) {
		if (!row.item_code) continue;
		row.gst_per_piece = on ? 1 : 0;
		recalc(row, prec);
	}
	if (!quiet) touch();
}
function set_company(value) {
	set("company", value);
	doc.value.set_warehouse = company.value.default_warehouse;
	if (!doc.value.supplier) doc.value.currency = company.value.currency;
}
function set_warehouse(value) {
	set("set_warehouse", value);
	if (value) doc.value.items.forEach((r) => (r.warehouse = value));
	refresh_stock();
}
async function refresh_stock() {
	const w = doc.value.set_warehouse;
	for (const r of doc.value.items) {
		if (`${r.item_code}::${w}` in stock) continue;
		const d = await fetch_item({ item_code: r.item_code, uom: r.uom });
		stock[`${r.item_code}::${w}`] = num(d.stock[`${r.item_code}::${w}`]);
	}
}

// ------------------------------------------------------------- rows
const PRICES = ["unit_price", "selling_rate", "maximum_retail_price", "discount_percentage_up", "tax_on", "gst_", "advance_tax", "discount_on", "special_discount", "last_purchase_rate", "supplier_last_buying_rate"];

function new_entry() {
	entry.value = { _key: "entry", _modes: {}, barcode: "", qty: 1 };
}
function fetch_item(args) {
	return call("items.get_item", {
		profile: profile.name, company: doc.value.company, supplier: doc.value.supplier, warehouse: doc.value.set_warehouse,
		date: doc.value[date_field], conversion_rate: doc.value.conversion_rate, ...args,
	});
}
function to_row(d, qty = 1) {
	const { stock: s, uoms, ...rest } = d;
	Object.assign(stock, s);
	const row = { ...rest, qty, gst_per_piece: profile.allow_gst_per_piece && per_piece.value ? 1 : 0, _uoms: uoms, _modes: {}, _key: `row${++key}`, warehouse: doc.value.set_warehouse };
	recalc(row, prec);
	return row;
}
async function scan(code) {
	if (!doc.value.supplier) {
		alert(__("Select the vendor first."), "orange");
		return vendor.value.focus();
	}
	try {
		entry.value = { ...to_row(await fetch_item({ search: code })), _key: "entry" };
		focus_row.value = entry.value;
		grid.value.focus_entry("qty");
	} catch (e) {
		entry.value.barcode = "";
		grid.value.focus_scan();
	}
}
const same_price = (a, b) => ["unit_price", "discount_percentage_up", "gst_", "advance_tax", "special_discount", "tax_on", "discount_on"].every((f) => a[f] === b[f]) && num(a.gst_per_piece) === num(b.gst_per_piece);
function push(row, quiet) {
	// the same product at the same price joins its row
	const same = doc.value.items.find((r) => r.item_code === row.item_code && r.uom === row.uom && r.warehouse === row.warehouse && !Object.values(r._modes).includes("amt") && !Object.values(row._modes).includes("amt") && same_price(r, row));
	if (same) {
		same.qty = num(same.qty) + num(row.qty);
		recalc(same, prec);
		if (num(row.qty) && !quiet) alert(__("{0}: quantity is now {1}", [frappe.utils.escape_html(row.item_name), same.qty]), "blue");
	} else doc.value.items.push(row);
	touch();
	return same || doc.value.items[doc.value.items.length - 1];
}
function add_entry() {
	const row = entry.value;
	if (!row.item_code) {
		if ((row.barcode || "").trim()) return scan(row.barcode.trim());
		return grid.value.focus_scan();
	}
	if (!num(row.qty)) {
		alert(__("Enter a quantity."), "orange");
		return grid.value.focus_entry("qty");
	}
	push({ ...row, _key: `row${++key}` });
	new_entry();
	grid.value.focus_scan();
}
async function pick_items(picked) {
	picking.value = false;
	const qty = new Map(picked);
	await run(() => fetch_items([...qty.keys()], (d) => push(to_row(d, qty.get(d.item_code)))));
	grid.value && grid.value.focus_scan();
}
// the rows of many items, some at a time; says which could not be added
async function fetch_items(codes, add) {
	const skipped = [];
	for (let i = 0; i < codes.length; i += 40) {
		const r = await call("items.get_items", {
			profile: profile.name, company: doc.value.company, supplier: doc.value.supplier, warehouse: doc.value.set_warehouse,
			date: doc.value[date_field], conversion_rate: doc.value.conversion_rate, item_codes: codes.slice(i, i + 40),
		}, { post: true });
		r.rows.forEach(add);
		skipped.push(...r.skipped);
	}
	if (skipped.length) frappe.msgprint({ title: __("Not added"), message: skipped.join("<br>"), indicator: "orange" });
}

// ------------------------------------------------------------- scan box and item group
let scans = Promise.resolve(); // a scanner is faster than the server: one after the other
function quick_scan(code) {
	if (!doc.value.supplier) {
		alert(__("Select the vendor first."), "orange");
		return vendor.value.focus();
	}
	scans = scans.then(async () => {
		try {
			focus_row.value = push(to_row(await fetch_item({ search: code })));
		} catch (e) {
			// Frappe has shown why
		}
	});
	quick.value.focus();
}
async function load_group(group) {
	if (!doc.value.supplier) {
		alert(__("Select the vendor first."), "orange");
		return vendor.value.focus();
	}
	const name = frappe.utils.escape_html(group);
	const found = await call("items.group_items", { profile: profile.name, item_group: group });
	const have = new Set(doc.value.items.map((r) => r.item_code));
	const codes = found.slice(0, 500).filter((c) => !have.has(c));
	if (!codes.length) return alert(found.length ? __("All items of {0} are in the table already.", [name]) : __("{0} has no items to buy.", [name]), "orange");
	if (found.length > 500) alert(__("{0} has more than 500 items. The first 500 are loaded.", [name]), "orange");
	if (codes.length > 100 && !(await confirm(__("Load {0} items of {1}?", [codes.length, name])))) return;
	const mapped = new Map(mine.value.map((d) => [d.item_code, num(d.qty)]));
	let empty = 0, all = 0;
	await run(() =>
		fetch_items(codes, (d) => {
			const row = to_row(d, mapped.get(d.item_code) || num(profile.item_group_qty));
			row._loaded = true;
			all++;
			if (!num(row.qty)) empty++;
			doc.value.items.push(row);
		})
	);
	if (!all) return;
	touch();
	alert(empty ? __("{0} items loaded. Enter the quantities; rows left empty are not saved.", [all]) : __("{0} items loaded", [all]));
}
const left_empty = (r) => r._loaded && !num(r.qty);
async function change(row, field, value) {
	if (row !== entry.value) touch();
	if (field === "uom") {
		const d = await fetch_item({ item_code: row.item_code, uom: value });
		row.uom = d.uom;
		row.conversion_factor = d.conversion_factor;
		row._uoms = d.uoms;
		row._modes = {};
		row.barcode = d.barcode;
		PRICES.forEach((f) => (row[f] = d[f]));
	} else {
		row[field] = value;
		if (TYPED[field]) row._modes[TYPED[field][0]] = TYPED[field][1];
		if (field === "warehouse") {
			if (doc.value.items.some((r) => r.warehouse !== doc.value.set_warehouse)) doc.value.set_warehouse = null;
			const d = await fetch_item({ item_code: row.item_code, uom: row.uom, warehouse: value });
			Object.assign(stock, d.stock);
		}
	}
	recalc(row, prec);
}
function apply_bulk(values) {
	bulk.value = false;
	for (const row of doc.value.items) {
		for (const [field, value] of Object.entries(values)) {
			row[field] = value;
			if (TYPED[field]) row._modes[TYPED[field][0]] = TYPED[field][1];
			// the same rate for sites that keep it in a field of their own; ignored where there is none
			if (field === "advance_tax" && "advance_tax_rate" in row) row.advance_tax_rate = value;
		}
		recalc(row, prec);
	}
	touch();
	alert(__("Applied to {0} items", [doc.value.items.length]));
}
async function load_uoms(row) {
	if (row._uoms) return;
	row._uoms = [row.uom];
	row._uoms = (await fetch_item({ item_code: row.item_code, uom: row.uom })).uoms;
}
function remove(row) {
	doc.value.items = doc.value.items.filter((r) => r !== row);
	touch();
}
function move(row, before) {
	const list = doc.value.items;
	const to = list.indexOf(before);
	list.splice(list.indexOf(row), 1);
	list.splice(to, 0, row);
	touch();
}

// ------------------------------------------------------------- totals
const sums = computed(() => {
	const out = {};
	for (const f of ["qty", "amount_up", "discount_amount_up", "after_discount_amount", "gst_amount", "advance_tax_amount", "special_discount_amount", "amount"])
		out[f] = flt(doc.value.items.reduce((t, r) => t + num(r[f]), 0), f === "amount" ? 2 : 6);
	return out;
});
const order_amt = computed(() => (dirty.value && num(doc.value.additional_discount_percentage) ? flt((sums.value.amount * doc.value.additional_discount_percentage) / 100, 2) : num(doc.value.discount_amount)));
const order_pct = computed(() => num(doc.value.additional_discount_percentage) || (sums.value.amount ? (order_amt.value / sums.value.amount) * 100 : 0));
const grand_total = computed(() => (dirty.value || is_new.value ? flt(sums.value.amount - order_amt.value, 2) : doc.value.rounded_total || doc.value.grand_total));
function set_order_disc(mode, value) {
	doc.value.additional_discount_percentage = mode === "pct" ? value : 0;
	doc.value.discount_amount = mode === "pct" ? flt((sums.value.amount * value) / 100, 2) : value;
	touch();
}

// ------------------------------------------------------------- actions
async function run(fn) {
	if (busy.value) return;
	busy.value = true;
	try {
		return await fn();
	} finally {
		busy.value = false;
	}
}
function payload() {
	const d = JSON.parse(JSON.stringify(doc.value));
	d.items = d.items.filter((r) => !left_empty(r)).map((r) => Object.fromEntries(Object.entries(r).filter(([k]) => !k.startsWith("_") || k === "_modes")));
	if (num(d.additional_discount_percentage)) d.discount_amount = order_amt.value;
	return d;
}
async function save(submit) {
	document.activeElement && document.activeElement.blur(); // commit the cell being typed in
	await nextTick();
	await scans;
	const empty = doc.value.items.filter(left_empty).length;
	if (empty && empty === doc.value.items.length) return alert(__("Enter a quantity."), "orange");
	if (entry.value.item_code) {
		alert(__("Add or clear the product in the top row first."), "orange");
		return grid.value.focus_entry("qty");
	}
	if (submit && !(await confirm(props.doctype === PO ? __("Submit this Purchase Order?") : __("Submit this {0}? Stock and accounts will be posted.", [__(props.doctype)])))) return;
	await run(async () => {
		const was_new = is_new.value;
		const p = await call("api.save_doc", { profile: profile.name, doc: payload(), submit: submit ? 1 : 0 }, { post: true, freeze: true });
		open_packed(p);
		if (empty) alert(__("{0} rows without a quantity were left out.", [empty]), "blue");
		alert(submit ? __("{0} submitted", [p.doc.name]) : __("{0} saved", [p.doc.name]));
		if (was_new) emit("opened", p.doc.name);
	});
}
const make_next = () =>
	run(async () => emit("mapped", await call("api.make_next", { profile: profile.name, target: next.value, sources: [{ doctype: props.doctype, name: doc.value.name }] }, { freeze: true })));
async function cancel() {
	if (!(await confirm(__("Cancel {0}? This cannot be undone.", [doc.value.name])))) return;
	await run(async () => open_packed(await call("api.cancel_doc", { profile: profile.name, doctype: props.doctype, name: doc.value.name }, { post: true, freeze: true })));
}
const amend = () => run(async () => emit("mapped", await call("api.amend_doc", { profile: profile.name, doctype: props.doctype, name: doc.value.name })));
async function toggle_close() {
	const close = doc.value.status !== "Closed";
	if (!(await confirm(close ? __("Close this order? Nothing more can be received on it.") : __("Re-open this order?")))) return;
	await run(async () => open_packed(await call("api.close_order", { profile: profile.name, name: doc.value.name, close: close ? 1 : 0 }, { post: true, freeze: true })));
}
async function from_source(packed) {
	sourcing.value = false;
	if (doc.value.items.length && !(await confirm(__("Replace the rows on this form?")))) return;
	open_packed(packed, true);
}
function do_print() {
	if (dirty.value) return alert(__("Save first, then print."), "orange");
	print(props.doctype, doc.value.name, profile);
}

// ------------------------------------------------------------- shortcuts
function on_key(e) {
	if (!document.body.classList.contains("procure-awesome-open") || !doc.value) return;
	if (e.key === "F4" && editable.value && !e.altKey) picking.value = true;
	else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
		if (editable.value && !picking.value && !sourcing.value) save(0);
	} else return;
	e.preventDefault();
	e.stopImmediatePropagation();
}
onMounted(() => window.addEventListener("keydown", on_key, true));
onBeforeUnmount(() => window.removeEventListener("keydown", on_key, true));
load();
defineExpose({ is_dirty: () => dirty.value || !!entry.value.item_code });
</script>

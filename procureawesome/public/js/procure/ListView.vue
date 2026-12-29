<template>
	<div @click="menu = null">
		<div class="pa-card pa-headbar">
			<h2>{{ __(doctype) }}</h2>
			<div class="pa-search"><Icon name="search" /><input v-model="search" :placeholder="__('Search...')" @keydown.enter="load(0)" @input="later" /></div>
			<div>
				<button v-if="can.create" class="pa-btn success" :title="__('New')" @click="$emit('create', doctype)"><Icon name="plus" /></button>
				<button class="pa-btn" :title="__('Refresh')" @click="load(start)"><Icon name="refresh" /></button>
				<button v-if="cols.may_arrange" class="pa-btn" :title="__('Arrange columns')" @click="choosing = true"><Icon name="layout" /></button>
				<button class="pa-btn" :title="__('Open the standard list')" @click="open_desk(doctype)"><Icon name="link" /></button>
			</div>
		</div>

		<button v-if="phone" class="pa-card pa-datehead" :aria-expanded="open_dates" @click="flip_dates"><Icon name="calendar" /><b>{{ range_text }}</b><Icon class="caret" :class="{ shut: !open_dates }" name="down" /></button>
		<div v-if="!phone || open_dates" class="pa-card pa-dates">
			<label v-for="r in RANGES" :key="r.id"><input v-model="range" type="radio" :value="r.id" @change="r.id === 'custom' ? use_custom(true) : load(0)" />{{ __(r.label) }}</label>
			<!-- a click or Tab into a date box switches to Custom -->
			<span class="pa-between" @pointerdown.capture="use_custom()" @focusin="use_custom()">
				<DateInput v-model="from" :aria-label="__('From')" @change="nextTick(() => dates_changed('from'))" /> <span>{{ __("TO") }}</span>
				<DateInput v-model="to" :aria-label="__('To')" @change="nextTick(() => dates_changed('to'))" />
			</span>
			<span class="pa-grow" />
			<button class="pa-btn warn" @click="load(0)">{{ __("Get Data") }}</button>
			<button class="pa-btn primary" @click="reset">{{ __("Reset") }}</button>
		</div>

		<div ref="box" class="pa-card pa-listbox" :class="{ busy }">
			<!-- the empty column takes the space that is left over, so the others keep their width -->
			<table class="pa-list" :class="{ phone }" :style="{ width: cols.total + act + 'px' }">
				<colgroup><col v-for="c in cols.columns" :key="c.f" :style="{ width: cols.width(c) + 'px' }" /><col /><col :style="{ width: act + 'px' }" /></colgroup>
				<thead>
					<tr>
						<th v-for="c in cols.columns" :key="c.f" :class="cols.head_class(c)" :style="cols.pin_style(c)" @dragover="cols.drag_over($event, c)" @drop.prevent="cols.drop(c)">
							<!-- not a button: Firefox does not drag those -->
							<span class="sort" :class="{ can: sortable(c.f) }" :role="sortable(c.f) ? 'button' : null" :tabindex="sortable(c.f) ? 0 : null" :draggable="cols.may_arrange" @dragstart="cols.drag($event, c)" @dragend="cols.drag_end()" @click="sortable(c.f) && sort(c.f)" @keydown.enter="sortable(c.f) && sort(c.f)">{{ __(c.label) }}<template v-if="sort_by === c.f">{{ sort_order === "asc" ? " ▲" : " ▼" }}</template></span>
							<select v-if="c.type === 'status'" v-model="filters[c.f]" :aria-label="__(c.label)" @change="load(0)"><option value="" /><option v-for="s in boot.statuses[doctype]" :key="s" :value="s">{{ __(s) }}</option></select>
							<select v-else-if="c.type === 'yesno'" v-model="filters[c.f]" :aria-label="__(c.label)" @change="load(0)"><option value="" /><option value="1">{{ __("Yes") }}</option><option value="0">{{ __("No") }}</option></select>
							<DateInput v-else-if="c.type === 'date' || c.type === 'datetime'" v-model="filters[c.f]" @change="nextTick(() => load(0))" />
							<input v-else v-model="filters[c.f]" type="text" :aria-label="__(c.label)" :title="c.type === 'money' ? __('e.g. 5000 or >5000') : ''" @change="load(0)" />
							<i class="grip" @mousedown.prevent="cols.resize($event, c)" @dblclick="cols.own_width(c)" />
						</th>
						<th class="rest" />
						<th class="act" :aria-label="__('Actions')">{{ phone ? "" : __("Actions") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="r in rows" :key="r.name" @dblclick="$emit('open', doctype, r.name)">
						<td v-for="c in cols.columns" :key="c.f" :class="[{ r: c.type === 'money' }, cols.pin_class(c)]" :style="cols.pin_style(c)">
							<a v-if="c.f === 'name'" href="#" @click.prevent="$emit('open', doctype, r.name)">{{ r.name }}</a>
							<span v-else-if="c.type === 'status'" class="pa-chip" :class="STATUS_COLOR[r.status] || 'grey'">{{ __(r.status) }}</span>
							<template v-else-if="c.type === 'money'">{{ fmt(r[c.f] || r.grand_total) }}</template>
							<template v-else-if="c.type === 'date'">{{ date(r[c.f]) }}</template>
							<template v-else-if="c.type === 'datetime'">{{ date(r[c.f]) }}<br /><small>{{ time(r[c.f]) }}</small></template>
							<template v-else-if="c.type === 'yesno'">{{ r[c.f] ? __("Yes") : __("No") }}</template>
							<template v-else-if="c.f === 'owner'">{{ r.owner_name }}</template>
							<template v-else>{{ r[c.f] }}</template>
						</td>
						<td class="rest" />
						<td class="act">
							<button v-if="!phone" class="pa-iconbtn" :title="r.docstatus === 0 && can.write ? __('Edit') : __('View')" @click="$emit('open', doctype, r.name)"><Icon :name="r.docstatus === 0 && can.write ? 'edit' : 'eye'" /></button>
							<button v-if="!phone && deletable(r)" class="pa-iconbtn" :title="__('Delete')" @click="remove(r)"><Icon name="trash" /></button>
							<button class="pa-iconbtn" :title="__('More')" @click.stop="open_menu($event, r)"><Icon :name="phone ? 'dots' : 'menu'" /></button>
						</td>
					</tr>
					<tr v-if="loaded && !rows.length"><td :colspan="cols.columns.length + 2" class="none">{{ __("No {0} found.", [__(doctype)]) }}</td></tr>
				</tbody>
			</table>
		</div>

		<div class="pa-pager">
			<button :disabled="!start" :title="__('First')" @click="load(0)"><Icon name="first" /></button>
			<button :disabled="!start" :title="__('Previous')" @click="load(start - size)"><Icon name="prev" /></button>
			<button v-for="p in pages" :key="p" :class="{ on: p === page }" @click="load((p - 1) * size)">{{ p }}</button>
			<button :disabled="page >= page_count" :title="__('Next')" @click="load(start + size)"><Icon name="next" /></button>
			<button :disabled="page >= page_count" :title="__('Last')" @click="load((page_count - 1) * size)"><Icon name="last" /></button>
			<span class="pa-grow" />
			<select v-model.number="size" class="pa-input" :aria-label="__('Rows per page')" @change="remember('page_size', size), load(0)"><option v-for="s in [20, 50, 100, 500]" :key="s">{{ s }}</option></select>
			<span>{{ __("Showing {0} - {1} of {2}", [count ? start + 1 : 0, Math.min(start + size, count), count]) }}</span>
		</div>
		<div class="pa-totalbar">{{ __("Net Total") }}: {{ fmt(total) }}<span>{{ __("Rounded Total") }}: {{ fmt(rounded) }}</span></div>

		<ColumnsDialog v-if="choosing" :cols="cols" @close="choosing = false" />
		<div v-if="menu" class="pa-menu" :style="menu.style">
			<button @click="$emit('open', doctype, menu.row.name)">{{ phone && menu.row.docstatus === 0 && can.write ? __("Edit") : __("Open") }}</button>
			<button v-if="next_of(menu.row)" @click="make(menu.row)">{{ next_of(menu.row) === PR ? __("Create Purchase Receipt") : __("Create Purchase Invoice") }}</button>
			<button @click="print(doctype, menu.row.name, boot.profile)">{{ __("Print") }}</button>
			<button @click="open_desk(doctype, menu.row.name)">{{ __("Open standard form") }}</button>
			<button v-if="phone && deletable(menu.row)" class="bad" @click="remove(menu.row)">{{ __("Delete") }}</button>
		</div>
	</div>
</template>
<script setup>
import { computed, nextTick, reactive, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import ColumnsDialog from "./ColumnsDialog.vue";
import DateInput from "./DateInput.vue";
import { use_columns } from "./columns.js";
import { DATE_FIELD, LIST_COLUMNS, PI, PO, PR } from "./config.js";
import { alert, call, confirm, date, fmt, open_desk, phone, print, remember, STATUS_COLOR, time } from "./utils.js";

const props = defineProps({ boot: Object, doctype: String, preset: Object });
const emit = defineEmits(["open", "create", "mapped"]);
const RANGES = [
	{ id: "all", label: "All" }, { id: "today", label: "Today" }, { id: "yesterday", label: "Yesterday" },
	{ id: "7", label: "Last 7 Days" }, { id: "30", label: "Last 30 Days" }, { id: "custom", label: "Custom" },
];
const can = computed(() => props.boot.permissions[props.doctype]);

const search = ref("");
const range = ref("all");
const from = ref("");
const to = ref("");
const filters = reactive({ ...(props.preset || {}) });
const box = ref(null);
const choosing = ref(false);
const act = computed(() => (phone.value ? 46 : 130));
const cols = use_columns({
	table: props.doctype, profile: props.boot.profile.name, defs: LIST_COLUMNS[props.doctype], box, always: ["name"],
	forced: (c) => !!filters[c.f], // a hidden column that filters the list has to be seen
	on_hide(c) {
		if (!filters[c.f]) return;
		delete filters[c.f];
		load(0);
	},
});
const sort_by = ref("creation");
const sort_order = ref("desc");
const start = ref(0);
const size = ref(remember("page_size") || 50);
const rows = shallowRef([]);
const count = ref(0);
const total = ref(0);
const rounded = ref(0);
const busy = ref(false);
const loaded = ref(false);
const menu = ref(null);
let timer, seq = 0;

const page = computed(() => Math.floor(start.value / size.value) + 1);
const page_count = computed(() => Math.max(1, Math.ceil(count.value / size.value)));
const pages = computed(() => {
	const first = Math.max(1, Math.min(page.value - 2, page_count.value - 4));
	return Array.from({ length: Math.min(5, page_count.value) }, (_, i) => first + i);
});

function dates() {
	const today = frappe.datetime.get_today();
	const back = (n) => frappe.datetime.add_days(today, -n);
	return {
		all: [], today: [today, today], yesterday: [back(1), back(1)], 7: [back(6), today], 30: [back(29), today],
		custom: [from.value, to.value],
	}[range.value];
}
// ------------------------------------------------------------- custom dates
function use_custom(reload) {
	if (range.value === "custom" && !reload) return;
	range.value = "custom";
	// the dates used last, else today
	const today = frappe.datetime.get_today();
	const last = remember("dates") || {};
	from.value = from.value || last.from || today;
	to.value = to.value || last.to || today;
	load(0);
}
function dates_changed(which) {
	if (from.value && to.value && from.value > to.value) which === "from" ? (to.value = from.value) : (from.value = to.value);
	if (from.value || to.value) remember("dates", { from: from.value, to: to.value });
	load(0);
}
const open_dates = ref(!!remember("open_dates"));
function flip_dates() {
	open_dates.value = !open_dates.value;
	remember("open_dates", open_dates.value);
}
const range_text = computed(() => {
	if (range.value !== "custom") return __("Dates") + ": " + __(RANGES.find((r) => r.id === range.value).label);
	return [date(from.value) || "...", date(to.value) || "..."].join(" - ");
});
const deletable = (r) => r.docstatus === 0 && can.value.delete && props.boot.profile.allow_delete;

async function load(at) {
	const mine = ++seq;
	busy.value = true;
	try {
		const [from_date, to_date] = dates();
		const r = await call("api.list_docs", {
			profile: props.boot.profile.name, doctype: props.doctype, start: Math.max(0, at), page_length: size.value,
			sort_by: sort_by.value, sort_order: sort_order.value,
			filters: { search: search.value, from_date, to_date, columns: Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) },
		});
		if (mine !== seq) return;
		start.value = Math.max(0, at);
		rows.value = r.rows;
		count.value = r.count;
		total.value = r.total;
		rounded.value = r.rounded;
		loaded.value = true;
	} finally {
		if (mine === seq) busy.value = false;
	}
}
load(0);
const later = () => (clearTimeout(timer), (timer = setTimeout(() => load(0), 350)));
function reset() {
	search.value = from.value = to.value = "";
	range.value = "all";
	Object.keys(filters).forEach((k) => delete filters[k]);
	load(0);
}
const sortable = (f) => ["name", "supplier_name", "grand_total", "rounded_total", "status", "company", "owner", "creation", "schedule_date", DATE_FIELD[props.doctype]].includes(f);
function sort(f) {
	sort_order.value = sort_by.value === f && sort_order.value === "desc" ? "asc" : "desc";
	sort_by.value = f;
	load(0);
}
function next_of(r) {
	if (r.docstatus !== 1 || r.is_return) return null;
	let target = null;
	if (props.doctype === PO && ["To Receive and Bill", "To Receive"].includes(r.status)) target = props.boot.profile.bypass_purchase_receipt ? PI : PR;
	if (props.doctype === PR && ["To Bill", "Partly Billed"].includes(r.status)) target = PI;
	return target && props.boot.permissions[target].create ? target : null;
}
async function make(r) {
	emit("mapped", await call("api.make_next", { profile: props.boot.profile.name, target: next_of(r), sources: [{ doctype: props.doctype, name: r.name }] }, { freeze: true }));
}
async function remove(r) {
	if (!(await confirm(__("Delete draft {0}? This cannot be undone.", [r.name])))) return;
	await call("api.delete_doc", { profile: props.boot.profile.name, doctype: props.doctype, name: r.name }, { post: true });
	alert(__("{0} deleted", [r.name]));
	load(rows.value.length === 1 ? start.value - size.value : start.value);
}
function open_menu(e, row) {
	const box = e.currentTarget.getBoundingClientRect();
	const up = box.bottom + 190 > window.innerHeight;
	menu.value = { row, style: { right: `${window.innerWidth - box.right}px`, ...(up ? { bottom: `${window.innerHeight - box.top + 4}px` } : { top: `${box.bottom + 4}px` }) } };
}
</script>

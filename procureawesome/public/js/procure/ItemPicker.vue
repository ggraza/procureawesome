<template>
	<Modal :title="__('Product help')" :width="1120" @close="$emit('close')">
		<div class="pa-picktools">
			<input ref="search" v-model="txt" class="pa-input" data-autofocus :placeholder="__('Name, code or barcode, any order of words')" @input="later" @focus="last = $event.target" @keydown="on_key" />
			<GroupLookup class="group" :profile="profile" :model-value="group" :placeholder="__('All item groups')" @pick="(name) => ((group = name || ''), load())" />
			<button class="pa-btn" :disabled="!filtered" @click="clear">{{ __("Clear") }}</button>
		</div>
		<label v-if="mine.length" class="pa-only"><input v-model="only" type="checkbox" @change="load()" />{{ __("Only products of this vendor ({0})", [mine.length]) }}</label>
		<table class="pa-plain">
			<thead><tr><th class="tick" />
				<th v-for="c in COLUMNS" :key="c.f" :class="[c.f, { r: c.right }]" :aria-sort="sort.by === c.f ? (sort.order === 'asc' ? 'ascending' : 'descending') : 'none'">
					<template v-if="c.f === 'qty'">{{ __(c.label) }}</template>
					<template v-else>
						<button class="sort" :title="__('Sort')" @click="sort_on(c.f)">{{ __(c.label) }}{{ sort.by === c.f ? (sort.order === "asc" ? " ▲" : " ▼") : "" }}</button>
						<input v-model="columns[c.f]" class="pa-input" :aria-label="__('Search') + ' ' + __(c.label)" :title="c.f === 'actual_qty' ? __('e.g. 5, >5 or <=0') : ''" :placeholder="c.f === 'actual_qty' ? '>0' : ''" @input="later" @focus="last = $event.target" @keydown="on_key" />
					</template>
				</th>
			</tr></thead>
			<tbody ref="body">
				<tr v-for="(r, i) in rows" :key="r.name" :class="{ on: i === at }" @click="toggle(r)" @dblclick="add(r)">
					<td><input type="checkbox" tabindex="-1" :checked="picked.has(r.name)" :aria-label="r.name" @click.stop="toggle(r)" /></td>
					<td>{{ r.name }}</td><td><b>{{ r.item_name }}</b></td><td>{{ r.barcode }}</td><td>{{ r.item_group }}</td><td class="r nw">{{ show('qty', r.actual_qty) }} {{ r.stock_uom }}</td>
					<td class="r qty" @click.stop @dblclick.stop><NumInput class="pa-input" kind="qty" blank :model-value="picked.get(r.name) || 0" :aria-label="__('Qty') + ' ' + r.item_name" @update:model-value="set_qty(r, $event)" @focus="at = i" @keydown="on_qty_key" /></td><td>{{ r.uom }}</td>
				</tr>
				<tr v-if="rows && !rows.length"><td colspan="8" class="none">{{ __("No product found.") }}</td></tr>
			</tbody>
		</table>
		<button v-if="more" class="pa-btn" @click="load(rows.length)">{{ __("Show more") }}</button>
		<template #footer>
			<span class="pa-note pa-grow">{{ picked.size ? __("{0} products selected, total qty {1}", [picked.size, show("qty", total)]) : __("Enter selects the product and goes to its Qty. Enter again goes back to search. Ctrl+Enter adds all.") }}</span>
			<button class="pa-btn primary" :disabled="!picked.size" @click="add()">{{ __("Add {0} selected", [picked.size]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { computed, nextTick, reactive, ref, shallowRef } from "vue";
import GroupLookup from "./GroupLookup.vue";
import Modal from "./Modal.vue";
import NumInput from "./NumInput.vue";
import { call, num, remember, show } from "./utils.js";
const props = defineProps({ profile: String, warehouse: String, supplier: String, company: String, mine: { type: Array, default: () => [] }, fill: { type: Array, default: () => [] } });
const emit = defineEmits(["close", "pick"]);
const txt = ref("");
const rows = shallowRef(null);
const at = ref(0);
const more = ref(false);
const picked = reactive(new Map(props.fill.map((d) => [d.item_code, num(d.qty)]))); // item: qty; stays while searching for the next product
const total = computed(() => flt([...picked.values()].reduce((a, b) => a + b, 0), 6));
const search = ref(null);
let last = null; // the search box used last: Enter in Qty goes back there
const COLUMNS = [
	{ f: "name", label: "Item Code" }, { f: "item_name", label: "Product" }, { f: "barcode", label: "Barcode" }, { f: "item_group", label: "Group" },
	{ f: "actual_qty", label: "Stock", right: true }, { f: "qty", label: "Qty", right: true }, { f: "uom", label: "UOM" },
];
const columns = reactive({});
const group = ref("");
const only = ref(props.mine.length > 0); // products mapped to the vendor
const sort = reactive(remember("pick_sort") || { by: "name", order: "asc" });
const filtered = computed(() => !!(txt.value || group.value || Object.values(columns).some(Boolean)));
function sort_on(f) {
	sort.order = sort.by === f && sort.order === "asc" ? "desc" : "asc";
	sort.by = f;
	remember("pick_sort", { ...sort });
	load();
}
function clear() {
	txt.value = group.value = "";
	Object.keys(columns).forEach((f) => delete columns[f]);
	search.value.focus();
	load();
}
const body = ref(null);
let timer, seq = 0;
async function load(start = 0) {
	const mine = ++seq;
	const r = await call("items.search_items", { profile: props.profile, txt: txt.value, warehouse: props.warehouse, start,
		...(only.value ? { supplier: props.supplier, company: props.company } : {}), item_group: group.value, columns: { ...columns }, sort_by: sort.by, sort_order: sort.order,
	});
	if (mine !== seq) return;
	rows.value = start ? rows.value.concat(r) : r;
	more.value = r.length === 50;
	if (!start) at.value = 0;
}
load();
const later = () => (clearTimeout(timer), (timer = setTimeout(() => load(), 200)));
const set_qty = (r, qty) => (num(qty) > 0 ? picked.set(r.name, num(qty)) : picked.delete(r.name));
function toggle(r) {
	if (picked.has(r.name)) return picked.delete(r.name);
	picked.set(r.name, 1);
	at.value = rows.value.indexOf(r);
	focus_qty();
}
async function focus_qty() {
	await nextTick();
	const line = body.value && body.value.children[at.value];
	line && line.querySelector(".qty input").focus();
}
function add(r) {
	if (r && !picked.has(r.name)) picked.set(r.name, 1);
	if (picked.size) emit("pick", [...picked]);
}
function on_qty_key(e) {
	const n = rows.value.length;
	if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) add();
	else if (e.key === "Enter" || e.key === "Escape") {
		(last || search.value).focus();
		(last || search.value).select();
	} else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
		at.value = Math.max(0, Math.min(n - 1, at.value + (e.key === "ArrowDown" ? 1 : -1)));
		focus_qty();
	} else return;
	e.preventDefault();
	e.stopPropagation(); // Escape leaves the box, not the popup
}
async function on_key(e) {
	const n = (rows.value || []).length;
	if (!n) return;
	if (e.key === "ArrowDown") at.value = Math.min(n - 1, at.value + 1);
	else if (e.key === "ArrowUp") at.value = Math.max(0, at.value - 1);
	else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) add(picked.size ? null : rows.value[at.value]);
	else if (e.key === "Enter") {
		const r = rows.value[at.value];
		if (!picked.has(r.name)) picked.set(r.name, 1);
		focus_qty();
	}
	else return;
	e.preventDefault();
	await nextTick();
	body.value && body.value.children[at.value] && body.value.children[at.value].scrollIntoView({ block: "nearest" });
}
</script>

<template>
	<div class="pa-gridbar">
		<button v-if="editable" class="pa-btn primary" @click="$emit('help')">{{ __("Product help") }} <kbd>F4</kbd></button>
		<slot />
		<span class="pa-grow" />
		<button v-if="editable && allow_price && !off.has('bulk')" class="pa-btn" :disabled="!rows.length" :title="__('Set tax and special discount on all items')" @click="$emit('bulk')">{{ __("Apply Tax / Discount") }}</button>
		<span class="pa-note">{{ __("{0} fields hidden", [hidden_count]) }}</span>
		<button class="pa-iconbtn" :title="__('Choose columns')" @click="choosing = true"><Icon name="dots" /></button>
		<button class="pa-iconbtn round" :title="__('Save column layout')" @click="save_layout"><Icon name="save" /></button>
	</div>

	<div ref="box" class="pa-gridbox" @keydown="on_key" @focusin="on_focus">
		<table class="pa-grid" :style="{ width: total_width + 'px' }">
			<colgroup><col style="width: 56px" /><col v-for="c in columns" :key="c.f" :style="{ width: width(c) + 'px' }" /><col style="width: 46px" /></colgroup>
			<thead>
				<tr>
					<th class="sr">{{ __("Sr.") }}</th>
					<th v-for="c in columns" :key="c.f" :title="c.help ? __(c.help) : ''">{{ __(c.label) }}<i class="grip" @mousedown.prevent="resize($event, c)" @dblclick="widths[c.f] = c.w" /></th>
					<th class="act">{{ __("Action") }}</th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="(row, i) in lines" :key="row._key || row.name" :class="{ entry: row === entry, over: over === i, bad: row._bad }" :data-line="i" @click="$emit('focus-row', row)"
					@dragover.prevent="dragging !== null && row !== entry && (over = i)" @drop.prevent="drop(row)">
					<td class="sr">
						<template v-if="row !== entry">
							<span v-if="editable" class="handle" draggable="true" :title="__('Drag to move')" @dragstart="drag_start($event, row)" @dragend="dragging = over = null"><Icon name="grip" /></span>{{ rows.indexOf(row) + 1 }}
						</template>
					</td>
					<td v-for="c in columns" :key="c.f" :class="cell_class(c, row)">
						<input v-if="c.type === 'barcode' && row === entry" ref="scan" v-model="row.barcode" data-edit="barcode" :placeholder="__('Scan or type')" @keydown.enter.prevent.stop="on_scan" />
						<button v-else-if="c.type === 'name' && row === entry" class="link" @click="$emit('help')">{{ row.item_name || __("Search product...") }}</button>
						<template v-else-if="can_edit(c, row)">
							<NumInput v-if="c.type === 'num'" :model-value="row[c.f]" :kind="c.k" :data-edit="c.f" :aria-label="__(c.label)" @update:model-value="$emit('change', row, c.f, $event)" />
							<select v-else-if="c.type === 'select'" :value="row[c.f]" :data-edit="c.f" :aria-label="__(c.label)" @change="$emit('change', row, c.f, $event.target.value)"><option v-for="(l, v) in c.options" :key="v" :value="v">{{ l }}</option></select>
							<select v-else-if="c.type === 'uom'" :value="row.uom" :aria-label="__(c.label)" @mousedown="$emit('uoms', row)" @focus="$emit('uoms', row)" @change="$emit('change', row, 'uom', $event.target.value)"><option v-for="u in row._uoms || [row.uom]" :key="u">{{ u }}</option></select>
							<select v-else-if="c.type === 'warehouse'" :value="row.warehouse" :aria-label="__(c.label)" @change="$emit('change', row, 'warehouse', $event.target.value)"><option v-for="w in warehouses" :key="w">{{ w }}</option></select>
						</template>
						<span v-else :title="c.type === 'num' ? '' : text(c, row)">{{ text(c, row) }}</span>
					</td>
					<td class="act">
						<button v-if="row === entry" class="add" :title="__('Add row (Ctrl+Enter)')" @click="$emit('add')"><Icon name="plus" /></button>
						<button v-else-if="editable" class="del" :title="__('Remove row')" @click="$emit('remove', row)"><Icon name="trash" /></button>
					</td>
				</tr>
				<tr v-if="!rows.length && !editable"><td :colspan="columns.length + 2" class="none">{{ __("No items") }}</td></tr>
			</tbody>
			<tfoot>
				<tr><td class="sr" /><td v-for="c in columns" :key="c.f" class="r">{{ c.sum && c.f !== "_stock" ? fmt_sum(c) : "" }}</td><td class="act" /></tr>
			</tfoot>
		</table>
	</div>

	<Modal v-if="choosing" :title="__('Columns')" :width="560" @close="choosing = false">
		<div class="pa-columns"><label v-for="c in available" :key="c.f"><input type="checkbox" :checked="!hidden[c.f]" :disabled="c.f === 'item_name' || c.f === 'qty'" @change="hidden[c.f] = !$event.target.checked" />{{ __(c.label) }}</label></div>
		<template #footer>
			<button class="pa-btn" @click="reset_layout">{{ __("Reset") }}</button>
			<button class="pa-btn primary" @click="save_layout(), (choosing = false)">{{ __("Save") }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { computed, nextTick, reactive, ref } from "vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import NumInput from "./NumInput.vue";
import { GRID_COLUMNS } from "./config.js";
import { alert, hidden as off, num, remember, show } from "./utils.js";

const props = defineProps({ rows: Array, entry: Object, editable: Boolean, allow_price: Boolean, allow_sale: Boolean, hide_profit: Boolean, warehouses: Array, stock: Object, default_warehouse: String });
const emit = defineEmits(["change", "add", "remove", "scan", "help", "focus-row", "move", "uoms", "bulk"]);
const box = ref(null);
const scan = ref(null);
const lines = computed(() => (props.editable ? [props.entry, ...props.rows] : props.rows));

// ------------------------------------------------------------- columns
const saved = remember("grid") || {};
const hidden = reactive(saved.hidden || Object.fromEntries(GRID_COLUMNS.filter((c) => c.hidden).map((c) => [c.f, true])));
const widths = reactive(saved.widths || {});
const available = computed(() => GRID_COLUMNS.filter((c) => !(c.profit && props.hide_profit)));
const columns = computed(() => available.value.filter((c) => !hidden[c.f]));
const hidden_count = computed(() => available.value.length - columns.value.length);
const width = (c) => widths[c.f] || c.w;
const total_width = computed(() => columns.value.reduce((t, c) => t + width(c), 102));
const choosing = ref(false);
function save_layout() {
	remember("grid", { hidden: { ...hidden }, widths: { ...widths } });
	alert(__("Column layout saved"));
}
function reset_layout() {
	GRID_COLUMNS.forEach((c) => (hidden[c.f] = !!c.hidden));
	Object.keys(widths).forEach((k) => delete widths[k]);
}
function resize(e, c) {
	const from = e.clientX, was = width(c);
	const move = (ev) => (widths[c.f] = Math.max(44, was + ev.clientX - from));
	const up = () => (window.removeEventListener("mousemove", move), window.removeEventListener("mouseup", up));
	window.addEventListener("mousemove", move);
	window.addEventListener("mouseup", up);
}

// ------------------------------------------------------------- cells
function can_edit(c, row) {
	if (!props.editable || !row.item_code) return false;
	if (c.type === "uom") return !row.purchase_order_item && !row.po_detail && !row.pr_detail;
	if (c.type === "warehouse") return !row.pr_detail;
	if (c.f === "selling_rate") return props.allow_sale && props.allow_price;
	return !!c.edit && (!c.price || props.allow_price);
}
const stock_of = (row) => num(props.stock[`${row.item_code}::${row.warehouse || props.default_warehouse}`]);
const gross = (row) => num(row.after_discount_amount) + num(row.gst_amount) + num(row.advance_tax_amount);
function text(c, row) {
	if (c.type === "name") return row.item_name || row.item_code;
	if (!row.item_code) return "";
	if (c.type === "stock") return show(c.k, stock_of(row));
	if (c.type === "gross") return show(c.k, gross(row));
	if (c.type === "num") return show(c.k, row[c.f]);
	return row[c.f] || "";
}
const cell_class = (c, row) => ({
	r: ["num", "stock", "gross"].includes(c.type),
	ro: !can_edit(c, row) && !(row === props.entry && (c.type === "barcode" || c.type === "name")),
	strong: c.strong,
	neg: c.signed && num(row[c.f]) < 0,
});
function fmt_sum(c) {
	const sum = props.rows.reduce((t, r) => t + (c.type === "gross" ? gross(r) : num(r[c.f])), 0);
	return show(c.k, flt(sum, 6));
}

// ------------------------------------------------------------- keyboard
const inputs = (tr) => [...tr.querySelectorAll("[data-edit]")];
function on_key(e) {
	if (e.key !== "Enter" || e.isComposing || e.shiftKey || e.altKey) return;
	const tr = e.target.closest("tr[data-line]");
	const field = e.target.dataset.edit;
	if (!tr || !field) return;
	e.preventDefault();
	const line = Number(tr.dataset.line);
	const row = lines.value[line];
	if (row === props.entry) {
		const list = inputs(tr);
		const next = list[list.indexOf(e.target) + 1];
		if (e.ctrlKey || e.metaKey || !next) emit("add");
		else next.focus();
		return;
	}
	// same column of the row below; on the last row carry on across, then back to the scanner
	const below = box.value.querySelector(`tr[data-line="${line + 1}"] [data-edit="${field}"]`);
	if (below) return below.focus();
	const list = inputs(tr);
	const next = list[list.indexOf(e.target) + 1];
	next ? next.focus() : focus_scan();
}
async function on_scan() {
	const code = (props.entry.barcode || "").trim();
	if (props.entry.item_code) return focus_entry("qty");
	if (code) emit("scan", code);
}
function on_focus(e) {
	const tr = e.target.closest("tr[data-line]");
	if (tr) emit("focus-row", lines.value[Number(tr.dataset.line)]);
}
async function focus_scan() {
	await nextTick();
	const el = [].concat(scan.value || [])[0];
	el && el.focus();
}
async function focus_entry(field) {
	await nextTick();
	const el = box.value.querySelector(`tr.entry [data-edit="${field}"]`);
	el && el.focus();
}

// ------------------------------------------------------------- drag to reorder
const dragging = ref(null);
const over = ref(null);
function drag_start(e, row) {
	dragging.value = row;
	e.dataTransfer.effectAllowed = "move";
	e.dataTransfer.setData("text/plain", "");
}
function drop(row) {
	if (dragging.value && row !== props.entry && row !== dragging.value) emit("move", dragging.value, row);
	dragging.value = over.value = null;
}
defineExpose({ focus_scan, focus_entry });
</script>

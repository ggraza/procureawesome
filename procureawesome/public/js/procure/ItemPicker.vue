<template>
	<Modal :title="__('Product help')" :width="960" @close="$emit('close')">
		<input v-model="txt" class="pa-input" data-autofocus :placeholder="__('Name, code or barcode, any order of words')" @input="later" @keydown="on_key" />
		<table class="pa-plain">
			<thead><tr><th /><th>{{ __("Product") }}</th><th>{{ __("Barcode") }}</th><th>{{ __("Group") }}</th><th>{{ __("UOM") }}</th><th class="r">{{ __("Stock") }}</th></tr></thead>
			<tbody ref="body">
				<tr v-for="(r, i) in rows" :key="r.name" :class="{ on: i === at }" @click="toggle(r)" @dblclick="$emit('pick', [r.name])">
					<td><input type="checkbox" tabindex="-1" :checked="picked.has(r.name)" :aria-label="r.name" @click.stop="toggle(r)" /></td>
					<td><b>{{ r.item_name }}</b><small v-if="r.name !== r.item_name"><br />{{ r.name }}</small></td><td>{{ r.barcode }}</td><td>{{ r.item_group }}</td><td>{{ r.stock_uom }}</td><td class="r">{{ show('qty', r.actual_qty) }}</td>
				</tr>
				<tr v-if="rows && !rows.length"><td colspan="6" class="none">{{ __("No product found.") }}</td></tr>
			</tbody>
		</table>
		<button v-if="more" class="pa-btn" @click="load(rows.length)">{{ __("Show more") }}</button>
		<template #footer>
			<span class="pa-note pa-grow">{{ __("Enter adds the highlighted product. Tick several to add them together.") }}</span>
			<button class="pa-btn primary" :disabled="!picked.size" @click="$emit('pick', [...picked])">{{ __("Add {0} selected", [picked.size]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { nextTick, reactive, ref, shallowRef } from "vue";
import Modal from "./Modal.vue";
import { call, show } from "./utils.js";
const props = defineProps({ profile: String, warehouse: String });
const emit = defineEmits(["close", "pick"]);
const txt = ref("");
const rows = shallowRef(null);
const at = ref(0);
const more = ref(false);
const picked = reactive(new Set());
const body = ref(null);
let timer, seq = 0;
async function load(start = 0) {
	const mine = ++seq;
	const r = await call("items.search_items", { profile: props.profile, txt: txt.value, warehouse: props.warehouse, start });
	if (mine !== seq) return;
	rows.value = start ? rows.value.concat(r) : r;
	more.value = r.length === 50;
	if (!start) at.value = 0;
}
load();
const later = () => (clearTimeout(timer), (timer = setTimeout(() => load(), 200)));
const toggle = (r) => (picked.has(r.name) ? picked.delete(r.name) : picked.add(r.name));
async function on_key(e) {
	const n = (rows.value || []).length;
	if (!n) return;
	if (e.key === "ArrowDown") at.value = Math.min(n - 1, at.value + 1);
	else if (e.key === "ArrowUp") at.value = Math.max(0, at.value - 1);
	else if (e.key === "Enter") emit("pick", picked.size ? [...picked] : [rows.value[at.value].name]);
	else return;
	e.preventDefault();
	await nextTick();
	body.value && body.value.children[at.value] && body.value.children[at.value].scrollIntoView({ block: "nearest" });
}
</script>

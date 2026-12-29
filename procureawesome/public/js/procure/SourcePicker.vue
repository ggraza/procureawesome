<template>
	<Modal :title="source === PO && target !== PR ? __('Select Purchase Order to invoice') : source === PR ? __('Select Purchase Receipt to invoice') : target === PR ? __('Select Purchase Order to receive') : __('Select documents to invoice')" @close="$emit('close')">
		<input v-model="txt" class="pa-input" data-autofocus :placeholder="__('Search number or vendor...')" @input="later" />
		<p class="pa-note">{{ __("Tick more than one of the same vendor to combine them.") }}</p>
		<table class="pa-plain">
			<thead><tr><th /><th>{{ __("No") }}</th><th>{{ __("Date") }}</th><th>{{ __("Vendor") }}</th><th>{{ __("Branch") }}</th><th class="r">{{ __("Amount") }}</th><th>{{ __("Status") }}</th></tr></thead>
			<tbody>
				<tr v-for="r in rows" :key="r.name" :class="{ off: !fits(r) }" @click="fits(r) && toggle(r)">
					<td><input type="checkbox" :checked="picked.some((p) => p.name === r.name)" :disabled="!fits(r)" :aria-label="r.name" @click.stop="toggle(r)" /></td>
					<td class="nw"><b>{{ r.name }}</b></td><td class="nw">{{ date(r.date) }}</td><td>{{ r.supplier_name }}</td><td>{{ r.company }}</td><td class="r">{{ fmt(r.grand_total) }}</td><td>{{ __(r.status) }}</td>
				</tr>
				<tr v-if="rows && !rows.length"><td colspan="7" class="none">{{ __("Nothing pending.") }}</td></tr>
			</tbody>
		</table>
		<template #footer>
			<button class="pa-btn" @click="$emit('close')">{{ __("Cancel") }}</button>
			<button class="pa-btn primary" :disabled="!picked.length || busy" @click="make">{{ target === PR ? __("Create Purchase Receipt") : __("Create Purchase Invoice") }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { ref, shallowRef } from "vue";
import Modal from "./Modal.vue";
import { PO, PR } from "./config.js";
import { call, date, fmt } from "./utils.js";
const props = defineProps({ boot: Object, target: String, supplier: String, source: String });
const emit = defineEmits(["close", "mapped"]);
const txt = ref("");
const rows = shallowRef(null);
const picked = ref([]);
const busy = ref(false);
let timer;
async function load() {
	rows.value = await call("api.pending_sources", { profile: props.boot.profile.name, target: props.target, supplier: props.supplier, source: props.source, txt: txt.value });
	picked.value = [];
}
load();
const later = () => (clearTimeout(timer), (timer = setTimeout(load, 250)));
const fits = (r) => {
	const first = picked.value[0];
	return !first || ["doctype", "supplier", "company", "currency"].every((f) => first[f] === r[f]);
};
function toggle(r) {
	const i = picked.value.findIndex((p) => p.name === r.name);
	i < 0 ? picked.value.push(r) : picked.value.splice(i, 1);
}
async function make() {
	busy.value = true;
	try {
		const sources = picked.value.map((r) => ({ doctype: r.doctype, name: r.name }));
		emit("mapped", await call("api.make_next", { profile: props.boot.profile.name, target: props.target, sources }));
	} finally {
		busy.value = false;
	}
}
</script>

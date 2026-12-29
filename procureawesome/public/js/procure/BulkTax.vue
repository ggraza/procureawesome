<template>
	<Modal :title="__('Apply Tax and Discount to all items')" :width="460" @close="$emit('close')">
		<form id="pa-bulk" class="pa-bulk" @submit.prevent="apply">
			<label><span>{{ __("Tax on") }}</span><select v-model="v.tax_on" class="pa-input" data-autofocus><option value="">{{ __("No change") }}</option><option value="DA">{{ __("DA: amount after discount") }}</option><option value="MRP">{{ __("MRP: included in M.R.P") }}</option></select></label>
			<label><span>{{ __("GST %") }}</span><input v-model="v.gst_" class="pa-input" inputmode="decimal" autocomplete="off" :placeholder="__('No change')" /></label>
			<label><span>{{ __("Special Disc on") }}</span><select v-model="v.discount_on" class="pa-input"><option value="">{{ __("No change") }}</option><option value="GA">{{ __("GA: amount after discount") }}</option><option value="TA">{{ __("TA: amount with taxes") }}</option><option value="IA">{{ __("IA: amount before discount") }}</option></select></label>
			<label><span>{{ __("Special Disc %") }}</span><input v-model="v.special_discount" class="pa-input" inputmode="decimal" autocomplete="off" :placeholder="__('No change')" /></label>
			<label><span>{{ __("Adv Tax %") }}</span><input v-model="v.advance_tax" class="pa-input" inputmode="decimal" autocomplete="off" :placeholder="__('No change')" /></label>
		</form>
		<p class="pa-note">{{ __("Empty fields are left as they are. Enter 0 to remove a tax or discount.") }}</p>
		<template #footer>
			<button class="pa-btn" @click="$emit('close')">{{ __("Cancel") }}</button>
			<button class="pa-btn primary" type="submit" form="pa-bulk">{{ __("Apply to {0} items", [count]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { reactive } from "vue";
import Modal from "./Modal.vue";
import { alert, to_decimals } from "./utils.js";
defineProps({ count: Number });
const emit = defineEmits(["close", "apply"]);
const v = reactive({ tax_on: "", gst_: "", discount_on: "", special_discount: "", advance_tax: "" });
const KIND = { gst_: "tax_percent", advance_tax: "tax_percent", special_discount: "discount_percent" };
function apply() {
	const out = {};
	for (const [f, raw] of Object.entries(v)) {
		const text = String(raw).replace(/[,%\s]/g, "");
		if (text === "") continue;
		if (!KIND[f]) {
			out[f] = text;
			continue;
		}
		const value = Number(text);
		if (!(value >= 0 && value <= 100)) return alert(__("Enter a percentage from 0 to 100."), "orange");
		out[f] = to_decimals(KIND[f], value);
	}
	if (!Object.keys(out).length) return alert(__("Nothing was filled in."), "orange");
	emit("apply", out);
}
</script>

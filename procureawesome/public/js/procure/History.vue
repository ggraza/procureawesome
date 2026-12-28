<template>
	<Modal :title="__('TP Analysis') + ': ' + title" :width="1000" @close="$emit('close')">
		<table class="pa-plain">
			<thead><tr><th>{{ __("Date") }}</th><th>{{ __("Document") }}</th><th>{{ __("Vendor") }}</th><th class="r">{{ __("Qty") }}</th><th>{{ __("UOM") }}</th><th class="r">{{ __("Unit Price") }}</th><th class="r">{{ __("Disc %") }}</th><th class="r">{{ __("GST %") }}</th><th class="r">{{ __("Adv Tax %") }}</th><th class="r">{{ __("Net TP") }}</th><th class="r">{{ __("M.R.P") }}</th></tr></thead>
			<tbody>
				<tr v-for="r in rows" :key="r.source + r.parent + r.rate + r.qty"><td class="nw">{{ date(r.date) }}</td><td class="nw">{{ r.parent }}</td><td>{{ r.supplier_name }}</td><td class="r">{{ show('qty', r.qty) }}</td><td>{{ r.uom }}</td><td class="r">{{ show('rate', r.unit_price) }}</td><td class="r">{{ show('discount_percent', r.discount_percentage_up) }}</td><td class="r">{{ show('tax_percent', r.gst_) }}</td><td class="r">{{ show('tax_percent', r.advance_tax) }}</td><td class="r"><b>{{ show('rate', r.rate) }}</b></td><td class="r">{{ show('rate', r.maximum_retail_price) }}</td></tr>
				<tr v-if="rows && !rows.length"><td colspan="11" class="none">{{ __("Never purchased before.") }}</td></tr>
			</tbody>
		</table>
	</Modal>
</template>
<script setup>
import { shallowRef } from "vue";
import Modal from "./Modal.vue";
import { call, date, show } from "./utils.js";
const props = defineProps({ profile: String, item: String, title: String });
defineEmits(["close"]);
const rows = shallowRef(null);
call("items.price_history", { profile: props.profile, item_code: props.item }).then((r) => (rows.value = r));
</script>

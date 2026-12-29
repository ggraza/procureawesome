<template>
	<div>
		<div class="pa-card pa-headbar"><h2>{{ __("Dashboard") }}</h2></div>
		<div v-if="d" class="pa-tiles">
			<template v-for="t in tiles" :key="t.label">
				<button v-if="t.data" class="pa-tile" @click="$emit('list', t.doctype, t.filter)">
					<span>{{ __(t.label) }}</span><b>{{ t.data.count }}</b><small>{{ __("Net") }}: {{ fmt(t.data.total) }}<br />{{ __("Rounded") }}: {{ fmt(t.data.rounded) }}</small>
				</button>
			</template>
		</div>
		<div class="pa-card pa-quick">
			<template v-for="dt in [PO, PR, PI]" :key="dt">
				<button v-if="boot.permissions[dt].create" class="pa-btn primary" @click="$emit('go', dt, dt === PO ? 'new' : undefined)">
					<Icon :name="dt === PO ? 'plus' : dt === PR ? 'box' : 'bill'" />{{ dt === PO ? __("New Purchase Order") : __(dt) }}
				</button>
			</template>
		</div>
	</div>
</template>
<script setup>
import { computed, shallowRef } from "vue";
import Icon from "./Icon.vue";
import { PI, PO, PR } from "./config.js";
import { call, fmt } from "./utils.js";
const props = defineProps({ boot: Object });
defineEmits(["go", "list"]);
const d = shallowRef(null);
call("api.dashboard", { profile: props.boot.profile.name }).then((r) => (d.value = r));
const tiles = computed(() => [
	{ label: "Draft Orders", doctype: PO, data: d.value[PO].draft, filter: { status: "Draft" } },
	{ label: "Orders to Receive", doctype: PO, data: d.value.to_receive, filter: { status: "To Receive and Bill" } },
	{ label: "Receipts to Bill", doctype: PR, data: d.value.to_bill, filter: { status: "To Bill" } },
	{ label: "Draft Invoices", doctype: PI, data: d.value[PI].draft, filter: { status: "Draft" } },
	{ label: "Orders this Month", doctype: PO, data: d.value[PO].month },
	{ label: "Receipts this Month", doctype: PR, data: d.value[PR].month },
	{ label: "Invoices this Month", doctype: PI, data: d.value[PI].month },
]);
</script>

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
		<div v-if="due" class="pa-card pa-dueboard">
			<div class="top"><h3>{{ __("Suppliers scheduled today") }} <small>{{ __(due.day) }}, {{ date(due.date) }}</small></h3>
				<button v-if="can_plan" class="pa-btn" @click="open_desk('Supplier Schedule')"><Icon name="calendar" />{{ __("Supplier Schedule") }}</button></div>
			<p v-if="!count.all" class="pa-note">{{ __("No supplier is scheduled for today.") }}</p>
			<template v-else>
				<div class="counts">
					<button v-for="c in COUNTS" :key="c.id" :class="[c.id, { on: only === c.id }]" :aria-pressed="only === c.id" @click="only = c.id"><b>{{ count[c.id] }}</b><span>{{ __(c.label) }}</span></button>
				</div>
				<div class="bar" aria-hidden="true"><i class="created" :style="{ flex: count.created }" /><i class="draft" :style="{ flex: count.draft }" /><i class="pending" :style="{ flex: count.pending }" /></div>
				<table class="pa-plain">
					<thead><tr><th>{{ __("Supplier") }}</th><th>{{ __("Location") }}</th><th>{{ __("Status") }}</th><th>{{ __("Purchase Order") }}</th><th class="r">{{ __("Amount") }}</th></tr></thead>
					<tbody>
						<tr v-for="r in shown" :key="r.name" :title="r.notes" @click="$emit('due', r)">
							<td><b>{{ r.supplier_name || r.supplier }}</b></td><td>{{ place(r) || r.company }}</td>
							<td><span class="pa-due" :class="r.status"><i><Icon :name="STATUS[r.status].icon" /></i>{{ __(STATUS[r.status].label) }}</span></td>
							<td><template v-if="r.orders.length">{{ r.orders[0] }}<small v-if="r.orders.length > 1"> +{{ r.orders.length - 1 }}</small></template><a v-else-if="r.status === 'pending' && boot.permissions[PO].create" href="#" @click.prevent.stop="$emit('due', r)">{{ __("Create order") }}</a></td>
							<td class="r">{{ r.total ? fmt(r.total) : "" }}</td>
						</tr>
						<tr v-if="!shown.length"><td colspan="5" class="none">{{ __("None") }}</td></tr>
					</tbody>
				</table>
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
import { computed, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import { PI, PO, PR } from "./config.js";
import { count, due, place, STATUS } from "./schedule.js";
import { call, date, fmt, open_desk } from "./utils.js";
const props = defineProps({ boot: Object });
defineEmits(["go", "list", "due"]);
const COUNTS = [{ id: "all", label: "Scheduled" }, { id: "created", label: "Created" }, { id: "draft", label: "In draft" }, { id: "pending", label: "Pending" }];
const only = ref("all");
const shown = computed(() => due.value.rows.filter((r) => only.value === "all" || r.status === only.value));
const can_plan = frappe.model.can_read("Supplier Schedule");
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

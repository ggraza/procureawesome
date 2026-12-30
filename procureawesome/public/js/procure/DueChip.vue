<template>
	<button class="pa-due" :class="row.status" :title="[__(STATUS[row.status].label), ...row.orders, row.notes].filter(Boolean).join('\n')" @click="$emit('pick', row)">
		<i><Icon :name="STATUS[row.status].icon" /></i>{{ row.supplier_name || row.supplier }}<small v-if="place(row)">{{ place(row) }}</small><span class="sr-only">{{ __(STATUS[row.status].label) }}</span>
	</button>
</template>
<script setup>
import Icon from "./Icon.vue";
import { place, STATUS } from "./schedule.js";
defineProps({ row: Object });
defineEmits(["pick"]);
</script>

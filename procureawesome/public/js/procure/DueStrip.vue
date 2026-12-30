<template>
	<div v-if="count.all" class="pa-card pa-duestrip">
		<button class="head" :aria-expanded="open" @click="flip">
			<Icon name="calendar" /><b>{{ __("Scheduled today") }}</b><span class="day">{{ __(due.day) }}</span>
			<span class="n created" :title="__('Order created')"><Icon name="check" />{{ count.created }}</span><span class="n draft" :title="__('Order in draft')"><Icon name="check" />{{ count.draft }}</span><span class="n pending" :title="__('No order yet')"><Icon name="close" />{{ count.pending }}</span>
			<Icon class="caret" :class="{ shut: !open }" name="down" />
		</button>
		<div v-if="open" class="chips"><DueChip v-for="r in due.rows" :key="r.name" :row="r" @pick="$emit('pick', $event)" /></div>
	</div>
</template>
<script setup>
import { ref } from "vue";
import DueChip from "./DueChip.vue";
import Icon from "./Icon.vue";
import { count, due } from "./schedule.js";
import { remember } from "./utils.js";
defineEmits(["pick"]);
const open = ref(remember("due_open") ?? true);
function flip() {
	open.value = !open.value;
	remember("due_open", open.value);
}
</script>

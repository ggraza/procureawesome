<template>
	<Modal :title="target === PR ? __('New Purchase Receipt') : __('New Purchase Invoice')" :width="460" @close="$emit('close')">
		<div class="pa-newfrom">
			<button v-for="(c, i) in choices" :key="c" :data-autofocus="i === 0 ? '' : null" @click="$emit('pick', c, target)">
				<Icon :name="TEXT[c].icon" /><span><b>{{ __(TEXT[c].label) }}</b><small>{{ __(TEXT[c].help) }}</small></span>
			</button>
		</div>
	</Modal>
</template>
<script setup>
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import { PO, PR } from "./config.js";
defineProps({ target: String, choices: Array });
defineEmits(["close", "pick"]);
const TEXT = {
	[PO]: { icon: "cart", label: "Get from Purchase Order", help: "Items and prices come from the order" },
	[PR]: { icon: "box", label: "Get from Purchase Receipt", help: "For goods that are already in stock" },
	new: { icon: "plus", label: "New", help: "Start empty, without an order" },
};
</script>

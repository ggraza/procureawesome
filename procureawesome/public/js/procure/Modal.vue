<template>
	<div class="pa-modal-back" @mousedown.self="$emit('close')">
		<div ref="box" class="pa-modal" :style="{ maxWidth: width + 'px' }" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1" @keydown.esc.stop="$emit('close')">
			<header>
				<h3>{{ title }}</h3>
				<button class="pa-iconbtn" :title="__('Close')" @click="$emit('close')"><Icon name="close" /></button>
			</header>
			<div class="pa-modal-body"><slot /></div>
			<footer v-if="$slots.footer"><slot name="footer" /></footer>
		</div>
	</div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import Icon from "./Icon.vue";
defineProps({ title: String, width: { type: Number, default: 860 } });
defineEmits(["close"]);
const box = ref(null);
const back_to = document.activeElement;
onMounted(() => (box.value.querySelector("[data-autofocus]") || box.value).focus());
onBeforeUnmount(() => back_to && back_to.isConnected && back_to.focus());
</script>

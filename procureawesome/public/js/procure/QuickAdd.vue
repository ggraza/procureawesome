<template>
	<div class="pa-quickadd">
		<div v-if="profile.show_scan_barcode" class="pa-scanbox">
			<Icon name="scan" />
			<input ref="box" v-model="code" class="pa-input" :placeholder="__('Scan Barcode')" :aria-label="__('Scan Barcode')" autocomplete="off" enterkeyhint="done" @keydown.enter.prevent.stop="send" @keydown.tab="code.trim() && ($event.preventDefault(), send())" />
			<button v-if="phone || touch" type="button" :title="__('Scan with the camera')" :aria-label="__('Scan with the camera')" @click="camera"><Icon name="camera" /></button>
		</div>
		<div v-if="profile.show_item_group_loader" class="group" :title="__('Puts all items of the group in the table')"><GroupLookup :profile="profile.name" :placeholder="__('Load an item group...')" @pick="(name) => name && $emit('group', name)" /></div>
	</div>
</template>
<script setup>
import { ref } from "vue";
import GroupLookup from "./GroupLookup.vue";
import Icon from "./Icon.vue";
import { phone } from "./utils.js";
defineProps({ profile: Object });
const emit = defineEmits(["scan", "group"]);
const code = ref("");
const box = ref(null);
const touch = window.matchMedia("(pointer: coarse)").matches;

function send() {
	const value = code.value.trim();
	code.value = ""; // ready for the next scan at once
	if (value) emit("scan", value);
}
function camera() {
	new frappe.ui.Scanner({ dialog: true, multiple: false, on_scan: (d) => d.decodedText && emit("scan", d.decodedText.trim()) });
}
defineExpose({ focus: () => box.value && box.value.focus() });
</script>

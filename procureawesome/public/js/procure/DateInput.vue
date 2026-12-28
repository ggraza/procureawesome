<template>
	<span class="pa-date">
		<input class="pa-input" autocomplete="off" :value="text" :placeholder="format" :disabled="disabled" @change="typed" @keydown.enter="typed" />
		<input ref="picker" class="pick" type="date" tabindex="-1" aria-hidden="true" :value="modelValue || ''" :min="min" :disabled="disabled" @change="$event.target.value && set($event.target.value)" />
		<button type="button" tabindex="-1" :disabled="disabled" :title="__('Calendar')" @click.prevent="picker.showPicker()"><Icon name="calendar" /></button>
	</span>
</template>
<script setup>
// Shows and reads dates in the user's own format; a native date box follows the browser language instead.
import { computed, ref } from "vue";
import Icon from "./Icon.vue";
import { alert, date } from "./utils.js";
const props = defineProps({ modelValue: String, min: String, disabled: Boolean });
const emit = defineEmits(["update:modelValue", "change"]);
const picker = ref(null);
const format = frappe.datetime.get_user_date_fmt();
const text = computed(() => date(props.modelValue));
function set(value) {
	if (value === (props.modelValue || null)) return;
	emit("update:modelValue", value);
	emit("change", value);
}
function typed(e) {
	const raw = e.target.value.trim();
	if (raw === text.value) return;
	// 5-1-27, 5/1/2027 and 05.01.2027 all work, in the order of the user's format
	const order = format.toLowerCase().split(/[^a-z]+/);
	const parts = raw.split(/\D+/).filter(Boolean);
	const at = (c) => Number(parts[order.findIndex((p) => p[0] === c)]);
	let [y, m, d] = ["y", "m", "d"].map(at);
	if (y < 100) y += 2000;
	const value = new Date(Date.UTC(y, m - 1, d));
	if (!raw) set(null);
	else if (parts.length === 3 && value.getUTCMonth() === m - 1 && value.getUTCDate() === d) set(value.toISOString().slice(0, 10));
	else alert(__("Type the date as {0}.", [format]), "orange");
	e.target.value = text.value;
}
</script>

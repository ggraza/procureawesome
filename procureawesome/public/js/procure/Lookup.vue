<template>
	<div class="pa-lookup">
		<input ref="el" class="pa-input" autocomplete="off" role="combobox" :aria-expanded="open" :disabled="disabled" :placeholder="placeholder" :aria-label="placeholder" :value="open ? text : label || modelValue || ''"
			@focus="start" @click="start" @input="typed" @blur="stop" @keydown="on_key" />
		<button v-if="modelValue && !disabled && !required" class="pa-lookup-x" tabindex="-1" :title="__('Clear')" @mousedown.prevent="pick(null)"><Icon name="close" /></button>
		<ul v-if="open" ref="list" class="pa-lookup-list">
			<li v-for="(o, i) in options" :key="o.value" :style="o.level ? { paddingLeft: 10 + o.level * 14 + 'px' } : null" :class="{ on: i === at }" @mousedown.prevent="pick(o)" @mouseenter="at = i">
				<b>{{ o.label || o.value }}</b><small v-if="o.description">{{ o.description }}</small>
			</li>
			<li v-if="more" class="none">{{ __("{0} more. Type to search.", [more]) }}</li>
			<li v-if="!options.length" class="none">{{ loading ? __("Searching...") : __("No match") }}</li>
		</ul>
	</div>
</template>
<script setup>
import { nextTick, ref } from "vue";
import Icon from "./Icon.vue";
const props = defineProps({ doctype: String, modelValue: String, label: String, filters: Object, disabled: Boolean, required: Boolean, placeholder: String, find: Function, show: Number }); // find(text): own search, a list or a promise. show: how many at once
const emit = defineEmits(["pick"]);
const el = ref(null);
const list = ref(null);
const open = ref(false);
const loading = ref(false);
const text = ref("");
const options = ref([]);
const at = ref(0);
const more = ref(0); // found, but not shown
let timer, seq = 0;
let enter_waiting = false; // Enter pressed before the search answered: take the first result when it does

function search() {
	const mine = ++seq;
	clearTimeout(timer);
	loading.value = true;
	// frappe.call gives a jQuery promise, which has no .finally
	Promise.resolve(props.find ? props.find(text.value) : frappe.call({ method: "frappe.desk.search.search_link", args: { doctype: props.doctype, txt: text.value, filters: props.filters, page_length: 20 }, type: "POST" }))
		.then((r) => {
			if (mine !== seq) return;
			const found = props.find ? r : (r.message || []).map((o) => ({ ...o, description: plain(o) }));
			options.value = props.show ? found.slice(0, props.show) : found;
			more.value = found.length - options.value.length;
			at.value = 0;
			if (enter_waiting && open.value && options.value.length) pick(options.value[0]);
			enter_waiting = false;
		})
		.finally(() => mine === seq && (loading.value = false));
}
// the server repeats the name in front of the description
function plain(o) {
	const text = new DOMParser().parseFromString(o.description || "", "text/html").body.textContent;
	const name = o.label || o.value;
	return text.startsWith(name) ? text.slice(name.length).replace(/^[,\s]+/, "") : text;
}
function start() {
	if (open.value || props.disabled) return;
	text.value = "";
	options.value = [];
	open.value = true;
	search();
}
function typed(e) {
	text.value = e.target.value;
	open.value = true;
	loading.value = true;
	enter_waiting = false;
	clearTimeout(timer);
	timer = setTimeout(search, 200);
}
function stop() {
	open.value = false;
}
function pick(o) {
	open.value = false;
	emit("pick", o ? o.value : null, o ? o.label || o.value : null);
}
function on_key(e) {
	if (!open.value) {
		if (e.key === "ArrowDown") start();
		return;
	}
	const n = options.value.length;
	if (e.key === "ArrowDown" && n) at.value = (at.value + 1) % n;
	else if (e.key === "ArrowUp" && n) at.value = (at.value + n - 1) % n;
	else if (e.key === "Enter") loading.value ? (enter_waiting = true) : n && pick(options.value[at.value]);
	else if (e.key === "Escape") open.value = false;
	else return;
	e.preventDefault();
	e.stopPropagation(); // Escape closes the list, not the popup around it
	nextTick(() => list.value && list.value.children[at.value] && list.value.children[at.value].scrollIntoView({ block: "nearest" }));
}
defineExpose({ focus: () => el.value.focus() });
</script>

<template>
	<input ref="el" class="pa-num" inputmode="decimal" autocomplete="off" :value="focused ? text : shown" @focus="on_focus" @input="text = $event.target.value" @mouseup="on_mouseup" @blur="on_blur" @keydown.enter="commit" @keydown.esc="cancel" />
</template>
<script setup>
import { computed, ref } from "vue";
import { alert, fmt_short, num, show, to_decimals } from "./utils.js";
const props = defineProps({ modelValue: [Number, String], short: Number, kind: String, blank: Boolean });
const emit = defineEmits(["update:modelValue"]);
const el = ref(null);
const focused = ref(false);
const text = ref("");
let start = "";
const shown = computed(() => (props.blank && !num(props.modelValue) ? "" : props.kind ? show(props.kind, props.modelValue) : fmt_short(props.modelValue, props.short)));
function on_focus() {
	start = text.value = String(num(props.modelValue));
	focused.value = true;
	// at once, not on the next frame: a fast typist's first digit would be selected and overwritten
	el.value.value = text.value;
	el.value.select();
	by_mouse = true;
}
// the mouse button going up after the click would drop the selection
let by_mouse = false;
function on_mouseup(e) {
	if (by_mouse) e.preventDefault();
	by_mouse = false;
}
function commit() {
	// only a real edit counts: tabbing through must not change a value or its rounding
	if (text.value === start) return;
	const typed = Math.max(0, num(String(text.value).replace(/[,\s]/g, "")));
	const value = props.kind ? to_decimals(props.kind, typed) : typed;
	if (value !== typed) alert(__("{0} was rounded to {1}, the decimals of your Procurement Profile.", [typed, value]), "orange");
	start = text.value = String(value);
	emit("update:modelValue", value);
}
function on_blur() {
	commit();
	focused.value = false;
}
function cancel() {
	text.value = start;
}
</script>

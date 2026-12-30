<template>
	<Lookup ref="box" doctype="Item Group" :model-value="modelValue" :placeholder="placeholder" :find="find" :show="100" @pick="$emit('pick', $event)" />
</template>
<script setup>
import { ref } from "vue";
import Lookup from "./Lookup.vue";
import { by_words, call } from "./utils.js";
const props = defineProps({ profile: String, modelValue: String, placeholder: String });
defineEmits(["pick"]);
const box = ref(null);
const all = call("items.item_groups", { profile: props.profile }).then((r) => r.map((g) => ({ value: g.name, level: g.level })));
// the tree while nothing is typed; then every word in any order, the best match first
const find = async (text) => (text.trim() ? by_words(await all, text).map((g) => ({ value: g.value })) : await all);
defineExpose({ focus: () => box.value.focus() });
</script>

<template>
	<Modal :title="__('Columns')" :width="560" @close="$emit('close')">
		<p class="pa-note">{{ grid.may_change ? __("Tick what you want to see and move it with the arrows, or drag the headings in the table. It is saved for you as you go.") : __("Users of this profile cannot arrange columns. Save to change the layout for everybody.") }}</p>
		<p class="pa-note">{{ __("Sticky columns stay at the left while the table scrolls. They are not used on a phone.") }}</p>
		<ul class="pa-collist">
			<li class="head"><b>{{ __("Column") }}</b><b class="sticky">{{ __("Sticky") }}</b><b class="arrows">{{ __("Order") }}</b></li>
			<li v-for="(c, i) in cols.available" :key="c.f">
				<label><input type="checkbox" :checked="!cols.hidden[c.f]" :disabled="cols.always.includes(c.f)" @change="cols.show(c, $event.target.checked)" />{{ __(c.label) }}</label>
				<span class="sticky"><input type="checkbox" :checked="cols.sticky[c.f]" :aria-label="__('Sticky') + ' ' + __(c.label)" @change="cols.pin(c, $event.target.checked)" /></span>
				<button class="pa-iconbtn" :disabled="!i" :title="__('Move left')" @click="cols.step(i, -1)"><Icon name="down" class="up" /></button>
				<button class="pa-iconbtn" :disabled="i === cols.available.length - 1" :title="__('Move right')" @click="cols.step(i, 1)"><Icon name="down" /></button>
			</li>
		</ul>
		<template #footer>
			<button v-if="grid.may_change" class="pa-btn" :disabled="!cols.is_own" @click="cols.reset()">{{ __("Use layout of the profile") }}</button>
			<span class="pa-grow" />
			<button v-if="grid.can_set_profile" class="pa-btn" @click="cols.save_profile()">{{ __("Save for the profile") }}</button>
			<button class="pa-btn primary" @click="$emit('close')">{{ __("Done") }}</button>
		</template>
	</Modal>
</template>
<script setup>
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import { grid } from "./utils.js";
defineProps({ cols: Object });
defineEmits(["close"]);
</script>

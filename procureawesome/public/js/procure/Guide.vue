<template>
	<div>
		<div class="pa-card pa-headbar"><h2>{{ __("Guide") }}</h2></div>
		<!-- eslint-disable-next-line vue/no-v-html -- a template of this app, no user content -->
		<div v-if="html" v-html="html" />
		<div v-else class="pa-card pa-empty">{{ __("Loading...") }}</div>
	</div>
</template>
<script setup>
import { ref } from "vue";
import { call } from "./utils.js";
const props = defineProps({ profile: String });
const html = ref("");
call("account.guide", { part: "user", profile: props.profile }).then((r) => (html.value = r));
</script>

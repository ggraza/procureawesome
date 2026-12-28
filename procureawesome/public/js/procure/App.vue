<template>
	<div class="pa-app" :class="{ narrow }">
		<aside class="pa-side">
			<div class="pa-brand"><span>{{ company_name }}</span>
				<button class="pa-iconbtn" :title="__('Collapse menu')" @click="toggle_menu"><Icon :name="narrow ? 'menu' : 'first'" /></button>
			</div>
			<nav>
				<a href="#" class="top" :class="{ on: page === 'dashboard' }" @click.prevent="go()"><Icon name="home" /><span>{{ __("Dashboard") }}</span></a>
				<template v-for="g in menu" :key="g.label">
					<a href="#" class="top" :title="__(g.label)" @click.prevent="toggle_group(g.label)"><Icon :name="g.icon" /><span>{{ __(g.label) }}</span><Icon class="caret" :class="{ shut: shut[g.label] }" name="down" /></a>
					<template v-if="!shut[g.label]">
						<a v-for="m in g.items" :key="m.doctype" href="#" class="sub" :class="{ on: m.page && doctype === m.doctype }" @click.prevent="m.page ? go(m.doctype) : open_desk(m.doctype)">
							<i /><span>{{ __(m.doctype) }}</span><Icon v-if="!m.page" class="ext" name="link" />
						</a>
					</template>
				</template>
			</nav>
		</aside>

		<div class="pa-main">
			<div class="pa-top">
				<button class="pa-iconbtn pa-burger" :title="__('Menu')" @click="toggle_menu"><Icon name="menu" /></button>
				<label v-if="boot && boot.profiles.length" class="pa-profile">{{ __("Profile") }}
					<select class="pa-input" :value="boot.profile.name" :disabled="boot.profiles.length < 2" @change="switch_profile">
						<option v-for="p in boot.profiles" :key="p">{{ p }}</option>
					</select>
				</label>
				<span v-if="boot && boot.profile" class="pa-flow">{{ boot.profile.bypass_purchase_receipt ? __("Order → Invoice (updates stock)") : __("Order → Receipt → Invoice") }}</span>
				<span class="pa-grow" />
				<span v-if="boot" class="pa-hi">{{ __("Hi") }}, <b>{{ boot.full_name || user }}</b></span>
				<button class="pa-btn ghost" @click="exit"><Icon name="exit" />{{ __("Desk") }}</button>
			</div>

			<div class="pa-page">
				<div v-if="!boot" class="pa-card pa-empty">{{ __("Loading...") }}</div>
				<div v-else-if="!boot.profiles.length" class="pa-card pa-empty">
					<h2>{{ __("No Procurement Profile for you yet") }}</h2>
					<p>{{ boot.can_create_profile ? __("Create one and add yourself under Users, then reload this page.") : __("Ask your administrator to add you to a Procurement Profile.") }}</p>
					<button v-if="boot.can_create_profile" class="pa-btn primary" @click="new_profile">{{ __("Create Procurement Profile") }}</button>
				</div>
				<Dashboard v-else-if="page === 'dashboard'" :key="boot.profile.name" :boot="boot" @go="go" @list="open_list" />
				<ListView v-else-if="page === 'list'" :key="'l' + doctype + boot.profile.name" :boot="boot" :doctype="doctype" :preset="preset" @open="go" @create="create" @mapped="open_mapped" />
				<DocForm v-else ref="form" :key="'f' + doctype + boot.profile.name + form_key" :boot="boot" :doctype="doctype" :name="docname" :seed="seed" @open="go" @opened="opened" @create="create" @mapped="open_mapped" @drafts="open_list(doctype, { status: 'Draft' })" />
			</div>
		</div>
		<SourcePicker v-if="picking" :boot="boot" :target="picking" @close="picking = null" @mapped="open_mapped" />
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import Dashboard from "./Dashboard.vue";
import ListView from "./ListView.vue";
import DocForm from "./DocForm.vue";
import SourcePicker from "./SourcePicker.vue";
import { FROM_SLUG, MENU, PI, PR, SLUG } from "./config.js";
import { call, confirm, decimals, open_desk, remember } from "./utils.js";

const boot = shallowRef(null);
const page = ref("dashboard");
const doctype = ref(null);
const docname = ref(null);
const seed = shallowRef(null);
const preset = shallowRef(null);
const form = ref(null);
const form_key = ref(0);
const picking = ref(null);
const narrow = ref(remember("narrow") ?? window.innerWidth < 1100);
const shut = reactive(remember("menu") || {});
const user = frappe.session.user;

const company_name = computed(() => (boot.value && boot.value.profile ? boot.value.profile.company : "ProcureAwesome"));
const allowed = (m) => (m.page ? !boot.value?.permissions || boot.value.permissions[m.doctype].read : frappe.model.can_read(m.doctype));
const menu = computed(() => MENU.map((g) => ({ ...g, items: g.items.filter(allowed) })).filter((g) => g.items.length));
function toggle_group(label) {
	// folded to icons there is nothing to show under a group, so open the menu first
	if (narrow.value) {
		toggle_menu();
		shut[label] = false;
	} else shut[label] = !shut[label];
	remember("menu", { ...shut });
}

async function load(profile) {
	const b = await call("api.get_boot", { profile: profile || remember("profile") });
	Object.assign(decimals, b.decimals);
	boot.value = b;
}
load();

async function switch_profile(e) {
	const name = e.target.value;
	if (!(await may_leave())) {
		e.target.value = boot.value.profile.name;
		return;
	}
	remember("profile", name);
	await load(name);
	go(doctype.value);
}
function toggle_menu() {
	narrow.value = !narrow.value;
	remember("narrow", narrow.value);
}
function new_profile() {
	frappe.new_doc("Procurement Profile");
}

// ------------------------------------------------------------- navigation
let current = "";
let asking = null;
let leaving = false; // the user already agreed to drop unsaved changes

async function may_leave() {
	if (!form.value || !form.value.is_dirty()) return true;
	// one question at a time: the router can report the same change twice
	asking = asking || confirm(__("This document has unsaved changes. Leave without saving?")).finally(() => (asking = null));
	return asking;
}
async function go(dt, name) {
	if (!(await may_leave())) return;
	leaving = true;
	const route = ["procure-awesome", dt && SLUG[dt], dt && name].filter(Boolean);
	if (route.slice(1).join("/") === current) {
		// "+" on a new form, or a menu click on the open page
		form_key.value++;
		leaving = false;
	} else frappe.set_route(route);
}
async function exit() {
	if (!(await may_leave())) return;
	leaving = true;
	frappe.set_route("");
}
function open_list(dt, columns) {
	preset.value = columns;
	go(dt);
}
function create(dt) {
	const p = boot.value.profile;
	const direct = dt === PR ? p.allow_direct_receipt : dt === PI ? p.allow_direct_invoice : true;
	if (direct) {
		seed.value = null;
		go(dt, "new");
	} else picking.value = dt;
}
async function open_mapped(packed) {
	if (!(await may_leave())) return;
	picking.value = null;
	seed.value = packed;
	form_key.value++;
	leaving = true;
	const target = `${SLUG[packed.doc.doctype]}/new`;
	if (current === target) leaving = false;
	else frappe.set_route("procure-awesome", SLUG[packed.doc.doctype], "new");
}
// the form saved a new document: change the address without reloading the form
function opened(name) {
	leaving = true;
	seed.value = null;
	frappe.set_route("procure-awesome", SLUG[doctype.value], name);
}

async function on_route(parts) {
	const target = parts.filter(Boolean).join("/");
	if (target === current) return;
	if (current && !leaving && form.value && form.value.is_dirty()) {
		// browser back button with unsaved work
		if (asking) return;
		const back = current;
		if (!(await may_leave())) {
			frappe.set_route(["procure-awesome", ...back.split("/")]);
			return;
		}
	}
	leaving = false;
	current = target;
	const dt = FROM_SLUG[parts[0]] || null;
	doctype.value = dt;
	docname.value = dt && parts[1] ? parts.slice(1).join("/") : null;
	page.value = !dt ? "dashboard" : docname.value ? "form" : "list";
	if (page.value === "form") preset.value = null;
	if (docname.value !== "new") seed.value = null;
	await nextTick();
	if (window.innerWidth < 900) narrow.value = true;
}

const guard = (e) => {
	if (form.value && form.value.is_dirty()) e.preventDefault();
};
window.addEventListener("beforeunload", guard);
onBeforeUnmount(() => window.removeEventListener("beforeunload", guard));

defineExpose({ on_route });
</script>

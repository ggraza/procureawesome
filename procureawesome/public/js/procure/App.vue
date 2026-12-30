<template>
	<div class="pa-app" :class="classes" :style="variables(shown.theme)" @click="pop = null">
		<aside v-if="nav !== 'Top Menu'" class="pa-side">
			<div class="pa-brand">
				<Brand v-if="!narrow" :brand="brand"><small v-if="company_name !== brand.name">{{ company_name }}</small></Brand>
				<button v-if="nav !== 'Icons Only'" class="pa-iconbtn" :title="__('Collapse menu')" @click="toggle_menu"><Icon :name="narrow ? 'menu' : 'first'" /></button>
				<Brand v-else :brand="brand" small />
			</div>
			<nav>
				<a href="#" class="top" :class="{ on: page === 'dashboard' }" :title="__('Dashboard')" @click.prevent="go()"><Icon name="home" /><span>{{ __("Dashboard") }}</span></a>
				<template v-for="g in menu" :key="g.label">
					<a href="#" class="top group" :class="{ on: narrow && g.items.some((m) => m.page && m.doctype === doctype) }" :title="__(g.label)" @click.prevent.stop="group_click($event, g)"><Icon :name="g.icon" /><span>{{ __(g.label) }}</span><Icon class="caret" :class="{ shut: shut[g.label] }" name="down" /></a>
					<template v-if="!shut[g.label]">
						<a v-for="m in g.items" :key="m.doctype" href="#" class="sub" :class="{ on: m.page && doctype === m.doctype }" @click.prevent="open_item(m)">
							<i /><span>{{ __(m.label || m.doctype) }}</span><Icon v-if="!m.page" class="ext" name="link" />
						</a>
					</template>
				</template>
				<a href="#" class="top" :class="{ on: page === 'guide' }" :title="__('Guide')" @click.prevent="go('guide')"><Icon name="help" /><span>{{ __("Guide") }}</span></a>
			</nav>
		</aside>

		<div class="pa-main">
			<div class="pa-top">
				<button v-if="nav !== 'Top Menu'" class="pa-iconbtn pa-burger" :title="__('Menu')" @click="toggle_menu"><Icon name="menu" /></button>
				<div v-else class="pa-topbrand"><Brand :brand="brand" plain /></div>
				<label v-if="boot && boot.profiles.length" class="pa-profile"><span class="hide-s">{{ __("Profile") }}</span>
					<select class="pa-input" :value="boot.profile.name" :disabled="boot.profiles.length < 2" @change="switch_profile">
						<option v-for="p in boot.profiles" :key="p">{{ p }}</option>
					</select>
				</label>
				<span v-if="boot && boot.profile && !hidden.has('flow')" class="pa-flow">{{ boot.profile.bypass_purchase_receipt ? __("Order → Invoice (updates stock)") : __("Order → Receipt → Invoice") }}</span>
				<span class="pa-grow" />
				<template v-if="boot">
					<button v-if="boot.profile && creatable.length && !hidden.has('new')" class="pa-btn primary" @click.stop="open_pop($event, 'new')"><Icon name="plus" /><span class="hide-s">{{ __("New") }}</span></button>
					<button v-if="boot.profile && boot.look.may_change && !hidden.has('dark')" class="pa-iconbtn" :title="dark ? __('Light theme') : __('Dark theme')" @click="toggle_dark"><Icon :name="dark ? 'sun' : 'moon'" /></button>
					<button v-if="!hidden.has('guide')" class="pa-iconbtn hide-s" :title="__('Guide')" @click="go('guide')"><Icon name="help" /></button>
					<button v-if="!hidden.has('fullscreen')" class="pa-iconbtn hide-s" :title="__('Full screen')" @click="toggle_full"><Icon name="full" /></button>
					<button v-if="!hidden.has('desk')" class="pa-btn ghost hide-s" @click="exit"><Icon name="exit" />{{ __("Desk") }}</button>
					<button class="pa-userbtn" :title="boot.me.full_name" aria-haspopup="menu" @click.stop="open_pop($event, 'user')"><Avatar :me="boot.me" /><b v-if="!hidden.has('name')">{{ boot.me.full_name }}</b><Icon name="down" /></button>
				</template>
			</div>
			<nav v-if="nav === 'Top Menu'" class="pa-topnav">
				<a href="#" :class="{ on: page === 'dashboard' }" @click.prevent="go()"><Icon name="home" />{{ __("Dashboard") }}</a>
				<a v-for="g in menu" :key="g.label" href="#" :class="{ on: g.items.some((m) => m.page && m.doctype === doctype) }" @click.prevent.stop="open_pop($event, 'group', g)"><Icon :name="g.icon" />{{ __(g.label) }}<Icon class="caret" name="down" /></a>
				<a href="#" :class="{ on: page === 'guide' }" @click.prevent="go('guide')"><Icon name="help" />{{ __("Guide") }}</a>
			</nav>

			<div class="pa-page">
				<DueStrip v-if="doctype && boot && boot.profile" @pick="open_due" />
				<div v-if="!boot" class="pa-card pa-empty">{{ __("Loading...") }}</div>
				<Guide v-else-if="page === 'guide'" :profile="boot.profile && boot.profile.name" />
				<div v-else-if="!boot.profiles.length" class="pa-card pa-empty">
					<h2>{{ __("No Procurement Profile for you yet") }}</h2>
					<p>{{ boot.can_create_profile ? __("Create one and add yourself under Users, then reload this page.") : __("Ask your administrator to add you to a Procurement Profile.") }}</p>
					<button v-if="boot.can_create_profile" class="pa-btn primary" @click="new_profile">{{ __("Create Procurement Profile") }}</button>
				</div>
				<Dashboard v-else-if="page === 'dashboard'" :key="boot.profile.name" :boot="boot" @due="open_due" @go="go" @list="open_list" />
				<ListView v-else-if="page === 'list'" :key="'l' + doctype + boot.profile.name" :boot="boot" :doctype="doctype" :preset="preset" @open="go" @create="create" @mapped="open_mapped" />
				<DocForm v-else ref="form" :key="'f' + doctype + boot.profile.name + form_key" :boot="boot" :doctype="doctype" :name="docname" :seed="seed" :start="start" @open="go" @opened="opened" @create="create" @mapped="open_mapped" @drafts="open_list(doctype, { status: 'Draft' })" />
			</div>
		</div>

		<div v-if="pop" class="pa-pop" role="menu" :style="pop.style" @click="pop = null">
			<template v-if="pop.kind === 'group'">
				<div class="title">{{ __(pop.group.label) }}</div>
				<a v-for="m in pop.group.items" :key="m.doctype" href="#" :class="{ on: m.page && doctype === m.doctype }" @click.prevent="open_item(m)">{{ __(m.label || m.doctype) }}<Icon v-if="!m.page" class="ext" name="link" /></a>
			</template>
			<button v-for="dt in creatable" v-else-if="pop.kind === 'new'" :key="dt" @click="create(dt)">{{ __(dt) }}</button>
			<template v-else>
				<div class="who"><Avatar :me="boot.me" /><div><b>{{ boot.me.full_name }}</b><small>{{ boot.me.email || boot.me.user }}</small></div></div>
				<button @click="settings = 'profile'"><Icon name="user" />{{ __("My Settings") }}</button>
				<button v-if="boot.profile" @click="settings = 'theme'"><Icon name="palette" />{{ __("Theme") }}</button>
				<button v-if="boot.profile" @click="settings = 'layout'"><Icon name="layout" />{{ __("Template and Menus") }}</button>
				<button @click="go('guide')"><Icon name="help" />{{ __("Guide") }}</button>
				<hr />
				<button @click="exit"><Icon name="exit" />{{ __("Desk") }}</button>
				<button @click="logout"><Icon name="lock" />{{ __("Log out") }}</button>
			</template>
		</div>
		<Settings v-if="settings" :boot="boot" :start="settings" @close="close_settings" @preview="preview = $event" @look="set_look" @me="boot = { ...boot, me: $event }" @leave="may_leave().then($event)" />
		<NewFrom v-if="asking_source" :target="asking_source.target" :choices="asking_source.choices" @close="asking_source = null" @pick="start_from" />
		<SourcePicker v-if="picking" :boot="boot" :target="picking.target" :source="picking.source" @close="picking = null" @mapped="open_mapped" />
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import Dashboard from "./Dashboard.vue";
import ListView from "./ListView.vue";
import DocForm from "./DocForm.vue";
import NewFrom from "./NewFrom.vue";
import SourcePicker from "./SourcePicker.vue";
import Avatar from "./Avatar.vue";
import Brand from "./Brand.vue";
import DueStrip from "./DueStrip.vue";
import Guide from "./Guide.vue";
import Settings from "./Settings.vue";
import { keep_due } from "./schedule.js";
import { is_dark, variables } from "./themes.js";
import { FROM_SLUG, MENU, PI, PO, PR, SLUG } from "./config.js";
import { alert, call, confirm, decimals, grid, hidden, open_desk, remember } from "./utils.js";

const boot = shallowRef(null);
const page = ref("dashboard");
const doctype = ref(null);
const docname = ref(null);
const seed = shallowRef(null);
const start = shallowRef(null); // { supplier, company, warehouse } for a new order
const preset = shallowRef(null);
const form = ref(null);
const form_key = ref(0);
const picking = ref(null); // { target, source }
const asking_source = ref(null);
const folded = ref(remember("narrow") ?? window.innerWidth < 1100);
const shut = reactive(remember("menu") || {});
const pop = ref(null);
const settings = ref(null);

// ------------------------------------------------------------- look
// the last look of this browser, so the screen does not flash in other colours while loading
const FIRST = { theme: "Default", template: "Modern", sidebar: "Dark", navbar: "Light", ...(remember("look") || {}) };
const preview = ref(null); // tried out in My Settings, not saved yet
const shown = computed(() => ({ ...FIRST, ...(boot.value ? boot.value.look : {}), ...(preview.value || {}) }));
const width = ref(window.innerWidth);
const on_resize = () => (width.value = window.innerWidth);
window.addEventListener("resize", on_resize);
onBeforeUnmount(() => window.removeEventListener("resize", on_resize));
// a phone always gets the menu behind the button
const nav = computed(() => (width.value <= 700 && ["Icons Only", "Top Menu"].includes(shown.value.sidebar) ? "Dark" : shown.value.sidebar));
const narrow = computed(() => nav.value === "Icons Only" || folded.value);
const dark = computed(() => is_dark(shown.value.theme));
const css = (v) => v.toLowerCase().split(" ")[0];
const classes = computed(() => [{ narrow: narrow.value }, `t-${css(shown.value.template)}`, `s-${css(nav.value)}`, `n-${css(shown.value.navbar)}`]);
const brand = computed(() => (boot.value ? boot.value.brand : remember("brand") || { name: "", prefix: "", logo: "", width: 32 }));
function set_look(look) {
	boot.value = { ...boot.value, look };
	preview.value = null;
	keep_look();
}
function keep_look() {
	const { theme, template, sidebar, navbar } = boot.value.look;
	remember("look", { theme, template, sidebar, navbar });
	remember("brand", boot.value.brand);
	hidden.clear();
	boot.value.look.hidden.forEach((b) => hidden.add(b));
}
async function toggle_dark() {
	const now = shown.value.theme;
	if (!dark.value) remember("light_theme", now);
	const back = [remember("light_theme"), boot.value.look.default.theme, "Default"].find((t) => t && !is_dark(t));
	set_look(await call("account.save_look", { profile: boot.value.profile.name, look: { theme: dark.value ? back : "Midnight Dark" } }, { post: true }));
}
function toggle_full() {
	if (document.fullscreenElement) document.exitFullscreen();
	else document.documentElement.requestFullscreen().catch(() => {});
}
function close_settings() {
	settings.value = null;
	preview.value = null;
}

// ------------------------------------------------------------- menus
const company_name = computed(() => (boot.value && boot.value.profile ? boot.value.profile.company : brand.value.name));
const creatable = computed(() => (boot.value && boot.value.profile ? [PO, PR, PI].filter((dt) => boot.value.permissions[dt].create) : []));
function open_pop(e, kind, group) {
	if (pop.value && pop.value.kind === kind && pop.value.group === group) return (pop.value = null);
	const box = e.currentTarget.getBoundingClientRect();
	const beside = kind === "group" && nav.value === "Icons Only";
	const left = Math.max(6, Math.min(beside ? box.right + 6 : kind === "group" ? box.left : box.right - 220, window.innerWidth - 226));
	pop.value = { kind, group, style: { left: `${left}px`, top: `${beside ? Math.min(box.top, window.innerHeight - 60 - group.items.length * 36) : box.bottom + 6}px` } };
}
function group_click(e, g) {
	if (nav.value === "Icons Only") open_pop(e, "group", g);
	else toggle_group(g.label);
}
const open_item = (m) => (m.page ? go(m.doctype) : open_desk(m.doctype));
const on_esc = (e) => e.key === "Escape" && (pop.value = null);
window.addEventListener("keydown", on_esc);
onBeforeUnmount(() => window.removeEventListener("keydown", on_esc));
async function logout() {
	if (!(await may_leave())) return;
	if (!(await confirm(__("Are you sure you want to log out?")))) return;
	form.value = null; // agreed above: no second question from the browser
	await frappe.call({ method: "logout" });
	window.location.href = "/login";
}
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
	if (b.grid) Object.assign(grid, b.grid);
	boot.value = b;
	keep_look();
	set_title();
}
load();
keep_due(() => boot.value && boot.value.profile);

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
	folded.value = !folded.value;
	remember("narrow", folded.value);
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
	const route = ["procure-awesome", dt && (SLUG[dt] || dt), dt && name].filter(Boolean);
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
	if (dt !== PO && p.ask_source_on_new) {
		const sources = dt === PR ? [PO] : p.bypass_purchase_receipt ? [PO, PR] : [PR];
		const choices = [...sources.filter((d) => boot.value.permissions[d].read), ...(direct ? ["new"] : [])];
		// a question with one answer is only a delay
		if (choices.length > 1) asking_source.value = { target: dt, choices };
		else if (choices.length) start_from(choices[0], dt);
		return;
	}
	start_from(direct ? "new" : undefined, dt);
}
function start_from(source, target) {
	asking_source.value = null;
	if (source === "new") {
		seed.value = start.value = null;
		go(target, "new");
	} else picking.value = { target, source };
}
// a supplier of today's schedule: open its order, or start one
function open_due(r) {
	if (r.orders.length) return go(PO, r.orders[0]);
	if (r.status !== "pending") return alert(__("There is an order, but you may not open it."), "orange");
	if (!boot.value.permissions[PO].create) return alert(__("No order yet. You may not create one."), "orange");
	seed.value = null;
	start.value = { supplier: r.supplier, company: r.company, warehouse: r.warehouse };
	go(PO, "new");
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
	page.value = parts[0] === "guide" ? "guide" : !dt ? "dashboard" : docname.value ? "form" : "list";
	if (page.value === "form") preset.value = null;
	if (docname.value !== "new") seed.value = start.value = null;
	await nextTick();
	if (window.innerWidth < 900) folded.value = true;
	set_title();
}

// the browser tab carries the brand too
function set_title() {
	if (!boot.value || !document.body.classList.contains("procure-awesome-open")) return;
	const what = docname.value && docname.value !== "new" ? docname.value : doctype.value ? __(doctype.value) : page.value === "guide" ? __("Guide") : "";
	frappe.utils.set_title([what, brand.value.name].filter(Boolean).join(" - "));
}

const guard = (e) => {
	if (form.value && form.value.is_dirty()) e.preventDefault();
};
window.addEventListener("beforeunload", guard);
onBeforeUnmount(() => window.removeEventListener("beforeunload", guard));

defineExpose({ on_route });
</script>

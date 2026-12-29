// Columns a user can move, resize, hide and make sticky. Used by the items table and the lists.
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { alert, call, confirm, grid, phone, remember } from "./utils.js";

// table: "items" or a doctype; defs: all columns; box: ref of the scrolling element;
// left: width of what is always fixed at the left; may_show: which columns this user may see at all; forced: shown although hidden
export function use_columns({ table, profile, defs, box, always, left = 0, may_show = () => true, forced = () => false, on_hide = () => {} }) {
	const by_name = Object.fromEntries(defs.map((c) => [c.f, c]));
	const mine = () => grid.tables[table];
	const order = ref([]);
	const hidden = reactive({});
	const widths = reactive({});
	const sticky = reactive({});
	function use(layout) {
		order.value = [...layout.order];
		for (const c of defs) {
			hidden[c.f] = layout.hidden.includes(c.f);
			sticky[c.f] = layout.sticky.includes(c.f);
		}
		Object.keys(widths).forEach((k) => delete widths[k]);
		Object.assign(widths, layout.widths);
	}
	use(mine().layout);
	// arranged before layouts were kept on the server: still in this browser
	const old = table === "items" && remember("grid");
	if (old && !mine().own && grid.may_change) {
		Object.assign(hidden, old.hidden);
		Object.assign(widths, old.widths);
	}

	const may_arrange = computed(() => grid.may_change || grid.can_set_profile);
	const available = computed(() => order.value.map((f) => by_name[f]).filter((c) => c && may_show(c)));
	const columns = computed(() => available.value.filter((c) => !hidden[c.f] || forced(c)));
	const width = (c) => widths[c.f] || c.w;
	const total = computed(() => columns.value.reduce((t, c) => t + width(c), 0));

	// ------------------------------------------------------------- sticky
	const room = ref(0);
	const measure = () => box.value && (room.value = box.value.clientWidth);
	let watcher;
	onMounted(() => {
		measure();
		watcher = new ResizeObserver(measure);
		box.value && watcher.observe(box.value);
	});
	onBeforeUnmount(() => watcher && watcher.disconnect());
	// {field: distance from the left}. Never more than two thirds of the table, or nothing could scroll; none on a phone
	const pins = computed(() => {
		const out = {};
		let at = left;
		if (phone.value) return out;
		for (const c of columns.value) {
			if (!sticky[c.f]) continue;
			if (room.value && at + width(c) > room.value * 0.67) break;
			out[c.f] = at;
			at += width(c);
		}
		return out;
	});
	const pin_class = (c) => ({ pin: c.f in pins.value });
	const pin_style = (c) => (c.f in pins.value ? { left: `${pins.value[c.f]}px` } : null);

	// ------------------------------------------------------------- keep
	const layout = () => ({
		order: [...order.value], hidden: order.value.filter((f) => hidden[f]), sticky: order.value.filter((f) => sticky[f]), widths: { ...widths },
	});
	const set_mine = (value) => (grid.tables = { ...grid.tables, [table]: value });
	const forget_old = () => table === "items" && remember("grid", null);
	let timer;
	function store() {
		if (!grid.may_change) return; // only tried out, until saved for the profile
		set_mine({ layout: layout(), own: true }); // the next page opened shows it at once
		clearTimeout(timer);
		timer = setTimeout(async () => {
			await call("grid.save_layout", { profile, table, layout: layout() }, { post: true });
			forget_old();
		}, 500);
	}
	async function reset() {
		clearTimeout(timer);
		set_mine((await call("grid.save_layout", { profile, table }, { post: true })).tables[table]);
		forget_old();
		use(mine().layout);
		alert(__("Back to the layout of the profile"));
	}
	async function save_profile() {
		if (!(await confirm(__("Use these columns for all users of {0}? Users who arranged their own keep them, as long as the profile allows it.", [frappe.utils.escape_html(profile)])))) return;
		set_mine((await call("grid.save_profile_layout", { profile, table, layout: layout() }, { post: true })).tables[table]);
		alert(__("Saved for the profile"));
	}
	function show(c, on) {
		hidden[c.f] = !on;
		if (!on) on_hide(c);
		store();
	}
	function pin(c, on) {
		sticky[c.f] = on;
		store();
	}

	// ------------------------------------------------------------- move
	function put(field, target, after) {
		const list = order.value.filter((f) => f !== field);
		list.splice(list.indexOf(target) + (after ? 1 : 0), 0, field);
		order.value = list;
		store();
	}
	const step = (i, by) => put(available.value[i].f, available.value[i + by].f, by > 0);
	const moving = ref(null);
	const over = ref(null);
	const side = ref("before");
	const head_class = (c) => ({ movable: may_arrange.value, lifted: moving.value === c.f, [side.value]: moving.value && over.value === c.f, ...pin_class(c) });
	function drag(e, c) {
		moving.value = c.f;
		e.dataTransfer.effectAllowed = "move";
		e.dataTransfer.setData("text/plain", "");
	}
	const drag_end = () => (moving.value = over.value = null);
	function drag_over(e, c) {
		if (!moving.value) return;
		e.preventDefault();
		const cell = e.currentTarget.getBoundingClientRect();
		side.value = e.clientX > cell.left + cell.width / 2 ? "after" : "before";
		over.value = c.f;
		// near the edge the table scrolls along
		const b = box.value.getBoundingClientRect();
		if (e.clientX > b.right - 90) box.value.scrollLeft += 14;
		else if (e.clientX < b.left + 90) box.value.scrollLeft -= 14;
	}
	function drop(c) {
		if (moving.value && moving.value !== c.f) put(moving.value, c.f, side.value === "after");
		drag_end();
	}

	// ------------------------------------------------------------- width
	function resize(e, c) {
		const from = e.clientX, was = width(c);
		const move = (ev) => (widths[c.f] = Math.min(800, Math.max(44, was + ev.clientX - from)));
		const up = () => {
			window.removeEventListener("mousemove", move);
			window.removeEventListener("mouseup", up);
			if (width(c) !== was) store();
		};
		window.addEventListener("mousemove", move);
		window.addEventListener("mouseup", up);
	}
	function own_width(c) {
		widths[c.f] = c.w;
		store();
	}

	return reactive({
		available, columns, hidden, sticky, total, may_arrange, width, pin_class, pin_style, head_class, show, pin, step, reset, save_profile,
		drag, drag_end, drag_over, drop, resize, own_width, always, is_own: computed(() => mine().own),
	});
}

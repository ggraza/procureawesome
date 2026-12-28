<template>
	<svg class="pa-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
		<path v-for="d in PATHS[name]" :key="d" :d="d" />
	</svg>
</template>
<script setup>
defineProps({ name: String });
const PATHS = {
	plus: ["M12 5v14", "M5 12h14"],
	dots: ["M12 5h.01", "M12 12h.01", "M12 19h.01"],
	menu: ["M4 7h16", "M4 12h16", "M4 17h16"],
	edit: ["M4 20h4L19 9l-4-4L4 16z", "M13.5 6.5l4 4"],
	eye: ["M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z", "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6"],
	trash: ["M4 7h16", "M9 7V4h6v3", "M6 7l1 13h10l1-13", "M10 11v5", "M14 11v5"],
	print: ["M7 8V3h10v5", "M7 17H4V8h16v9h-3", "M7 14h10v7H7z"],
	first: ["M18 6l-7 6 7 6", "M6 6v12"],
	prev: ["M15 6l-6 6 6 6"],
	next: ["M9 6l6 6-6 6"],
	last: ["M6 6l7 6-7 6", "M18 6v12"],
	search: ["M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14", "M20 20l-4-4"],
	close: ["M6 6l12 12", "M18 6L6 18"],
	save: ["M5 4h11l3 3v13H5z", "M8 4v5h7V4", "M8 20v-6h8v6"],
	cart: ["M3 4h3l2 11h10l2-8H7", "M9 20h.01", "M17 20h.01"],
	home: ["M4 11l8-7 8 7", "M6 10v10h12V10"],
	exit: ["M14 4h5v16h-5", "M10 8l-4 4 4 4", "M6 12h9"],
	link: ["M14 4h6v6", "M20 4l-9 9", "M18 14v6H4V6h6"],
	grip: ["M12 4v16", "M9 7l3-3 3 3", "M9 17l3 3 3-3"],
	refresh: ["M20 11a8 8 0 1 0-2 6", "M20 5v6h-6"],
	down: ["M6 9l6 6 6-6"],
	calendar: ["M4 6h16v14H4z", "M4 10h16", "M8 3v4", "M16 3v4"],
	box: ["M4 8l8-4 8 4v8l-8 4-8-4z", "M4 8l8 4 8-4", "M12 12v8"],
	user: ["M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8", "M4 20c1-4 4-5 8-5s7 1 8 5"],
	gear: ["M4 7h9", "M17 7h3", "M15 5v4", "M4 17h3", "M11 17h9", "M9 15v4"],
	bill: ["M6 3h12v18l-3-2-3 2-3-2-3 2z", "M9 8h6", "M9 12h6"],
};
</script>

/*
 * SkyPortal IOS module memory map.
 * 0x136DC000-0x13700000 lies between MLOAD's data (ends 0x136D9184) and
 * MLOAD's heap (0x13700000) in d2x-v11-beta3; no d2x module uses it.
 */
OUTPUT_FORMAT("elf32-bigarm")
OUTPUT_ARCH(arm)
ENTRY(_start)

MEMORY {
	table		: ORIGIN = 0x0,        LENGTH = 0x4000
	exe(rx)		: ORIGIN = 0x136DC000, LENGTH = 0x8000
	data(rw)	: ORIGIN = 0x136E4000, LENGTH = 0x1C000
}

SECTIONS {
	.ios_info_table : { KEEP(*(.ios_info_table)) } > table

	.init : {
		__sky_start = .;
		*(.init)
		. = ALIGN(4);
	} > exe

	.text : {
		*(.text*)
		*(.glue_7) *(.glue_7t)
		. = ALIGN(4);
	} > exe

	.rodata : {
		*(.rodata) *(.rodata.*)
		. = ALIGN(4);
	} > exe

	.data : {
		*(.data) *(.data.*)
		. = ALIGN(4);
	} > data

	.bss (NOLOAD) : {
		*(.bss) *(.bss.*) *(COMMON)
		KEEP(*(.ios_bss))
		. = ALIGN(4);
		__sky_end = .;
	} > data

	/DISCARD/ : { *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }
}

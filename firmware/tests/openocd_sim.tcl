# SPDX-License-Identifier: MIT
#
# Runs firmware/swd/nano.cfg with the OpenOCD 0.12.0 Tcl scripts in tclsh.
# Stubs replace OpenOCD's native commands and log operations on the chip.
# firmware/tests/test_flashing_doc.py supplies the scripts and reads the log.
#
#   tclsh openocd_sim.tcl <openocd-dir> <nano.cfg> <scenario>
#
# scenario: ok, write-fails or verify-fails runs nano_first_flash; settings
# runs nano_settings over the words given after it (from 0xFF000).

lassign $argv openocd_dir nano_cfg scenario
set memory [lrange $argv 3 end]

proc ev {args} {
	puts "EV [join $args { }]"
}

# --- file lookup -----------------------------------------------------------
proc ocd_find {name} {
	set path [file join $::openocd_dir tcl $name]
	if {![file isfile $path]} {
		error "can't find $name"
	}
	return $path
}

# --- configuration commands (no effect on the chip) ------------------------
proc adapter {args} {}
proc transport {sub {name ""}} {
	if {$sub ne "select"} { error "transport $sub" }
	if {$name ne ""} { set ::selected_transport $name }
	return $::selected_transport
}
proc swd {args} {}
proc dap {args} {}
proc add_help_text {args} {}
proc add_usage_text {args} {}
proc poll {args} {}
proc sleep {args} {}
proc echo {text} { puts "ECHO $text" }
proc init {} {}
proc shutdown {args} { ev shutdown $args }
proc cortex_m {args} {
	if {[lindex $args 0] eq "reset_config"} {
		set ::reset_config [lindex $args 1]
	}
}
proc target {sub args} {
	switch -- $sub {
		create { proc [lindex $args 0] {sub args} {
			switch -- $sub {
				cget { return nrf52.dap }
				default { return "" }
			}
		} }
		current { return nrf52.cpu }
	}
}
proc flash {sub args} {
	switch -- $sub {
		bank { return }
		write_image {
			ev flash write_image {*}$args
			if {$::scenario eq "write-fails"} { error "write failed" }
		}
		default { error "flash $sub" }
	}
}

# --- CTRL-AP (AP 1) of the nRF52840, PS v1.11 4.8.3 ------------------------
proc nrf52.dap {sub ap reg args} {
	if {$sub ne "apreg" || $ap != 1} { error "nrf52.dap $sub $ap" }
	set value [lindex $args 0]
	switch -- [format 0x%x $reg] {
		0x0 { if {$value ne ""} { ev CTRL-AP RESET $value } ; return 0 }
		0x4 { if {$value == 1} { ev CTRL-AP ERASEALL } ; return 0 }
		0x8 { return 0 }
		0xc { return 1 }
		0xfc { return 0x02880000 }
	}
	error "CTRL-AP register $reg"
}

# --- memory and reset ------------------------------------------------------
proc reset {mode} { ev reset $mode $::reset_config }
proc verify_image {args} {
	ev verify_image {*}$args
	if {$::scenario eq "verify-fails"} { error "verify failed" }
}
# mem_helper.tcl defines mrw only when nano.cfg sources it. In OpenOCD 0.12.0,
# tcl/mem_helper.tcl:6-8 returns the result of read_memory $reg 32 1.
proc read_memory {address width count} {
	if {$width != 32 || $count != 1} {
		error "expected one 32-bit word"
	}
	set i [expr {($address - 0xFF000) / 4}]
	if {$i >= 0 && $i < [llength $::memory]} {
		return [list [expr {[lindex $::memory $i]}]]
	}
	return [list 0]
}
proc mww {address value} { ev mww $address $value }
proc dump_image {file address size} { ev dump_image $file $address $size }

set reset_config none
source [file join $openocd_dir src helper startup.tcl]
source [file join $openocd_dir src target startup.tcl]
source [file join $openocd_dir src flash startup.tcl]
source $nano_cfg
if {$scenario eq "settings"} {
	nano_settings
	exit
}
if {[catch {nano_first_flash image.hex rb/first} message]} {
	puts "RESULT error $message"
} else {
	puts "RESULT ok"
}

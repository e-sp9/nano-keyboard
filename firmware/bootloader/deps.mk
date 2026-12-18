# SPDX-License-Identifier: MIT
# Read after the bootloader's own Makefile (make -f Makefile -f deps.mk ...):
# list the headers each object of the bootloader includes, with the Makefile's
# own flags, for firmware/tools/components.py. Does not touch the build.
nano-deps:
	@rm -f $(NANO_DEPS)
	@$(foreach s,$(C_SRC),$(CC) $(CFLAGS) $(INC_PATHS) -M -MT $(BUILD)/$(notdir $(s:.c=.o)) $(s) >>$(NANO_DEPS) &&) true
	@$(foreach s,$(ASM_SRC),$(CC) -x assembler-with-cpp $(ASFLAGS) $(INC_PATHS) -M -MT $(BUILD)/$(notdir $(s:.S=.o)) $(s) >>$(NANO_DEPS) &&) true

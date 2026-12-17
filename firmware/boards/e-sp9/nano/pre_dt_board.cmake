# Copyright (c) 2026 e-sp9
# SPDX-License-Identifier: MIT

# power, clock, acl and flash-controller share a unit address on nRF52.
list(APPEND EXTRA_DTC_FLAGS "-Wno-unique_unit_address_if_enabled")

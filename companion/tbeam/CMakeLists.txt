# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.16)

# The program for the LilyGO T-Beam S3 Supreme (SX1262, 902-928 MHz) that hangs on River's USB port.
# Radio, power chip, pins and display come unchanged from the firmware of the SWARM project
# (https://github.com/alexandergmzx/swarm-node-firmware, MIT), at the commit named here.
set(SWARM_COMMIT 831941552580bf3f286b8f483c8264537f3bbb7e)
if(NOT DEFINED SWARM_TBEAM)
    set(SWARM_TBEAM "${CMAKE_CURRENT_LIST_DIR}/../../../swarm/firmware/tbeam")
endif()
execute_process(COMMAND git -C ${SWARM_TBEAM} rev-parse HEAD OUTPUT_VARIABLE have OUTPUT_STRIP_TRAILING_WHITESPACE)
execute_process(COMMAND git -C ${SWARM_TBEAM} status --porcelain -- components profiles OUTPUT_VARIABLE dirty)
if(NOT have STREQUAL SWARM_COMMIT OR dirty)
    message(FATAL_ERROR "${SWARM_TBEAM} is not a clean ${SWARM_COMMIT}")
endif()
set(EXTRA_COMPONENT_DIRS
    "${SWARM_TBEAM}/components/board" "${SWARM_TBEAM}/components/radio"
    "${SWARM_TBEAM}/components/pmu" "${SWARM_TBEAM}/components/display"
    "${SWARM_TBEAM}/third_party/RadioLib" "${SWARM_TBEAM}/third_party/XPowersLib")
set(COMPONENTS main)
set(PROJECT_VER "1")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(river_nerve)

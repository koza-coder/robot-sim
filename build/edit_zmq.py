#!/usr/bin/env python3
# exp1102 (Claude 2026-11-12): vla.cpp CMakeLists: on Windows link the static libzmq.a from PREFIX (no ZeroMQ CMake package is installed
# by a static-only libzmq build). usage: edit_zmq.py VLA_SRC PREFIX
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / 'CMakeLists.txt'; pre = sys.argv[2]; s = p.read_text()
old = '''        find_package(ZeroMQ CONFIG REQUIRED)
        set(VLA_ZMQ_TARGET libzmq)'''
new = f'''        add_library(vla_zmq_static STATIC IMPORTED)
        set_target_properties(vla_zmq_static PROPERTIES IMPORTED_LOCATION "{pre}/lib/libzmq.a"
            INTERFACE_INCLUDE_DIRECTORIES "{pre}/include" INTERFACE_COMPILE_DEFINITIONS ZMQ_STATIC
            INTERFACE_LINK_LIBRARIES "ws2_32;iphlpapi")
        set(VLA_ZMQ_TARGET vla_zmq_static)'''
assert s.count(old) == 1, 'zmq block not found exactly once'
s = s.replace(old, new)
# fully static build: there are no runtime DLLs, and `cmake -E copy_if_different <nothing> <dir>` fails the link step
old2 = '''                COMMAND ${CMAKE_COMMAND} -E copy_if_different
                        $<TARGET_RUNTIME_DLLS:${tgt}> $<TARGET_FILE_DIR:${tgt}>
                COMMAND_EXPAND_LISTS)'''
new2 = '''                COMMAND ${CMAKE_COMMAND} -E echo "static build: no runtime DLLs to copy"
                COMMAND_EXPAND_LISTS)'''
assert s.count(old2) == 1, 'dll copy block not found exactly once'
p.write_text(s.replace(old2, new2)); print('edit_zmq: ok')

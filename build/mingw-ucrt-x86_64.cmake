set(CMAKE_SYSTEM_NAME      Windows)
set(CMAKE_SYSTEM_PROCESSOR x86_64)

set(TC x86_64-w64-mingw32ucrt)
set(CMAKE_C_COMPILER   ${TC}-gcc)
set(CMAKE_CXX_COMPILER ${TC}-g++)
set(CMAKE_RC_COMPILER  ${TC}-windres)
set(CMAKE_AR           ${TC}-ar)
set(CMAKE_RANLIB       ${TC}-ranlib)

set(CMAKE_FIND_ROOT_PATH /usr/${TC})
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE BOTH)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE BOTH)

# static libgcc/libstdc++/winpthread so no extra GCC runtime DLLs need shipping
set(_ST "")
set(CMAKE_EXE_LINKER_FLAGS_INIT    "${_ST}")
set(CMAKE_SHARED_LINKER_FLAGS_INIT "${_ST}")

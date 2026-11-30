cmake_minimum_required(VERSION 3.18...3.31)
project(steamworks_py LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Python 3.15 REQUIRED COMPONENTS Interpreter Development.Module)
execute_process(
  COMMAND "${Python_EXECUTABLE}" -m nanobind --cmake_dir
  OUTPUT_STRIP_TRAILING_WHITESPACE OUTPUT_VARIABLE nanobind_ROOT)
find_package(nanobind CONFIG REQUIRED)

# ---------------------------------------------------------------- SDK
# Normally set by build_support/backend.py (pip install). For plain CMake
# builds, fall back to the same locator script.
set(STEAMWORKS_SDK_DIR "" CACHE PATH "Path to the Steamworks SDK 'sdk' folder")
set(STEAMWORKS_SDK_VERSION "" CACHE STRING "Steamworks SDK version (e.g. 1.65)")
if(NOT STEAMWORKS_SDK_DIR)
  execute_process(
    COMMAND "${Python_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/build_support/sdk_locate.py"
    RESULT_VARIABLE _sdk_rc OUTPUT_VARIABLE STEAMWORKS_SDK_DIR
    OUTPUT_STRIP_TRAILING_WHITESPACE)
  if(NOT _sdk_rc EQUAL 0)
    message(FATAL_ERROR "steamworks-py: Steamworks SDK not found (see the message above).")
  endif()
endif()
file(TO_CMAKE_PATH "${STEAMWORKS_SDK_DIR}" STEAMWORKS_SDK_DIR)
set(STEAM_JSON "${STEAMWORKS_SDK_DIR}/public/steam/steam_api.json")
if(NOT EXISTS "${STEAM_JSON}")
  message(FATAL_ERROR "steamworks-py: ${STEAM_JSON} not found. STEAMWORKS_SDK_DIR must be the SDK's 'sdk' folder.")
endif()

# Pick the redistributable for this platform.
set(_bin "${STEAMWORKS_SDK_DIR}/redistributable_bin")
if(WIN32)
  if(CMAKE_SIZEOF_VOID_P EQUAL 8)
    set(STEAM_IMPLIB "${_bin}/win64/steam_api64.lib")
    set(STEAM_RUNTIME "${_bin}/win64/steam_api64.dll")
  else()
    set(STEAM_IMPLIB "${_bin}/steam_api.lib")
    set(STEAM_RUNTIME "${_bin}/steam_api.dll")
  endif()
elseif(APPLE)
  set(STEAM_RUNTIME "${_bin}/osx/libsteam_api.dylib")
elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  string(TOLOWER "${CMAKE_SYSTEM_PROCESSOR}" _proc)
  if(_proc MATCHES "aarch64|arm64")
    set(_dir linuxarm64)
  elseif(CMAKE_SIZEOF_VOID_P EQUAL 4)
    set(_dir linux32)
  else()
    set(_dir linux64)
  endif()
  set(STEAM_RUNTIME "${_bin}/${_dir}/libsteam_api.so")
else()
  message(FATAL_ERROR "steamworks-py: unsupported platform ${CMAKE_SYSTEM_NAME}. Supported: Windows, Linux, macOS.")
endif()
foreach(_f IN ITEMS ${STEAM_RUNTIME} ${STEAM_IMPLIB})
  if(NOT EXISTS "${_f}")
    message(FATAL_ERROR "steamworks-py: ${_f} is missing from your SDK. Re-download the SDK zip.")
  endif()
endforeach()

add_library(steam_api SHARED IMPORTED)
set_target_properties(steam_api PROPERTIES IMPORTED_LOCATION "${STEAM_RUNTIME}")
if(WIN32)
  set_target_properties(steam_api PROPERTIES IMPORTED_IMPLIB "${STEAM_IMPLIB}")
endif()

# ---------------------------------------------------------------- codegen
set(GEN_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
# The big generated files are split into shards so they compile in parallel
# (one huge file is a single-core job, which is very slow with MSVC).
set(STEAMWORKS_GEN_SHARDS 8 CACHE STRING "Number of .cpp files each large generated file is split into")
set(GEN_SOURCES
  "${GEN_DIR}/gen_enums.cpp"
  "${GEN_DIR}/gen_structs.cpp"
  "${GEN_DIR}/gen_callbacks.cpp"
  "${GEN_DIR}/gen_interfaces.cpp")
math(EXPR _last "${STEAMWORKS_GEN_SHARDS} - 1")
foreach(_k RANGE ${_last})
  foreach(_stem IN ITEMS structs callbacks interfaces)
    list(APPEND GEN_SOURCES "${GEN_DIR}/gen_${_stem}_${_k}.cpp")
  endforeach()
endforeach()
# No CONFIGURE_DEPENDS: it makes the VS generator run a VerifyGlobs cmd step that
# breaks when the project path has non-ASCII characters.
file(GLOB CODEGEN_PY "${CMAKE_CURRENT_SOURCE_DIR}/codegen/*.py")
add_custom_command(
  OUTPUT ${GEN_SOURCES}
  COMMAND "${Python_EXECUTABLE}" -m codegen --json "${STEAM_JSON}" --out "${GEN_DIR}" --shards ${STEAMWORKS_GEN_SHARDS}
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  DEPENDS ${CODEGEN_PY} "${STEAM_JSON}"
  COMMENT "Generating Steamworks bindings from steam_api.json"
  VERBATIM)

# ---------------------------------------------------------------- module
nanobind_add_module(_steamworks NB_STATIC
  src/cpp/module.cpp
  src/cpp/extras.cpp
  src/cpp/hooks.cpp
  src/cpp/matchmaking.cpp
  ${GEN_SOURCES})
target_include_directories(_steamworks PRIVATE
  "${STEAMWORKS_SDK_DIR}/public"
  "${CMAKE_CURRENT_SOURCE_DIR}/src/cpp")
target_compile_definitions(_steamworks PRIVATE
  STEAMWORKS_SDK_VERSION_STR="${STEAMWORKS_SDK_VERSION}")
target_link_libraries(_steamworks PRIVATE steam_api)
if(APPLE)
  set_target_properties(_steamworks PROPERTIES INSTALL_RPATH "@loader_path" BUILD_RPATH "@loader_path")
elseif(UNIX)
  set_target_properties(_steamworks PROPERTIES INSTALL_RPATH "$ORIGIN" BUILD_RPATH "$ORIGIN")
endif()
# Put the Steam runtime next to the module so it loads (and stubgen can import it).
add_custom_command(TARGET _steamworks POST_BUILD
  COMMAND ${CMAKE_COMMAND} -E copy_if_different "${STEAM_RUNTIME}" "$<TARGET_FILE_DIR:_steamworks>")

install(TARGETS _steamworks LIBRARY DESTINATION steamworks RUNTIME DESTINATION steamworks)
install(FILES "${STEAM_RUNTIME}" DESTINATION steamworks)

# ---------------------------------------------------------------- stubs
option(STEAMWORKS_STUBS "Generate .pyi stubs" ON)
if(STEAMWORKS_STUBS)
  nanobind_add_stub(_steamworks_stub
    MODULE _steamworks
    OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/_steamworks.pyi"
    PYTHON_PATH "$<TARGET_FILE_DIR:_steamworks>"
    DEPENDS _steamworks)
  install(FILES "${CMAKE_CURRENT_BINARY_DIR}/_steamworks.pyi" DESTINATION steamworks)
endif()

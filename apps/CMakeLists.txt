cmake_minimum_required(VERSION 3.14)

project(apps LANGUAGES CXX)

set(CMAKE_INCLUDE_CURRENT_DIR ON)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set (USE_ARMADILLO ON)

ENABLE_LANGUAGE(C)

# Reuse FetchContent downloads across rebuilds and avoid network update checks.
set(FETCHCONTENT_BASE_DIR "${CMAKE_SOURCE_DIR}/../external/.cache/fetchcontent" CACHE PATH "Shared FetchContent cache directory")
set(FETCHCONTENT_UPDATES_DISCONNECTED ON CACHE BOOL "Skip remote updates for FetchContent dependencies" FORCE)
set(FETCHCONTENT_UPDATES_DISCONNECTED_TETGEN ON CACHE BOOL "Skip tetgen remote updates" FORCE)
set(FETCHCONTENT_UPDATES_DISCONNECTED_TRIANGLE ON CACHE BOOL "Skip triangle remote updates" FORCE)
option(MUSE_OFFLINE_BUILD "Disallow network access for FetchContent" OFF)
if(MUSE_OFFLINE_BUILD)
    set(FETCHCONTENT_FULLY_DISCONNECTED ON CACHE BOOL "Disable all FetchContent downloads" FORCE)
else()
    set(FETCHCONTENT_FULLY_DISCONNECTED OFF CACHE BOOL "Disable all FetchContent downloads" FORCE)
endif()

# If previous downloads exist in this build tree, force reuse to avoid any fetch step.
if(EXISTS "${CMAKE_BINARY_DIR}/_deps/tetgen-src/CMakeLists.txt")
    set(FETCHCONTENT_SOURCE_DIR_TETGEN "${CMAKE_BINARY_DIR}/_deps/tetgen-src" CACHE PATH "Local tetgen source override" FORCE)
endif()
if(EXISTS "${CMAKE_BINARY_DIR}/_deps/triangle-src/CMakeLists.txt")
    set(FETCHCONTENT_SOURCE_DIR_TRIANGLE "${CMAKE_BINARY_DIR}/_deps/triangle-src" CACHE PATH "Local triangle source override" FORCE)
endif()

include_directories(BEFORE "../include")

#####
# tclap
include_directories(BEFORE "../external/tclap-1.4.0-rc1/include")

#####
# nlohmann-json
include_directories(BEFORE "../external/nlohmann")

#####
# cereal
add_definitions(-DMUSE_USES_CEREAL)
include_directories(BEFORE "../external/cereal/include")

#####
# concaveman
include_directories(BEFORE "../external/concaveman")

#####
# Matplot++ (use the external installed copy built by 00_buildDeps.sh, never the system one)
set(MATPLOT_EXTERNAL_PREFIX "${CMAKE_SOURCE_DIR}/../external/matplotplusplus/installed")
# install libdir may be lib or lib64 depending on the platform (GNUInstallDirs)
set(MATPLOT_EXTERNAL_CMAKE_DIR "")
foreach(_libdir lib lib64)
    if(NOT MATPLOT_EXTERNAL_CMAKE_DIR AND EXISTS "${MATPLOT_EXTERNAL_PREFIX}/${_libdir}/cmake/Matplot++/Matplot++Config.cmake")
        set(MATPLOT_EXTERNAL_CMAKE_DIR "${MATPLOT_EXTERNAL_PREFIX}/${_libdir}/cmake/Matplot++")
    endif()
endforeach()
if(NOT MATPLOT_EXTERNAL_CMAKE_DIR)
    message(FATAL_ERROR "Matplot++ not found in ${MATPLOT_EXTERNAL_PREFIX}. Build it first with: ./00_buildDeps.sh matplot")
endif()
# Force the cache entry: a previously cached Matplot++_DIR (e.g. /usr/local) would otherwise win
set(Matplot++_DIR "${MATPLOT_EXTERNAL_CMAKE_DIR}" CACHE PATH "Matplot++ CMake config directory" FORCE)
find_package(Matplot++ CONFIG REQUIRED PATHS "${MATPLOT_EXTERNAL_CMAKE_DIR}" NO_DEFAULT_PATH)
message(STATUS "Using Matplot++ at: ${Matplot++_DIR}")


#####
# PROJ
add_definitions(-DMUSE_USES_PROJ)
find_package(PROJ CONFIG REQUIRED PATHS ${CMAKE_SOURCE_DIR}/../external/PROJ/installed/lib/cmake/proj NO_DEFAULT_PATH)
if (PROJ_FOUND)
    MESSAGE(STATUS "PROJ found.")
    # Use -I (not -isystem) for the external headers, so they win over other copies (e.g. /opt/homebrew/include)
    set_target_properties(PROJ::proj PROPERTIES SYSTEM OFF)
    include_directories(BEFORE "${CMAKE_SOURCE_DIR}/../external/PROJ/installed/include")
endif()
#set (PROJ_DIR ${CMAKE_SOURCE_DIR}/../external/PROJ)
#set (PROJ_LIB ${CMAKE_SOURCE_DIR}/../external/PROJ/build)
#set (proj_lib_file "${PROJ_DIR}/build/lib/libproj.so")
#find_package(PROJ CONFIG REQUIRED)


#####
#####
# GDAL (prefer external installed copy to avoid system conflicts)
# Set the external install prefix (adjust path if your install uses a different folder name)
add_definitions(-DMUSE_USES_GDAL)
set(GDAL_EXTERNAL_PREFIX "${CMAKE_SOURCE_DIR}/../external/gdal/installed" CACHE PATH "External GDAL install prefix")
if(EXISTS "${GDAL_EXTERNAL_PREFIX}")
    list(APPEND CMAKE_PREFIX_PATH "${GDAL_EXTERNAL_PREFIX}")
endif()

# Try to find GDAL from the external install first (CONFIG mode), otherwise fall back to the system package
find_package(GDAL CONFIG QUIET PATHS "${GDAL_EXTERNAL_PREFIX}/lib/cmake/gdal" NO_DEFAULT_PATH)
message(STATUS "GDAL_FOUND = ${GDAL_FOUND}")
if(GDAL_FOUND)
    message("Using GDAL version at path: ${GDAL_EXTERNAL_PREFIX}/lib/cmake/gdal")
    message("Using GDAL imported target: GDAL::GDAL")
    include_directories(BEFORE "${GDAL_EXTERNAL_PREFIX}/include")
    # The imported target adds its include dir as -isystem: clang/gcc then drop the -I above and search it
    # after every -I (e.g. /opt/homebrew/include), so headers of another GDAL (different ABI) were compiled
    # against the external library. Keep it as a regular -I.
    set_target_properties(GDAL::GDAL PROPERTIES SYSTEM OFF)
endif()

 


#####
# geostatlib
add_definitions(-DMUSE_USES_GEOSTATSLIB)
add_definitions(-DGEOSTATSLIB_USES_CINOLIB)
add_definitions(-DGEOSTATLIB_USES_FLANN)
find_package(PkgConfig REQUIRED)
pkg_check_modules(LZ4 REQUIRED liblz4)
find_package(LZ4)
#include_directories(BEFORE "../external/geostatslib/include")
include_directories(BEFORE "../external/GeoStatsLib/include")



#####
# cinolib
#find_package (glfw3 REQUIRED)
add_definitions(-DMUSE_USES_CINOLIB)

#add_definitions(-DCINOLIB_USES_OPENGL_GLFW_IMGUI)
#add_definitions(-DCINOLIB_USES_QT)
#add_definitions(-DCINOLIB_USES_SHEWCHUK_PREDICATES)
include_directories (BEFORE "../external/cinolib/include")
include_directories (BEFORE "../external/cinolib/external/eigen")
#add_library(shewchuk_predicates ../external/cinolib/external/shewchuk_predicates/shewchuk.c)

set(CINOLIB_USES_OPENGL_GLFW_IMGUI    OFF )
set(CINOLIB_USES_TETGEN               ON )
set(CINOLIB_USES_TRIANGLE             ON )
set(CINOLIB_USES_SHEWCHUK_PREDICATES  ON )
set(CINOLIB_USES_INDIRECT_PREDICATES  OFF )
set(CINOLIB_USES_GRAPH_CUT            OFF)
set(CINOLIB_USES_BOOST                ON )
set(CINOLIB_USES_VTK                  OFF )
set(cinolib_DIR "${PROJECT_SOURCE_DIR}/../external/cinolib")
message(${cinolib_DIR})
find_package(cinolib REQUIRED)
include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/RobustPredicates.cmake)

# Suppress unchecked stdio return-value warnings in the external TetGen sources.
if(CMAKE_CXX_COMPILER_ID MATCHES "^(GNU|Clang|AppleClang)$")
    target_compile_options(tetgen PRIVATE -Wno-unused-result)
endif()

# Keep cinolib as an opt-in dependency so apps that do not use it
# avoid carrying triangle/tetgen/shewchuk build dependencies.
add_library(muse_cinolib INTERFACE)
target_link_libraries(muse_cinolib INTERFACE cinolib)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    # cinolib headers include implementation files that trigger warn_unused_result on fscanf.
    target_compile_options(muse_cinolib INTERFACE -Wno-unused-result)
endif()
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    # cinolib triangle wrappers may trigger oversized allocation diagnostics under GCC.
    target_compile_options(muse_cinolib INTERFACE -Wno-alloc-size-larger-than)
endif()


#####
# OpenGL
#if (OPENGL_FOUND)
#    message("Found OpenGL for Mac OS")
#    message("OpenGL for Mac OS, include dir: ${OPENGL_INCLUDE_DIR}")
#    message("OpenGL for Mac OS, link libraries: ${OPENGL_gl_LIBRARY}")
#else (OPENGL_FOUND)
#    message(FATAL_ERROR "OpenGL for Mac OS not found")
#endif()


#####
# triangle
add_definitions(-DMUSE_USES_TRIANGLE)
#add_definitions(-DCINOLIB_USES_TRIANGLE)


#####
# tetgen
add_definitions(-DMUSE_USES_TETGEN)
#add_definitions(-DCINOLIB_USES_TETGEN)



# #####
# # OpenMP
# #find_package(OpenMP)
# find_package(OpenMP REQUIRED)
# if(APPLE)
#     message("\nConfiguring OPENMP compiler variables\n")
#     if (OPENMP_FOUND)

#        #set (CMAKE_C_FLAGS "${CMAKE_C_FLAGS} ${OpenMP_C_FLAGS}")
#        #set (OpenMP_CXX_FLAGS "-Xpreprocessor -fopenmp /usr/local/lib/libomp.dylib -I /usr/local/include/")
#        #set (OpenMP_CXX_LIB_NAMES "libomp")
#        #set (CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS}")

#         set (CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} ${OpenMP_EXE_LINKER_FLAGS}")
#     endif()
#     message("${CMAKE_CXX_FLAGS}\n")
#     message("${CMAKE_EXE_LINKER_FLAGS}\n")
# else()
#     set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fopenmp")
# endif()


#####
# OpenMP (macOS_MM fix)
if(APPLE)
    message(STATUS "Configuring OpenMP for macOS")

    # Percorsi libomp
    set(LIBOMP_INCLUDE_DIR "/opt/homebrew/opt/libomp/include")
    set(LIBOMP_LIB_DIR "/opt/homebrew/opt/libomp/lib")

    find_library(OMP_LIBRARY omp
        PATHS ${LIBOMP_LIB_DIR} /usr/local/opt/libomp/lib
        REQUIRED
    )

    # Flag per Apple Clang
    set(OpenMP_C_FLAGS "-Xpreprocessor -fopenmp -I${LIBOMP_INCLUDE_DIR}")
    set(OpenMP_CXX_FLAGS "-Xpreprocessor -fopenmp -I${LIBOMP_INCLUDE_DIR}")
    set(OpenMP_C_LIB_NAMES "omp")
    set(OpenMP_CXX_LIB_NAMES "omp")
    set(OpenMP_omp_LIBRARY "${OMP_LIBRARY}")

endif()

# Cerca OpenMP con CMake
find_package(OpenMP REQUIRED)


#####
# Flann
#find_package(FLANN REQUIRED PATHS ${CMAKE_CURRENT_SOURCE_DIR}/../external/GeoStatsLib/external/flann-lib/installed NO_DEFAULT_PATH)
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/../external/GeoStatsLib/external/flann-lib/installed/include)
link_directories(${CMAKE_CURRENT_SOURCE_DIR}/../external/GeoStatsLib/external/flann-lib/installed/lib)

#####
# Armadillo
if(DEFINED USE_ARMADILLO)
    add_definitions(-DGEOSTATSLIB_USES_ARMADILLO)
    find_package(Armadillo REQUIRED)
    include_directories(${ARMADILLO_INCLUDE_DIRS})
    link_directories(${ARMADILLO_LIBRARIES} ${LAPACK_LIBRARIES} )
endif(DEFINED USE_ARMADILLO)
if(EXISTS ${ARMADILLO_INCLUDE_DIRS})
    message("Armadillo found @ " ${ARMADILLO_INCLUDE_DIRS}\n)
    message("Armadillo lib found @ " ${ARMADILLO_LIBRARIES}\n)
endif()


#####
# libigl
add_definitions(-DMUSE_USES_LIBIGL)
include_directories(BEFORE "../external/libigl/include")


#####
# ellipse-fitting
include_directories(BEFORE "../external/ellipse-fitting")


#####
# database
#include_directories(BEFORE "../external/muse_database/include")


#####
# CLI Documentation Generation
option(MUSE_BUILD_DOCS "Build CLI docs targets during normal build" OFF)
find_package(Python3 COMPONENTS Interpreter)
if(Python3_FOUND)
    set(CLI_DOCS_SCRIPT "${CMAKE_SOURCE_DIR}/../scripts/generate_cli_docs.py")
    set(HTML_DOCS_SCRIPT "${CMAKE_SOURCE_DIR}/../scripts/generate_html_docs.py")
    set(MD_DOCS_OUTPUT "${CMAKE_SOURCE_DIR}/../docs/md")
    set(HTML_DOCS_OUTPUT "${CMAKE_SOURCE_DIR}/../docs/html")
    
    # Generate Markdown documentation
    add_custom_target(cli-docs-md
        COMMAND ${Python3_EXECUTABLE} ${CLI_DOCS_SCRIPT} ${CMAKE_SOURCE_DIR} ${MD_DOCS_OUTPUT}
        WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}/..
        COMMENT "Generating CLI markdown documentation from source code..."
        VERBATIM
    )
    
    # Generate HTML documentation from Markdown
    add_custom_target(cli-docs-html
        COMMAND ${Python3_EXECUTABLE} ${HTML_DOCS_SCRIPT} ${MD_DOCS_OUTPUT} ${HTML_DOCS_OUTPUT}
        WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}/..
        DEPENDS cli-docs-md
        COMMENT "Generating HTML documentation from markdown..."
        VERBATIM
    )
    
    # Combined target for both
    add_custom_target(cli-docs
        DEPENDS cli-docs-md cli-docs-html
        COMMENT "Generating complete CLI documentation (Markdown + HTML)"
    )

    if(MUSE_BUILD_DOCS)
        add_custom_target(cli-docs-all ALL DEPENDS cli-docs)
    endif()
    
    message(STATUS "CLI documentation generation enabled")
    message(STATUS "Markdown output: ${MD_DOCS_OUTPUT}")
    message(STATUS "HTML output: ${HTML_DOCS_OUTPUT}")
else()
    message(WARNING "Python3 not found - CLI documentation generation disabled")
endif()


#####
# Build information (git commit of MUSE and GeoStatsLib, build type, compiler), written by the executables in the
# "environment" block of the project JSON file. Regenerated at every build.
set(MUSE_GENERATED_DIR "${CMAKE_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${MUSE_GENERATED_DIR}")
include_directories(BEFORE "${MUSE_GENERATED_DIR}")
add_custom_target(muse_build_info ALL
    COMMAND ${CMAKE_COMMAND}
            -DSRC_DIR=${CMAKE_SOURCE_DIR}/..
            -DOUT=${MUSE_GENERATED_DIR}/muse_build_info.h
            -DBUILD_TYPE=${CMAKE_BUILD_TYPE}
            "-DCOMPILER=${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}"
            -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/muse_build_info.cmake
    BYPRODUCTS ${MUSE_GENERATED_DIR}/muse_build_info.h
    COMMENT "Updating MUSE build information"
    VERBATIM)

add_subdirectory(muse_project)
add_subdirectory(muse_data)
add_subdirectory(muse_geometry)
add_subdirectory(muse_manipulate)
add_subdirectory(muse_vario)
add_subdirectory(muse_compute)
# muse_export is optional (not required by the core pipeline): disable it with -DMUSE_BUILD_EXPORT=OFF
# (or ./00_exe_creation.sh --no-export) if it fails to build on your system.
option(MUSE_BUILD_EXPORT "Build muse_export and muse_export_raster" ON)
if(MUSE_BUILD_EXPORT)
    add_subdirectory(muse_export)
else()
    message(STATUS "muse_export: build DISABLED (MUSE_BUILD_EXPORT=OFF)")
endif()

# the executables that write the build information must be compiled after it is updated
foreach(_t muse_project muse_data muse_geometry muse_manipulate muse_vario muse_compute muse_export muse_export_raster)
    if(TARGET ${_t})
        add_dependencies(${_t} muse_build_info)
    endif()
endforeach()

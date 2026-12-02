#ifndef MUSE_ENVIRONMENT_H
#define MUSE_ENVIRONMENT_H

#include <chrono>
#include <cstdlib>
#include <ctime>
#include <iomanip>
#include <sstream>
#include <string>
#include <thread>

#include <cereal/archives/json.hpp>

#ifdef _OPENMP
#include <omp.h>
#endif

// Build information generated at build time by apps/cmake/muse_build_info.cmake (git commits, build type,
// compiler). When MUSE is compiled without it (e.g. the library used outside the apps) the fields are "unknown".
#if defined(__has_include)
#if __has_include("muse_build_info.h")
#include "muse_build_info.h"
#endif
#endif
#ifndef MUSE_GIT_COMMIT
#define MUSE_GIT_COMMIT "unknown"
#endif
#ifndef GEOSTATSLIB_GIT_COMMIT
#define GEOSTATSLIB_GIT_COMMIT "unknown"
#endif
#ifndef MUSE_BUILD_TYPE
#define MUSE_BUILD_TYPE "unknown"
#endif
#ifndef MUSE_COMPILER
#define MUSE_COMPILER ""
#endif

namespace MUSE
{

/**
* @brief Software and execution environment of a MUSE run, written in the "environment" block of the project
* JSON (at creation), so that a project can be traced to the exact sources and settings that produced it.
*
*  created             local date and time of the run (not of the build)
*  os, arch            operating system and architecture
*  compiler            compiler id and version
*  muse_commit         git commit of MUSE the executable was built from ("-dirty": uncommitted changes)
*  geostatslib_commit  git commit of the GeoStatsLib submodule
*  build_type          CMake build type
*  build_date          date and time of the build of the executable
*  hardware_threads    hardware threads of the machine
*  openmp_threads      OpenMP threads available to the tool (omp_get_max_threads), -1 if built without OpenMP
*  omp_num_threads     value of the OMP_NUM_THREADS environment variable ("" if not set)
*
* The parallel simulations of MUSE (sGs, sIs) are not bitwise reproducible: their results change between runs
* within the stochastic variability. The fields above document the conditions of a run, they do not make it
* repeatable.
*/
struct Environment
{
    std::string created;
    std::string os;
    std::string arch;
    std::string compiler;
    std::string muse_commit;
    std::string geostatslib_commit;
    std::string build_type;
    std::string build_date;
    int hardware_threads = 0;
    int openmp_threads   = -1;
    std::string omp_num_threads;

    static std::string detect_os()
    {
#if defined(_WIN32)
        return "Windows";
#elif defined(__APPLE__)
        return "macOS";
#elif defined(__linux__)
        return "Linux";
#else
        return "Unknown OS";
#endif
    }

    static std::string detect_arch()
    {
#if defined(__x86_64__) || defined(_M_X64)
        return "x86_64";
#elif defined(__aarch64__) || defined(_M_ARM64)
        return "ARM64";
#elif defined(__i386__)
        return "x86";
#else
        return "Unknown Arch";
#endif
    }

    static std::string detect_compiler()
    {
        const std::string from_build = MUSE_COMPILER;
        if (!from_build.empty() && from_build != " ")
            return from_build;
#if defined(__clang__)
        return "Clang " + std::to_string(__clang_major__) + "." + std::to_string(__clang_minor__) + "." +
               std::to_string(__clang_patchlevel__);
#elif defined(__GNUC__)
        return "GCC " + std::to_string(__GNUC__) + "." + std::to_string(__GNUC_MINOR__) + "." +
               std::to_string(__GNUC_PATCHLEVEL__);
#elif defined(_MSC_VER)
        return "MSVC " + std::to_string(_MSC_VER);
#else
        return "Unknown compiler";
#endif
    }

    static std::string now_iso()
    {
        const std::time_t t = std::chrono::system_clock::to_time_t(std::chrono::system_clock::now());
        std::tm tm{};
#ifdef _WIN32
        localtime_s(&tm, &t);
#else
        localtime_r(&t, &tm);
#endif
        std::ostringstream oss;
        oss << std::put_time(&tm, "%Y-%m-%dT%H:%M:%S");
        return oss.str();
    }

    /// Environment of the current run.
    static Environment current()
    {
        Environment e;
        e.created            = now_iso();
        e.os                 = detect_os();
        e.arch               = detect_arch();
        e.compiler           = detect_compiler();
        e.muse_commit        = MUSE_GIT_COMMIT;
        e.geostatslib_commit = GEOSTATSLIB_GIT_COMMIT;
        e.build_type         = MUSE_BUILD_TYPE;
        e.build_date         = std::string(__DATE__) + " " + std::string(__TIME__);
        e.hardware_threads   = static_cast<int>(std::thread::hardware_concurrency());
#ifdef _OPENMP
        e.openmp_threads     = omp_get_max_threads();
#endif
        const char *omp_env  = std::getenv("OMP_NUM_THREADS");
        e.omp_num_threads    = omp_env ? std::string(omp_env) : std::string();
        return e;
    }

#ifdef MUSE_USES_CEREAL
    // save/load instead of serialize: cereal calls them also when the block is nested in another JSON
    template <class Archive>
    void save(Archive &ar) const
    {
        ar(CEREAL_NVP(created));
        ar(CEREAL_NVP(os));
        ar(CEREAL_NVP(arch));
        ar(CEREAL_NVP(compiler));
        ar(CEREAL_NVP(muse_commit));
        ar(CEREAL_NVP(geostatslib_commit));
        ar(CEREAL_NVP(build_type));
        ar(CEREAL_NVP(build_date));
        ar(CEREAL_NVP(hardware_threads));
        ar(CEREAL_NVP(openmp_threads));
        ar(CEREAL_NVP(omp_num_threads));
    }

    // Tolerant reading: the JSON files written before a field existed keep the default value of that field.
    template <class Archive>
    void load(Archive &ar)
    {
        optional(ar, "created", created);
        optional(ar, "os", os);
        optional(ar, "arch", arch);
        optional(ar, "compiler", compiler);
        optional(ar, "muse_commit", muse_commit);
        optional(ar, "geostatslib_commit", geostatslib_commit);
        optional(ar, "build_type", build_type);
        optional(ar, "build_date", build_date);
        optional(ar, "hardware_threads", hardware_threads);
        optional(ar, "openmp_threads", openmp_threads);
        optional(ar, "omp_num_threads", omp_num_threads);
    }

private:
    template <class Archive, class T>
    static void optional(Archive &ar, const char *name, T &value)
    {
        try
        {
            ar(cereal::make_nvp(name, value));
        }
        catch (const cereal::Exception &) { /* field not present in an older file */ }
    }
#endif
};

}

#endif // MUSE_ENVIRONMENT_H

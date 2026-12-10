cmake_minimum_required(VERSION 3.18)
project(avsafe_search LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Python REQUIRED COMPONENTS Interpreter Development.Module)
find_package(pybind11 CONFIG REQUIRED)

pybind11_add_module(_bm25 cpp/bm25.cpp cpp/bindings.cpp)
target_include_directories(_bm25 PRIVATE cpp)

if(MSVC)
  target_compile_options(_bm25 PRIVATE /W4)
else()
  target_compile_options(_bm25 PRIVATE -Wall -Wextra)
endif()

# Installed next to the Python package so `from avsafe import _bm25` works.
install(TARGETS _bm25 LIBRARY DESTINATION avsafe)

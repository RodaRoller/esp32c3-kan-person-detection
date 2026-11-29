cmake_minimum_required(VERSION 3.16)
project(kan_head_pc CXX)

# Same language and float rules as the firmware: Arduino-ESP32 2.0.17 builds C++ as gnu++11,
# platformio.ini adds -fno-fast-math -ffp-contract=off.
set(CMAKE_CXX_STANDARD 11)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()
add_compile_options(-Wall -Wextra -Wconversion -Wdouble-promotion -ffp-contract=off -fno-fast-math)

# Generated tables and vectors: F0 by default; M-hist later with -DKAN_DATA_DIR=<private folder>.
set(KAN_DATA_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../lib/kan_data_f0" CACHE PATH "Folder with kan_tables.* and kan_vectors.*")
set(KAN_HEAD_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../lib/kan_head")

add_library(kan_head STATIC
    ${KAN_HEAD_DIR}/kan_head.cpp
    ${KAN_HEAD_DIR}/kan_trace.cpp
    ${KAN_DATA_DIR}/kan_tables.cpp
    ${KAN_DATA_DIR}/kan_vectors.cpp)
target_include_directories(kan_head PUBLIC ${KAN_HEAD_DIR} ${KAN_DATA_DIR})

add_executable(kan_pc main_pc.cpp)            # writes the JSONL trace for verify_trace.py
target_link_libraries(kan_pc kan_head)

add_executable(test_engine test_engine.cpp)   # unit checks: FP16, grid boundaries, tables
target_link_libraries(test_engine kan_head)

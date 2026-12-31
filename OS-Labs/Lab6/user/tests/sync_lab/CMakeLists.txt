add_executable(sync_test.bin my_sync.c test_sync_driver.c.obj)
target_include_directories(sync_test.bin PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_options(sync_test.bin PRIVATE -Wall -Wextra)
target_link_libraries(sync_test.bin PRIVATE pthread)

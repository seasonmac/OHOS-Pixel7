my-dir = $(src)
SPVTOOLS_OUT_PATH := .
HOST_PYTHON = python3
include $(src)/Android.mk
CXXFLAGS = -std=c++17 -I. -I$(src) -I$(src)/include -I$(src)/external/spirv-headers/include
%.o: $(src)/source/%.cpp
	$(CXX) $(CXXFLAGS) -c $< -o $@
host: spirv_host.cpp $(patsubst source/%.cpp,%.o,$(SPVTOOLS_SRC_FILES))
	$(CXX) $(CXXFLAGS) $^ -o $@
util/%.o: $(src)/source/util/%.cpp
	$(CXX) $(CXXFLAGS) -c $< -o $@
val/%.o: $(src)/source/val/%.cpp
	$(CXX) $(CXXFLAGS) -c $< -o $@

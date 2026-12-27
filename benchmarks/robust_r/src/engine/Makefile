FROZEN_CPP ?= $(if $(wildcard ../../cpp/model.hpp),../../cpp,../../cpp)
CXXFLAGS ?= -O3 -std=c++20
SOURCES = robust_rf.cpp mission.hpp threshold.hpp epigraph.hpp minimax.hpp
all: robust_rf robust_rf_wide
robust_rf: $(SOURCES) $(wildcard $(FROZEN_CPP)/*.hpp)
	$(CXX) $(CXXFLAGS) -I"$(FROZEN_CPP)" robust_rf.cpp -lboost_json -o $@
build/wide/headers.stamp: wide_headers.py $(wildcard $(FROZEN_CPP)/*.hpp)
	python3 wide_headers.py "$(FROZEN_CPP)" build/wide
	touch $@
robust_rf_wide: $(SOURCES) build/wide/headers.stamp
	$(CXX) $(CXXFLAGS) -DROBUST_WIDE -Ibuild/wide robust_rf.cpp -lboost_json -o $@

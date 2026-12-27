CXX = /usr/bin/g++
CXXFLAGS = -O3 -march=native -std=c++20
LDLIBS = -lboost_json

build/rf_its: cpp/rf_its.cpp $(wildcard cpp/*.hpp)
	mkdir -p build tmp
	set -e; output="$@.$$$$"; trap 'rm -f "$$output"' EXIT; \
	TMPDIR="$(CURDIR)/tmp" $(CXX) $(CXXFLAGS) $< -o "$$output" $(LDLIBS); \
	mv "$$output" "$@"


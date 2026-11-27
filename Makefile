# Host-side checks for the SunGuide firmware logic (no Arduino needed)
CC ?= gcc
CFLAGS = -std=c99 -Wall -Wextra -Werror -O2

.PHONY: test sim schematic clean
test: build/test_tracker
	./build/test_tracker

build/test_tracker: tests/test_tracker.c firmware/sunguide/tracker.h
	mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/test_tracker.c

sim:
	python sim/simulate.py

schematic:
	python schematics/draw.py

clean:
	rm -rf build sim/build

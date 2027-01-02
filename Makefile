# Chess Engine Make Commands:
#   make            build the optimized engine
#   make debug      build with sanitizers + symbols for bug hunting
#   make run        build (if needed) and run the engine
#   make quiet      build the quiet-position filter used by NNUE.py
#   make clean      remove build artifacts

CXX      := clang++
TARGET   := chess_engine

SRCS     := board.cpp eval.cpp main.cpp moveGen.cpp nnue.cpp search.cpp
SRCDIR   := src
BUILD    := build
OBJS     := $(SRCS:%.cpp=$(BUILD)/%.o)
DEPS     := $(OBJS:.o=.d)

CXXFLAGS := -std=c++17 -Wall -Wextra -MMD -MP

RELFLAGS := -O3 -march=native -DNDEBUG

DBGFLAGS := -O0 -g -fsanitize=address,undefined -fno-omit-frame-pointer

CXXFLAGS += $(RELFLAGS)

.PHONY: all debug run quiet clean

all: $(TARGET)

debug: CXXFLAGS := -std=c++17 -Wall -Wextra -MMD -MP $(DBGFLAGS)
debug: clean $(TARGET)

$(TARGET): $(OBJS)
	$(CXX) $(CXXFLAGS) $(OBJS) -o $@

$(BUILD)/%.o: $(SRCDIR)/%.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(BUILD):
	mkdir -p $@

quiet: $(BUILD)/quiet

$(BUILD)/quiet: tools/quiet.cpp $(filter-out $(BUILD)/main.o,$(OBJS))
	$(CXX) $(CXXFLAGS) -I$(SRCDIR) $^ -o $@

run: $(TARGET)
	./$(TARGET)

clean:
	rm -rf $(BUILD) $(TARGET)

-include $(DEPS)

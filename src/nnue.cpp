#include "nnue.h"
#include "Types.h"
#include "board.h"
#include "eval.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>

static constexpr float SCORE_SCALE = 400.0f;  // must match NNUE.py

float nnue::featureWeights[768][256] = {};

float nnue::sharedlayerWeights[256][768] = {};
float nnue::sharedlayerBiases[256] = {};
float nnue::layerOneWeights[512] = {};
float nnue::layerOneBias = 0.0f;

nnue::Accumulator nnue::accStack[256] = {};
int nnue::accTop = 0;

void nnue::initNNUE() {
    accTop = 0;

static auto loadBinary = [](const char* path, void* dst, size_t bytes) -> bool {
        std::ifstream input(path, std::ios::binary);
        if (!input) {
            std::cerr << "Failed to open file: " << path << std::endl;
            return false;
        }

        input.read(reinterpret_cast<char*>(dst), static_cast<std::streamsize>(bytes));
        if (!input) {
            std::cerr << "Error reading data from file: " << path << std::endl;
            return false;
        }

        const std::streamsize readFloats = input.gcount() / static_cast<std::streamsize>(sizeof(float));
        std::cout << "Successfully read " << readFloats << " floats from " << path << std::endl;
        return true;
    };

    if (!loadBinary("raw_layers/sharedLayer_weight.bin", sharedlayerWeights, sizeof(sharedlayerWeights))) return;
    if (!loadBinary("raw_layers/sharedLayer_bias.bin", sharedlayerBiases, sizeof(sharedlayerBiases))) return;
    if (!loadBinary("raw_layers/layerOne_weight.bin", layerOneWeights, sizeof(layerOneWeights))) return;
    if (!loadBinary("raw_layers/layerOne_bias.bin", &layerOneBias, sizeof(layerOneBias))) return;
}

void nnue::buildFeatureTable() {
    for (size_t i{0}; i < 256; ++i) {
        for (size_t f{0}; f < 768; ++f) {
            featureWeights[f][i] = sharedlayerWeights[i][f];
        }
    }
}

inline int pop_lsb(uint64_t& bb) {
    int sq = __builtin_ctzll(bb);
    bb &= bb - 1;
    return sq;
}

void nnue::accAdd(int idx, int sq) {
    if (!eval::useNNUE) return;

    int wf = idx * 64 + (sq^56);
    int bp = (idx >= 6) ? idx - 6 : idx + 6;
    int bf = bp * 64 + sq;

    Accumulator& a = accStack[accTop];

    for (int i = 0; i < 256; ++i) a.white[i] += featureWeights[wf][i];
    for (int i = 0; i < 256; ++i) a.black[i] += featureWeights[bf][i];
}

void nnue::accRemove(int idx, int sq) {
    if (!eval::useNNUE) return;
    
    int wf = idx * 64 + (sq^56);
    int bp = (idx >= 6) ? idx - 6 : idx + 6;
    int bf = bp * 64 + sq;

    Accumulator& a = accStack[accTop];

    for (int i = 0; i < 256; ++i) a.white[i] -= featureWeights[wf][i];
    for (int i = 0; i < 256; ++i) a.black[i] -= featureWeights[bf][i];
}

void nnue::refreshAccumulator(Board& board) {
    accTop = 0;
    Accumulator& a = accStack[0];

    for (int i = 0; i < 256; ++i) { a.white[i] = sharedlayerBiases[i]; a.black[i] = sharedlayerBiases[i]; }

    for (int p = 0; p < 12; ++p) {
        uint64_t bb = board.pieces[p];
        while (bb) {int sq = pop_lsb(bb); accAdd(p, sq); }
    }
}

int nnue::evaluate(Board& board) {
    #pragma clang fp reassociate(on)
    const Accumulator& acc = accStack[accTop];
    const bool whiteToMove = (board.turn == WHITE);
    const float* stm = whiteToMove ? acc.white : acc.black;
    const float* opp = whiteToMove ? acc.black : acc.white;

    float sum = layerOneBias;
    for (int i = 0; i < 256; ++i) {
        sum += std::max(stm[i], 0.0f) * layerOneWeights[i];
        sum += std::max(opp[i], 0.0f) * layerOneWeights[i + 256];
    }

    const int cp = static_cast<int>(std::clamp(sum * SCORE_SCALE, -20000.0f, 20000.0f));
    return cp * board.turn;
}

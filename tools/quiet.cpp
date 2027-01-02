// reads fen and prints one character per FEN: 1 for quiet 0 otherwise
// not quiet: side to move is in check or can win at least a pawn with a capture (SEE >= 100) or can promote.
#include "board.h"
#include "moveGen.h"
#include <iostream>
#include <string>

static bool isQuiet(Board& board) {
    const uint64_t king = board.pieces[board.turn == WHITE ? WK : BK];
    if (!king || moveGen::isSquareAttacked(board, moveGen::get_lsb(king))) return false;

    MoveList moves, captures;
    moveGen::generateMoves(board, moves);
    for (const Move& m : moves) {
        if (m.flags >= PROMOTION_QUEEN && m.flags <= PROMOTION_KNIGHT) return false;
    }

    moveGen::generateCaptures(board, moves, captures);
    for (const Move& m : captures) {
        if (moveGen::SEE(board, m) >= 100) return false;
    }
    return !moves.empty();
}

int main() {
    std::ios::sync_with_stdio(false);
    Board::initAll();
    moveGen::initAll();

    Board board;
    std::string fen, out;
    while (std::getline(std::cin, fen)) {
        board.loadFromFen(fen);
        out += isQuiet(board) ? '1' : '0';
    }
    std::cout << out;
}
